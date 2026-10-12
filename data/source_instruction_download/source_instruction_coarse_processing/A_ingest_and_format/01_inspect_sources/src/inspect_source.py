# encoding=utf-8
"""
通用数据源检查器

功能：
1. 读取任意数据源（JSON/JSONL/JSONL.GZ/CSV/Parquet）
2. 分析字段结构和内容
3. 生成 HTML 报告

Usage:
    python inspect_source.py \
        --input data.jsonl \
        --name "Dataset Name" \
        --format jsonl \
        --sample_size 100
"""

import argparse
import csv
import gzip
import json
from pathlib import Path
from collections import defaultdict, Counter
from typing import Any, Dict, List, Set
import html

# Optional: pandas for Parquet support
try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False


class SourceInspector:
    """数据源检查器"""

    def __init__(self, name: str, sample_size: int = 100):
        self.name = name
        self.sample_size = sample_size
        self.records = []
        self.field_stats = defaultdict(lambda: {
            'count': 0,
            'types': Counter(),
            'null_count': 0,
            'samples': []
        })

    def load_jsonl(self, file_path: str):
        """加载 JSONL 文件（支持 .gz 压缩）"""
        print(f"[INFO] Loading {file_path} ...")

        # 检查是否为 gzip 压缩文件
        is_gzipped = file_path.endswith('.gz')
        open_func = gzip.open if is_gzipped else open
        mode = 'rt' if is_gzipped else 'r'

        with open_func(file_path, mode, encoding='utf-8') as f:
            for i, line in enumerate(f):
                if i >= self.sample_size:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    self.records.append(rec)
                except json.JSONDecodeError as e:
                    print(f"[WARN] Line {i+1}: JSON decode error - {e}")

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_json(self, file_path: str):
        """加载 JSON 文件"""
        print(f"[INFO] Loading {file_path} ...")
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if isinstance(data, list):
            self.records = data[:self.sample_size]
        else:
            self.records = [data]

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_csv(self, file_path: str):
        """加载 CSV 文件"""
        print(f"[INFO] Loading {file_path} ...")
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if i >= self.sample_size:
                    break
                self.records.append(dict(row))

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_parquet(self, file_path: str):
        """加载 Parquet 文件"""
        if not HAS_PANDAS:
            raise ImportError("Parquet support requires pandas. Install with: pip install pandas pyarrow")

        print(f"[INFO] Loading {file_path} ...")
        df = pd.read_parquet(file_path)

        # 只取前 sample_size 行
        df_sample = df.head(self.sample_size)

        # 转换为字典列表
        self.records = df_sample.to_dict('records')

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_parquet_dir(self, base_dir: str):
        """加载 Parquet 目录：每种 edit_type 各取若干行。

        为什么需要这个：Phase 2 用 parquet_dir 读全部文件，而 Phase 1 原本只探
        单个 action_part1.parquet —— 探的东西和解析的东西不是同一个。

        代价是真金白银的：ImgEdit 的 action 子集文件名形如 frame_0.jpg（自带唯一
        视频ID），而其余 8 个子集是 <目录>/original.png（文件名恒定）。Phase 1 只
        看到前者，Phase 2 的 parser 就用「取文件名当 ID」，导致 8 个子集各自塌成
        同一个 uid，直到 Phase 4 才被发现。
        """
        if not HAS_PANDAS:
            raise ImportError("Parquet support requires pandas. Install with: pip install pandas pyarrow")

        import re as _re
        base_path = Path(base_dir)
        files = sorted(base_path.glob("*.parquet")) if base_path.is_dir() else [base_path]

        # 按 edit_type 分组（action_part1.parquet -> action），每种取一个代表文件
        by_type = {}
        for f in files:
            etype = _re.sub(r"_part\d+.*$", "", f.stem) or f.stem
            by_type.setdefault(etype, f)

        print(f"[INFO] Loading {len(by_type)} edit types from {len(files)} parquet files")

        per_type = max(1, self.sample_size // max(1, len(by_type)))
        for etype, f in sorted(by_type.items()):
            if len(self.records) >= self.sample_size:
                break
            try:
                df = pd.read_parquet(f).head(per_type)
            except Exception as e:
                print(f"[WARN] {f.name}: {e}")
                continue
            for rec in df.to_dict("records"):
                rec["_edit_type"] = etype
                rec["_parquet_file"] = f.name
                self.records.append(rec)

        print(f"[INFO] Loaded {len(self.records)} records "
              f"from types: {', '.join(sorted(by_type))}")

    def load_seed_directory(self, base_dir: str):
        """加载 SEED 数据集（多个子目录，每个有 config.jsonl）"""
        print(f"[INFO] Loading SEED dataset from {base_dir} ...")
        base_path = Path(base_dir)

        # 遍历所有子目录
        config_files = list(base_path.glob("*/config.jsonl"))
        print(f"[INFO] Found {len(config_files)} config.jsonl files")

        for config_file in config_files:
            if len(self.records) >= self.sample_size:
                break

            # 读取每个 config.jsonl 的第一行作为一条记录
            with open(config_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        # 添加目录名作为 ID
                        rec['_directory_id'] = config_file.parent.name
                        self.records.append(rec)
                        break  # 每个文件只取第一行
                    except json.JSONDecodeError as e:
                        print(f"[WARN] {config_file}: JSON decode error - {e}")
                        break

            if len(self.records) >= self.sample_size:
                break

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_image_directory(self, base_dir: str, mask_subdir: str = None):
        """加载纯图片目录（源图池：只有图，没有任何标注文件）。

        用于 2026-08-11 新增的两个人脸源图池：
          FFHQ          : outputs/Part1/00000.png ...        （递归扫子目录）
          CelebAMask-HQ : outputs/images/00000.jpg
                        + outputs/masks/00000.png            （按文件名配对）

        这类数据源没有指令、没有编辑对，字段是从文件本身读出来的
        （尺寸/格式/体积），不是从元数据文件里读的。
        """
        print(f"[INFO] Loading image directory from {base_dir} ...")
        base_path = Path(base_dir)

        exts = {'.png', '.jpg', '.jpeg', '.webp'}
        mask_path = Path(mask_subdir) if mask_subdir else None
        if mask_path and not mask_path.is_absolute():
            mask_path = base_path.parent / mask_subdir

        # 递归收集图片（FFHQ 是 Part1/*.png，CelebAMask 是 images/*.jpg）
        # 跳过隐藏目录：.cache/（huggingface 下载缓存，有同名 blob）和
        # .ipynb_checkpoints/（Jupyter 副本），否则同一张图会被算两次
        def visible(p):
            return not any(part.startswith('.') for part in p.relative_to(base_path).parts)

        files = sorted(
            p for p in base_path.rglob('*')
            if p.is_file() and p.suffix.lower() in exts and visible(p)
        )
        print(f"[INFO] Found {len(files)} image files")

        try:
            from PIL import Image
        except ImportError:
            Image = None
            print("[WARN] 没有 Pillow，跳过尺寸探查（pip install pillow）")

        for img_file in files:
            if len(self.records) >= self.sample_size:
                break

            record = {
                'id': img_file.stem,
                'file': str(img_file.relative_to(base_path)),
                'bytes': img_file.stat().st_size,
                'format': img_file.suffix.lstrip('.').lower(),
            }

            if Image is not None:
                try:
                    with Image.open(img_file) as im:
                        record['width'], record['height'] = im.size
                        record['mode'] = im.mode
                except Exception as e:
                    print(f"[WARN] {img_file.name}: 读取失败 - {e}")

            if mask_path and mask_path.is_dir():
                for ext in ('.png', '.jpg'):
                    candidate = mask_path / (img_file.stem + ext)
                    if candidate.exists():
                        record['mask_file'] = str(candidate.relative_to(mask_path.parent))
                        record['mask_bytes'] = candidate.stat().st_size
                        break
                else:
                    record['mask_file'] = None

            self.records.append(record)

        print(f"[INFO] Loaded {len(self.records)} records")

    def load_ffhq_makeup_directory(self, base_dir: str):
        """加载 FFHQ-Makeup 数据集（图片目录结构）"""
        print(f"[INFO] Loading FFHQ-Makeup dataset from {base_dir} ...")
        base_path = Path(base_dir)

        # 遍历所有子目录
        subdirs = sorted([d for d in base_path.iterdir() if d.is_dir()])
        print(f"[INFO] Found {len(subdirs)} ID directories")

        for subdir in subdirs:
            if len(self.records) >= self.sample_size:
                break

            # 获取该 ID 下的所有图片
            images = sorted(subdir.glob("*.jpg"))

            # 构建记录
            record = {
                'id': subdir.name,
                'images': [img.name for img in images],
                'num_images': len(images),
                'bare_image': 'bare.jpg' if (subdir / 'bare.jpg').exists() else None,
                'makeup_images': [img.name for img in images if img.name.startswith('makeup_')]
            }

            self.records.append(record)

        print(f"[INFO] Loaded {len(self.records)} records")

    def analyze(self):
        """分析字段统计信息"""
        print(f"[INFO] Analyzing fields ...")

        for rec in self.records:
            self._analyze_record(rec, prefix="")

    def _analyze_record(self, obj: Any, prefix: str = ""):
        """递归分析记录结构"""
        if isinstance(obj, dict):
            for key, value in obj.items():
                field_name = f"{prefix}.{key}" if prefix else key
                self._update_field_stats(field_name, value)

                # 递归分析嵌套结构（限制深度）
                if isinstance(value, (dict, list)) and prefix.count('.') < 2:
                    self._analyze_record(value, field_name)

        elif isinstance(obj, list):
            # 分析列表元素类型
            if obj:
                # 记录列表长度
                self._update_field_stats(f"{prefix}[length]", len(obj))

                # 分析第一个元素的类型
                first_elem = obj[0]
                self._update_field_stats(f"{prefix}[0]", first_elem)

    def _update_field_stats(self, field_name: str, value: Any):
        """更新字段统计信息"""
        # 转换 pandas/numpy 类型为 Python 原生类型
        if HAS_PANDAS:
            import numpy as np
            if isinstance(value, np.ndarray):
                value = value.tolist()
            elif isinstance(value, (np.integer, np.floating)):
                value = value.item()
            elif isinstance(value, (np.bool_)):
                value = bool(value)
            elif not isinstance(value, (dict, list)) and pd.isna(value):
                value = None

        stats = self.field_stats[field_name]
        stats['count'] += 1

        # 类型统计
        if value is None:
            stats['null_count'] += 1
            stats['types']['null'] += 1
        else:
            value_type = type(value).__name__
            stats['types'][value_type] += 1

        # 保存样本（最多5个）
        if len(stats['samples']) < 5:
            stats['samples'].append(self._truncate_sample(value))

    @staticmethod
    def _truncate_sample(value: Any, max_str_len: int = 200) -> Any:
        """截断样本值用于展示，保持原始结构。

        - 字符串: 如果太长，截断并加 "..."
        - list: 保持为 list，递归截断内部的字符串
        - dict: 保持为 dict，递归截断内部的字符串
        - 其他: 保持原样

        这样 samples 数组的类型和原始数据一致。
        """
        if value is None:
            return None

        if isinstance(value, str):
            return value[:max_str_len] + "..." if len(value) > max_str_len else value

        if isinstance(value, list):
            # 递归处理列表中的每个元素
            return [SourceInspector._truncate_sample(item, max_str_len) for item in value]

        if isinstance(value, dict):
            # 递归处理字典中的每个值
            return {k: SourceInspector._truncate_sample(v, max_str_len) for k, v in value.items()}

        # 其他类型（int, float, bool）保持原样
        return value

    def _sanitize_for_json(self, obj: Any) -> Any:
        """递归转换 pandas/numpy 类型为 JSON 可序列化类型"""
        if HAS_PANDAS:
            import numpy as np
            # 先检查数组类型（避免 pd.isna 对数组报错）
            if isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, (np.integer, np.floating)):
                return obj.item()
            elif isinstance(obj, (np.bool_)):
                return bool(obj)
            # 最后检查 NA（只对标量有效）
            elif not isinstance(obj, (dict, list)) and pd.isna(obj):
                return None
            elif isinstance(obj, dict):
                return {k: self._sanitize_for_json(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [self._sanitize_for_json(item) for item in obj]
        return obj

    def generate_report(self) -> Dict[str, Any]:
        """生成报告数据"""
        total_records = len(self.records)

        # 整理字段信息
        fields_info = []
        for field_name, stats in sorted(self.field_stats.items()):
            # 计算覆盖率
            coverage = stats['count'] / total_records * 100 if total_records > 0 else 0

            # 主要类型
            if stats['types']:
                main_type = stats['types'].most_common(1)[0][0]
            else:
                main_type = 'unknown'

            fields_info.append({
                'name': field_name,
                'coverage': coverage,
                'count': stats['count'],
                'null_count': stats['null_count'],
                'types': dict(stats['types']),
                'main_type': main_type,
                'samples': stats['samples']
            })

        # 提取示例记录（前3条）
        examples = self.records[:3]

        # 清理所有数据，确保 JSON 可序列化
        report = {
            'name': self.name,
            'total_records': total_records,
            'total_fields': len(fields_info),
            'fields': fields_info,
            'examples': examples
        }

        return self._sanitize_for_json(report)


def generate_html_report(reports: List[Dict[str, Any]], output_file: str):
    """生成 HTML 报告"""

    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据源字段检查报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            background: #f5f5f5;
            padding: 20px;
        }}

        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}

        h1 {{
            color: #2c3e50;
            margin-bottom: 10px;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
        }}

        .meta {{
            color: #7f8c8d;
            margin-bottom: 30px;
            font-size: 14px;
        }}

        .toc {{
            background: #ecf0f1;
            padding: 20px;
            border-radius: 5px;
            margin-bottom: 30px;
        }}

        .toc h2 {{
            color: #2c3e50;
            margin-bottom: 15px;
            font-size: 18px;
        }}

        .toc ul {{
            list-style: none;
        }}

        .toc li {{
            margin: 8px 0;
        }}

        .toc a {{
            color: #3498db;
            text-decoration: none;
            font-size: 16px;
        }}

        .toc a:hover {{
            text-decoration: underline;
        }}

        .dataset {{
            margin-bottom: 50px;
            border: 1px solid #ddd;
            border-radius: 5px;
            overflow: hidden;
        }}

        .dataset-header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
        }}

        .dataset-header h2 {{
            margin-bottom: 10px;
            font-size: 24px;
        }}

        .dataset-stats {{
            display: flex;
            gap: 30px;
            font-size: 14px;
        }}

        .dataset-stats span {{
            background: rgba(255,255,255,0.2);
            padding: 5px 15px;
            border-radius: 3px;
        }}

        .dataset-content {{
            padding: 20px;
        }}

        .fields-table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 30px;
        }}

        .fields-table th {{
            background: #34495e;
            color: white;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            position: sticky;
            top: 0;
        }}

        .fields-table td {{
            padding: 10px 12px;
            border-bottom: 1px solid #eee;
            vertical-align: top;
        }}

        .fields-table tr:hover {{
            background: #f8f9fa;
        }}

        .field-name {{
            font-family: "Courier New", monospace;
            color: #e74c3c;
            font-weight: 600;
        }}

        .coverage-bar {{
            background: #ecf0f1;
            border-radius: 3px;
            height: 20px;
            position: relative;
            overflow: hidden;
        }}

        .coverage-fill {{
            background: linear-gradient(90deg, #2ecc71, #27ae60);
            height: 100%;
            transition: width 0.3s;
        }}

        .coverage-text {{
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            text-align: center;
            line-height: 20px;
            font-size: 12px;
            color: #333;
            font-weight: 600;
        }}

        .type-badge {{
            display: inline-block;
            background: #3498db;
            color: white;
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 11px;
            font-family: monospace;
        }}

        .samples {{
            font-size: 13px;
            color: #555;
            max-height: 100px;
            overflow-y: auto;
        }}

        .samples ul {{
            list-style: none;
            padding-left: 0;
        }}

        .samples li {{
            padding: 4px 0;
            border-bottom: 1px solid #f0f0f0;
            word-break: break-all;
        }}

        .samples li:last-child {{
            border-bottom: none;
        }}

        .sample-records {{
            background: #f8f9fa;
            border: 1px solid #dee2e6;
            border-radius: 5px;
            padding: 15px;
            margin-top: 20px;
        }}

        .sample-records h3 {{
            color: #495057;
            margin-bottom: 10px;
            font-size: 16px;
        }}

        .sample-record {{
            background: #fff;
            border: 1px solid #ddd;
            border-radius: 3px;
            padding: 10px;
            margin-bottom: 10px;
            font-family: "Courier New", monospace;
            font-size: 12px;
            overflow-x: auto;
        }}

        .sample-record pre {{
            margin: 0;
            white-space: pre-wrap;
            word-wrap: break-word;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 数据源字段检查报告</h1>
        <div class="meta">
            生成时间: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
            数据源数量: {len(reports)}
        </div>

        <div class="toc">
            <h2>📑 目录</h2>
            <ul>
"""

    # 生成目录
    for i, report in enumerate(reports):
        html_content += f'                <li><a href="#dataset-{i}">{report["name"]}</a> '
        html_content += f'({report["total_records"]} 条记录, {report["total_fields"]} 个字段)</li>\n'

    html_content += """
            </ul>
        </div>
"""

    # 生成每个数据集的详细报告
    for i, report in enumerate(reports):
        html_content += f"""
        <div class="dataset" id="dataset-{i}">
            <div class="dataset-header">
                <h2>{html.escape(report['name'])}</h2>
                <div class="dataset-stats">
                    <span>📝 记录数: {report['total_records']}</span>
                    <span>📋 字段数: {report['total_fields']}</span>
                </div>
            </div>

            <div class="dataset-content">
                <table class="fields-table">
                    <thead>
                        <tr>
                            <th style="width: 25%">字段名</th>
                            <th style="width: 15%">覆盖率</th>
                            <th style="width: 15%">类型</th>
                            <th style="width: 10%">空值</th>
                            <th style="width: 35%">样本值</th>
                        </tr>
                    </thead>
                    <tbody>
"""

        # 字段列表
        for field in report['fields']:
            coverage_pct = field['coverage']

            # 类型标签
            type_badges = ''.join([
                f'<span class="type-badge">{t}</span> '
                for t in field['types'].keys()
            ])

            # 样本值
            samples_html = '<ul>'
            for sample in field['samples']:
                sample_str = html.escape(str(sample))
                samples_html += f'<li>{sample_str}</li>'
            samples_html += '</ul>'

            html_content += f"""
                        <tr>
                            <td class="field-name">{html.escape(field['name'])}</td>
                            <td>
                                <div class="coverage-bar">
                                    <div class="coverage-fill" style="width: {coverage_pct}%"></div>
                                    <div class="coverage-text">{coverage_pct:.1f}%</div>
                                </div>
                            </td>
                            <td>{type_badges}</td>
                            <td>{field['null_count']} / {field['count']}</td>
                            <td class="samples">{samples_html}</td>
                        </tr>
"""

        html_content += """
                    </tbody>
                </table>

                <div class="sample-records">
                    <h3>📄 示例记录（前3条）</h3>
"""

        # 示例记录
        for j, record in enumerate(report['examples']):
            record_json = json.dumps(record, ensure_ascii=False, indent=2)
            html_content += f"""
                    <div class="sample-record">
                        <strong>记录 #{j+1}</strong>
                        <pre>{html.escape(record_json)}</pre>
                    </div>
"""

        html_content += """
                </div>
            </div>
        </div>
"""

    html_content += """
    </div>
</body>
</html>
"""

    # 写入文件
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"[INFO] HTML report saved to: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="数据源检查器")
    parser.add_argument('--input', required=True, help='输入文件路径或目录')
    parser.add_argument('--name', required=True, help='数据源名称')
    parser.add_argument('--format', choices=['json', 'jsonl', 'csv', 'parquet', 'parquet_dir', 'seed_dir', 'ffhq_makeup_dir', 'image_dir'], default='jsonl', help='文件格式')
    parser.add_argument('--sample_size', type=int, default=100, help='采样数量')
    parser.add_argument('--mask_subdir', help='image_dir 用：配对的 mask 目录名（如 masks）')
    parser.add_argument('--output', help='输出 JSON 文件路径（可选）')

    args = parser.parse_args()

    # 创建检查器
    inspector = SourceInspector(args.name, args.sample_size)

    # 加载数据
    if args.format == 'jsonl':
        inspector.load_jsonl(args.input)
    elif args.format == 'csv':
        inspector.load_csv(args.input)
    elif args.format == 'parquet':
        inspector.load_parquet(args.input)
    elif args.format == 'parquet_dir':
        inspector.load_parquet_dir(args.input)
    elif args.format == 'seed_dir':
        inspector.load_seed_directory(args.input)
    elif args.format == 'ffhq_makeup_dir':
        inspector.load_ffhq_makeup_directory(args.input)
    elif args.format == 'image_dir':
        inspector.load_image_directory(args.input, args.mask_subdir)
    else:
        inspector.load_json(args.input)

    # 分析
    inspector.analyze()

    # 生成报告
    report = inspector.generate_report()

    # 输出到文件
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"[INFO] Report saved to: {args.output}")

    return report


if __name__ == '__main__':
    main()
