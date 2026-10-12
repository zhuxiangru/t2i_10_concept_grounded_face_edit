"""生成随机50个pass样本的HTML可视化页面

Usage:
    cd ~/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter
    python3 rubric_learning_v6/scripts/generate_sample_html.py
"""
import json
import random
from pathlib import Path
import base64

def img_to_base64(img_path):
    """将图片转为base64编码（如果文件存在）"""
    try:
        with open(img_path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')
    except:
        return None

def path_to_relative(abs_path):
    """将绝对路径转换为相对于项目根目录的路径"""
    project_root = "/home/featurize/work/t2i_10_concept_grounded_face_edit/"
    if abs_path.startswith(project_root):
        return abs_path[len(project_root):]
    return abs_path

def generate_html(samples, output_path):
    """生成HTML可视化页面"""

    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SFT训练集 Pass样本质量检查 (50个随机样本)</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background: #f5f5f5;
        }
        .header {
            background: white;
            padding: 20px;
            margin-bottom: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .header h1 {
            margin: 0 0 10px 0;
            color: #333;
        }
        .stats {
            color: #666;
            font-size: 14px;
        }
        .sample {
            background: white;
            margin-bottom: 20px;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .sample-header {
            background: #4CAF50;
            color: white;
            padding: 12px 20px;
            font-weight: bold;
        }
        .sample-content {
            padding: 20px;
        }
        .meta-info {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 10px;
            margin-bottom: 15px;
            padding: 15px;
            background: #f9f9f9;
            border-radius: 4px;
        }
        .meta-item {
            font-size: 13px;
        }
        .meta-label {
            font-weight: bold;
            color: #555;
        }
        .meta-value {
            color: #333;
        }
        .instruction {
            margin: 15px 0;
            padding: 15px;
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            border-radius: 4px;
        }
        .instruction-label {
            font-weight: bold;
            color: #856404;
            margin-bottom: 8px;
        }
        .instruction-text {
            color: #333;
            line-height: 1.6;
        }
        /* 两幅图并排，等比例缩放到同一高度（IMG_H）。
           width:auto 保证不拉伸变形；容器 overflow-x:auto 兜住超宽图，不裁剪。 */
        .images {
            display: flex;
            gap: 20px;
            margin: 15px 0;
            align-items: flex-start;
            overflow-x: auto;
        }
        .image-container {
            flex: 0 0 auto;
            text-align: center;
        }
        .image-label {
            font-weight: bold;
            color: #555;
            margin-bottom: 10px;
            padding: 8px;
            background: #e3f2fd;
            border-radius: 4px;
        }
        .image-container img {
            height: 420px;
            width: auto;
            display: block;
            border: 2px solid #ddd;
            border-radius: 4px;
        }
        .path-hint {
            font-size: 11px;
            color: #999;
            margin-top: 6px;
            word-break: break-all;
        }
        .scores {
            margin-top: 15px;
            padding: 15px;
            background: #e8f5e9;
            border-radius: 4px;
        }
        .score-title {
            font-weight: bold;
            color: #2e7d32;
            margin-bottom: 10px;
        }
        .score-item {
            font-size: 13px;
            padding: 5px 0;
            color: #333;
        }
        .verdict-pass {
            display: inline-block;
            padding: 4px 12px;
            background: #4CAF50;
            color: white;
            border-radius: 12px;
            font-size: 12px;
            font-weight: bold;
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🎯 SFT训练集 Pass样本质量检查</h1>
        <div class="stats">
            <p>随机抽取 50 个 verdict=pass 的样本 | 数据源: sft_train_pass_only.jsonl</p>
        </div>
    </div>
"""

    for idx, sample in enumerate(samples, 1):
        uid = sample.get('uid', 'unknown')
        op = sample.get('op', 'unknown')
        instruction = sample.get('instruction', 'N/A')
        verdict = sample.get('verdict', 'unknown')
        min_score = sample.get('min_score', 'N/A')
        min_score_dp = sample.get('min_score_dp', 'N/A')
        source_subset = sample.get('source_subset', 'N/A')
        elapsed_s = sample.get('elapsed_s', 'N/A')

        # 获取图片路径，转为相对于项目根目录的路径（HTTP 服务器根目录）
        src_rel = path_to_relative(sample.get('src_path', ''))
        tgt_rel = path_to_relative(sample.get('tgt_path', ''))

        html += f"""
    <div class="sample">
        <div class="sample-header">
            样本 #{idx} - {uid}
        </div>
        <div class="sample-content">
            <div class="meta-info">
                <div class="meta-item">
                    <span class="meta-label">UID:</span>
                    <span class="meta-value">{uid}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">操作类型:</span>
                    <span class="meta-value">{op}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">数据来源:</span>
                    <span class="meta-value">{source_subset}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">验证结果:</span>
                    <span class="verdict-pass">{verdict}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">最低得分:</span>
                    <span class="meta-value">{min_score} ({min_score_dp})</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">耗时:</span>
                    <span class="meta-value">{elapsed_s}s</span>
                </div>
            </div>

            <div class="instruction">
                <div class="instruction-label">📝 编辑指令</div>
                <div class="instruction-text">{instruction}</div>
            </div>

            <div class="images">
                <div class="image-container">
                    <div class="image-label">🖼️ 源图片</div>
                    <a href="/{src_rel}" target="_blank">
                        <img src="/{src_rel}" alt="source" loading="lazy">
                    </a>
                    <div class="path-hint">{src_rel}</div>
                </div>
                <div class="image-container">
                    <div class="image-label">✨ 编辑后图片</div>
                    <a href="/{tgt_rel}" target="_blank">
                        <img src="/{tgt_rel}" alt="target" loading="lazy">
                    </a>
                    <div class="path-hint">{tgt_rel}</div>
                </div>
            </div>
"""

        # 添加详细评分
        dp_scores = sample.get('dp_scores', {})
        if dp_scores:
            html += """
            <div class="scores">
                <div class="score-title">📊 各维度评分详情</div>
"""
            for dp_name, dp_data in dp_scores.items():
                score = dp_data.get('score', 'N/A')
                violations = dp_data.get('num_violations', 0)
                html += f"""
                <div class="score-item">
                    <strong>{dp_name}:</strong> Score={score}, Violations={violations}
                </div>
"""
            html += """
            </div>
"""

        html += """
        </div>
    </div>
"""

    html += """
</body>
</html>
"""

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"HTML已生成: {output_path}")


def main():
    INPUT = Path("rubric_learning_v6/rounds/round3/sft_train_pass_only_fixed.jsonl")
    OUTPUT = Path("rubric_learning_v6/rounds/round3/sample_quality_check_50.html")

    # 读取所有pass样本
    pass_samples = []
    with open(INPUT) as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                pass_samples.append(d)

    print(f"总pass样本数: {len(pass_samples)}")

    # 随机抽取50个
    random.seed(42)
    selected = random.sample(pass_samples, min(50, len(pass_samples)))

    print(f"抽取样本数: {len(selected)}")

    # 生成HTML
    generate_html(selected, OUTPUT)
    print(f"\n可以在浏览器中打开查看: {OUTPUT}")


if __name__ == "__main__":
    main()
