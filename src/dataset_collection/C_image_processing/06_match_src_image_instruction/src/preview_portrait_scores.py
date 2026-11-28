#!/usr/bin/env python3
"""从 02 的现有 JSONL 统计源图人像美学分，生成源图 / original tgt 对照 HTML。

不调用模型；仅依赖 Pillow。默认按真实源图路径跨 subset 去重，
只展示 is_portrait=true 的图片，每个数据集、每个分数随机抽 12 张。
目标图来自原数据集 target_images；多轮记录展示 final_image_ref。
同一源图多条指令时，展示首条有效评分记录的原始指令和目标图。

    python -m src.preview_portrait_scores --per-score 12 --seed 42
    python -m src.preview_portrait_scores --include-non-portraits

Notebook 可用 runpy.run_path 加载，再调用 build_report(per_score=12)。
返回 HTML、统计 CSV、抽样 JSONL 路径；HTML 使用 data URI，无需图片服务器。
"""

import argparse
import base64
import csv
import html
import io
import json
import math
import random
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from image_paths import resolve_image_path

from PIL import Image, ImageOps


MODULE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = MODULE_DIR.parents[3]
DEFAULT_INPUT = MODULE_DIR / "outputs/02_judge_image_quality"
DEFAULT_IMAGES = PROJECT_DIR / "data/source_image_download"
DEFAULT_OUTPUT = MODULE_DIR / "outputs/preview/portrait_scores"
DATASETS = {"pico-banana-400k": "pico", "gpt-image-edit-1.5m": "gie"}


def collect_images(input_root, image_root):
    """流式读正式结果（忽略 tmp/bak），保留轻量图级索引和审计计数。

    同一路径有不一致评分时使用按文件路径、行号排序遇到的首条有效评分，
    并显式记录冲突；这不是重新评分，也不推断哪一条评分更新。
    """
    images = {}
    audit = {name: Counter() for name in DATASETS.values()}
    files = []
    for source, dataset in DATASETS.items():
        paths = sorted((input_root / source).rglob("hc_labeled.jsonl"))
        audit[dataset]["files"] = len(paths)
        for path in paths:
            files.append(str(path))
            subset = path.parent.relative_to(input_root / source).as_posix()
            with path.open(encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, 1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"JSONL 解析失败：{path}:{line_number}: {exc}") from exc
                    if not isinstance(row, dict):
                        raise ValueError(f"记录不是 JSON 对象：{path}:{line_number}")
                    audit[dataset]["records"] += 1
                    info = row.get("real_image_ref_portrait_info")
                    if not isinstance(info, dict):
                        audit[dataset]["unscored_records"] += 1
                        continue
                    score = info.get("aesthetic_score")
                    portrait = info.get("is_portrait")
                    if (isinstance(score, bool) or not isinstance(score, (int, float))
                            or not math.isfinite(score) or not 1 <= score <= 10
                            or int(score) != score or not isinstance(portrait, bool)):
                        audit[dataset]["invalid_score_records"] += 1
                        continue
                    ref = row.get("real_image_ref")
                    if not isinstance(ref, str) or not ref.strip():
                        audit[dataset]["missing_ref_records"] += 1
                        continue
                    base = (image_root / "pico_download/outputs/source_images" if dataset == "pico"
                            else image_root / "gpt_image_1_5m_download/outputs/source_images" / subset.split("/")[0])
                    image_path = resolve_image_path(base, ref).resolve()
                    key = (dataset, str(image_path))
                    audit[dataset]["scored_records"] += 1
                    if key in images:
                        old = images[key]
                        old["record_count"] += 1
                        if subset not in old["subsets"]:
                            old["subsets"].append(subset)
                        if (old["score"], old["is_portrait"]) != (score, portrait):
                            audit[dataset]["conflicting_records"] += 1
                            if not old["score_conflict"]:
                                audit[dataset]["conflicting_images"] += 1
                            old["score_conflict"] = True
                        continue
                    images[key] = {
                        "dataset": dataset, "score": int(score), "is_portrait": portrait,
                        "uid": row.get("uid"), "real_image_ref": ref,
                        "source_subset": subset,
                        "instructions": row.get("instructions") or [],
                        "tgt_image_ref": row.get("tgt_image_ref") or [],
                        "intermediate_images": row.get("intermediate_images") or [],
                        "final_image_ref": row.get("final_image_ref"),
                        "image_path": str(image_path), "subsets": [subset], "record_count": 1,
                        "aesthetic_note": info.get("aesthetic_note", ""),
                        "portrait_note": info.get("portrait_note", ""), "photo": info.get("photo", ""),
                        "source_jsonl": str(path), "source_line": line_number, "score_conflict": False,
                    }
    if not files:
        raise FileNotFoundError(f"没有找到 pico/gie 的 hc_labeled.jsonl：{input_root}")
    return list(images.values()), audit, files


def thumbnail_data_uri(path, max_side):
    with Image.open(path) as source:
        source.thumbnail((max_side, max_side))
        im = ImageOps.exif_transpose(source).convert("RGB")
        buffer = io.BytesIO()
        im.save(buffer, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def escaped(value):
    return html.escape(str(value if value is not None else ""), quote=True)


def original_targets(row, image_root):
    """按代表记录的原始引用解析目标图；不从其他 UID 或生成池借图。"""
    refs = row.get("tgt_image_ref") or []
    if isinstance(refs, str):
        refs = [refs]
    field = "tgt_image_ref"
    if not refs and row.get("final_image_ref"):
        refs = [row["final_image_ref"]]
        field = "final_image_ref"
    if not refs and row.get("intermediate_images"):
        refs = [row["intermediate_images"][-1]]
        field = "intermediate_images[-1]"
    targets = []
    for ref in dict.fromkeys(refs):
        if not isinstance(ref, str) or not ref.strip():
            continue
        relative = Path(ref)
        if row["dataset"] == "pico":
            # 下载目录保留 images/ 后的 positive-edit/ 或 multi-turn/ 结构。
            base = image_root / "pico_download/outputs/target_images/generator/nano-banana/round0/png"
            if relative.parts and relative.parts[0] == "images":
                relative = Path(*relative.parts[1:])
            target = base / relative
        else:
            # GIE 下载器按数据集、目标引用文件名保存为 JPEG。
            base = image_root / "gpt_image_1_5m_download/outputs/target_images" / row["source_subset"].split("/")[0]
            target = resolve_image_path(base, relative.stem + ".jpg", target=True)
        targets.append({"ref": ref, "field": field, "image_path": str(target.resolve())})
    return targets


def target_panels(row, image_root, max_side, failures):
    targets = original_targets(row, image_root)
    panels = []
    for index, target in enumerate(targets, 1):
        label = "Original tgt" + (f" {index}" if len(targets) > 1 else "")
        if target["field"] != "tgt_image_ref":
            label += " · 多轮最终结果"
        try:
            uri = thumbnail_data_uri(target["image_path"], max_side)
            target["status"] = "shown"
            content = f"<img loading='lazy' src='{uri}' alt='{escaped(label)}'>"
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            target["status"] = "missing" if not Path(target["image_path"]).is_file() else "unreadable"
            target["error"] = str(exc)
            failures.append({"kind": "original_tgt", "uid": row["uid"], **target})
            content = "<div class='missing'>原始目标图本地缺失或无法读取</div>"
        panels.append(f"<figure><figcaption>{escaped(label)}</figcaption>{content}</figure>")
    if not targets:
        panels.append("<figure><figcaption>Original tgt</figcaption><div class='missing'>记录中没有原始目标图引用</div></figure>")
    return targets, "".join(panels)


STYLE = """
.portrait-report {font:15px/1.6 system-ui,sans-serif;color:#1e293b;background:#f1f5f9;padding:24px;max-width:1800px;margin:auto}
.portrait-report * {box-sizing:border-box}
.portrait-report h1 {margin:0;font-size:28px}
.portrait-report h2 {margin-top:32px}
.portrait-report .muted {color:#64748b}
.portrait-report table {border-collapse:collapse;background:white;width:100%;margin:16px 0}
.portrait-report th,.portrait-report td {padding:8px 12px;border:1px solid #dbe3ee;text-align:right}
.portrait-report th:first-child,.portrait-report td:first-child {text-align:left}
.portrait-report .grid {display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,620px),1fr));gap:18px}
.portrait-report .card {background:white;border:1px solid #dbe3ee;border-radius:12px;overflow:hidden}
.portrait-report .pair {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px}
.portrait-report figure {margin:0;min-width:0}
.portrait-report figcaption {padding:8px;text-align:center;font-weight:600;background:#f8fafc}
.portrait-report .missing {height:300px;display:grid;place-items:center;text-align:center;padding:20px;background:#fff7ed;color:#9a3412}
.portrait-report .card img {display:block;width:100%;height:300px;object-fit:contain;background:#e2e8f0;cursor:zoom-in}
.portrait-report .body {padding:14px;overflow-wrap:anywhere}
.portrait-report .badge {display:inline-block;background:#e0e7ff;color:#3730a3;border-radius:6px;padding:2px 8px;font-weight:600}
.portrait-report .warning {color:#b45309}
.portrait-report .note {margin:10px 0;font-size:14px}
.portrait-report details {font-size:12px;margin-top:10px}
.portrait-report nav {display:flex;gap:8px;flex-wrap:wrap;margin:18px 0}
.portrait-report nav a {padding:5px 10px;background:white;border-radius:6px;color:#334155}
.portrait-report dialog {border:0;padding:12px;border-radius:12px;max-width:95vw;max-height:95vh}
.portrait-report dialog img {max-width:88vw;max-height:82vh;object-fit:contain;display:block}
.portrait-report dialog::backdrop {background:#000a}
"""


def build_report(input_root=DEFAULT_INPUT, image_root=DEFAULT_IMAGES,
                 output_dir=DEFAULT_OUTPUT, scores=range(3, 11), per_score=12,
                 seed=42, max_side=720, include_non_portraits=False):
    """写出 report.html、stats.csv、samples.jsonl、audit.json；返回输出路径和统计。"""
    scores = list(dict.fromkeys(scores))
    if not scores or any(isinstance(s, bool) or not isinstance(s, int) or not 1 <= s <= 10 for s in scores):
        raise ValueError("scores 必须是 1–10 之间的整数列表")
    if per_score < 1 or max_side < 1:
        raise ValueError("per_score 和 max_side 必须为正整数")
    input_root, image_root, output_dir = map(lambda p: Path(p).expanduser().resolve(),
                                             (input_root, image_root, output_dir))
    images, audit, files = collect_images(input_root, image_root)
    output_dir.mkdir(parents=True, exist_ok=True)
    mode = "全部已评分图（含非人像）" if include_non_portraits else "仅 is_portrait=true"
    parts = ["<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width, initial-scale=1'>",
             f"<title>Pico / GIE 人像美学分预览</title><style>{STYLE}</style></head><body>",
             "<main class='portrait-report'><h1>Pico / GIE · 人像美学分预览</h1>",
             f"<p>展示范围：<b>{mode}</b>。每档最多 {per_score} 张，随机种子 {seed}。</p>",
             "<p class='muted'>分数来自 real_image_ref_portrait_info.aesthetic_score（VLM 人像作品美学分，非 CLIP 分数）。"
             "按数据集 + 解析后的源图路径跨子集去重，不按指令条数计数。仅统计已有有效评分，"
             "不代表原始数据集整体分布；无评分记录不补分。图片保持比例、未经裁剪，点击可放大。</p>",
             "<p>左侧为 Source（分数仅针对源图），右侧为原数据集的 Original tgt。"
             "同一源图多条指令时，使用首条有效评分记录的目标图与原始指令；多轮展示最终结果。"
             "目标图缺失会保留源图并标注。</p>"]
    stats, samples, sections, failures = [], [], [], []
    for dataset in DATASETS.values():
        dataset_images = [r for r in images if r["dataset"] == dataset]
        for score in scores:
            group = [r for r in dataset_images if r["score"] == score]
            portraits = [r for r in group if r["is_portrait"]]
            eligible = group if include_non_portraits else portraits
            existing = [r for r in eligible if Path(r["image_path"]).is_file()]
            candidates = sorted(existing, key=lambda r: r["image_path"])
            random.Random(f"{seed}:{dataset}:{score}").shuffle(candidates)
            cards = []
            for row in candidates:
                if len(cards) >= per_score:
                    break
                try:
                    uri = thumbnail_data_uri(row["image_path"], max_side)
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    failures.append({"kind": "source", "image_path": row["image_path"], "error": str(exc)})
                    continue
                targets, panels = target_panels(row, image_root, max_side, failures)
                row["original_targets"] = targets
                samples.append(row)
                status = "人像" if row["is_portrait"] else "非人像"
                conflict = " · 存在评分冲突，使用首条" if row["score_conflict"] else ""
                instructions = row["instructions"]
                if isinstance(instructions, str):
                    instructions = [instructions]
                instruction_html = ("<ol>" + "".join(f"<li>{escaped(text)}</li>" for text in instructions) + "</ol>"
                                    if instructions else "<p class='muted'>记录中无原始编辑指令</p>")
                target_details = "".join(
                    f"<p>目标引用 ({escaped(t['field'])}): {escaped(t['ref'])}<br>"
                    f"目标路径: {escaped(t['image_path'])}<br>状态: {escaped(t['status'])}</p>" for t in targets)
                cards.append(
                    f"<article class='card'><div class='pair'><figure><figcaption>Source · {score} 分</figcaption>"
                    f"<img loading='lazy' src='{uri}' alt='{escaped(row['real_image_ref'])}'></figure>{panels}</div>"
                    f"<div class='body'><span class='badge'>{dataset} · 源图 {score} 分 · {status}</span>"
                    f"<div class='note'>{escaped(row['aesthetic_note'])}</div>"
                    f"<div class='note'><b>原始编辑指令</b>{instruction_html}</div>"
                    f"<div class='muted'>配对记录：{escaped(row['source_subset'])} · {escaped(row['uid'])}</div>"
                    f"<div class='warning'>{escaped(conflict)}</div>"
                    f"<details><summary>图片路径、UID 与判定说明</summary>"
                    f"<p>UID: {escaped(row['uid'])}<br>源图: {escaped(row['image_path'])}<br>"
                    f"引用子集: {escaped(', '.join(row['subsets']))}<br>"
                    f"引用记录数: {row['record_count']}<br>"
                    f"评分来源: {escaped(row['source_jsonl'])}:{row['source_line']}</p>"
                    f"{target_details}"
                    f"<p>人像说明: {escaped(row['portrait_note'])}</p>"
                    f"<p>图像描述: {escaped(row['photo'])}</p></details></div></article>"
                )
            stat = dict(dataset=dataset, score=score, all_unique=len(group),
                        portrait_unique=len(portraits), non_portrait_unique=len(group)-len(portraits),
                        eligible_unique=len(eligible), existing_images=len(existing),
                        missing_images=len(eligible)-len(existing), shown=len(cards))
            stats.append(stat)
            sections.append(f"<section id='{dataset}-{score}'><h2>{dataset.upper()} · {score} 分</h2>"
                            f"<p>符合展示条件 {len(eligible):,} 张 · 本地存在 {len(existing):,} 张 · 展示 {len(cards)} 张</p>"
                            + ("<div class='grid'>" + "".join(cards) + "</div>" if cards else
                               "<p class='muted'>此档暂无可展示图片（请结合统计表区分无样本与文件缺失）。</p>")
                            + "</section>")
    parts.append("<table><thead><tr><th>数据集</th><th>分数</th><th>全部唯一图</th>"
                 "<th>人像</th><th>非人像</th><th>符合展示条件</th><th>本地缺失</th><th>展示</th></tr></thead><tbody>")
    columns = ("dataset", "score", "all_unique", "portrait_unique", "non_portrait_unique", "eligible_unique", "missing_images", "shown")
    for row in stats:
        parts.append("<tr>" + "".join(f"<td>{escaped(row[k])}</td>" for k in columns) + "</tr>")
    parts.append("</tbody></table><details><summary>数据覆盖与去重规则</summary>")
    for dataset, counts in audit.items():
        parts.append(f"<p>{dataset}: 正式结果文件 {counts['files']} 个；记录 {counts['records']:,} 条；"
                     f"有效评分记录 {counts['scored_records']:,} 条；无 real_image_ref_portrait_info {counts['unscored_records']:,} 条；"
                     f"分数/人像标记无效 {counts['invalid_score_records']:,} 条；缺源图引用 {counts['missing_ref_records']:,} 条；"
                     f"评分冲突图 {counts['conflicting_images']:,} 张。</p>")
    parts.append("<p>同图存在分数或人像标记冲突时，固定使用按文件路径、行号排序遇到的首条有效结果。"
                 "计数涵盖请求分档的全部有效图；源图读取失败会继续抽取候选图，目标图读取失败则保留源图。"
                 "读取失败详情记录在 audit.json。"
                 "未被抽中的文件不检查是否损坏；去重依据路径，不检测不同路径的相同像素。</p></details>")
    parts.append("<nav>" + "".join(f"<a href='#{d}-{s}'>{d} {s} 分</a>" for d in DATASETS.values() for s in scores) + "</nav>")
    parts.extend(sections)
    parts.append("<dialog><form method='dialog'><button>关闭</button></form><img alt='放大预览'></dialog></main>"
                 "<script>document.querySelectorAll('.portrait-report').forEach(root=>{"
                 "const dialog=root.querySelector('dialog');root.addEventListener('click',e=>{"
                 "if(e.target.matches('.card img')){dialog.querySelector('img').src=e.target.src;dialog.showModal();}"
                 "});});</script></body></html>")
    html_path = output_dir / "report.html"
    html_path.write_text("\n".join(parts), encoding="utf-8")
    with (output_dir / "stats.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(stats[0]))
        writer.writeheader()
        writer.writerows(stats)
    with (output_dir / "samples.jsonl").open("w", encoding="utf-8") as f:
        for row in samples:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (output_dir / "audit.json").write_text(json.dumps({
        "input_files": files, "counts": audit, "thumbnail_errors": failures,
        "original_targets": {
            "shown": sum(t["status"] == "shown" for r in samples for t in r["original_targets"]),
            "unavailable": sum(t["status"] != "shown" for r in samples for t in r["original_targets"]),
            "samples_without_reference": sum(not r["original_targets"] for r in samples),
        },
        "options": {"scores": scores, "per_score": per_score, "seed": seed,
                    "max_side": max_side, "include_non_portraits": include_non_portraits},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"html": html_path, "csv": output_dir / "stats.csv",
            "samples": output_dir / "samples.jsonl", "audit": output_dir / "audit.json", "stats": stats}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-root", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--image-root", type=Path, default=DEFAULT_IMAGES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--scores", type=int, nargs="+", default=list(range(3, 11)))
    parser.add_argument("--per-score", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-side", type=int, default=720)
    parser.add_argument("--include-non-portraits", action="store_true")
    result = build_report(**vars(parser.parse_args()))
    print("dataset score portraits non_portraits missing shown")
    for r in result["stats"]:
        print(r["dataset"], r["score"], r["portrait_unique"], r["non_portrait_unique"], r["missing_images"], r["shown"])
    for key in ("html", "csv", "samples", "audit"):
        print(f"{key}: {result[key]}")


if __name__ == "__main__":
    main()
