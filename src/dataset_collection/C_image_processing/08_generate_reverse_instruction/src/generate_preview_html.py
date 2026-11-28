#!/usr/bin/env python3
"""Preview 08 reverse_info results as a standalone, annotatable HTML page.

Example (run from 08_generate_reverse_instruction):
    python -m src.generate_preview_html --jsonl outputs/judge_and_fix_reverse/\
pico-banana-400k/pico/sft/hc_labeled.jsonl --num-samples 30
"""
import argparse
import base64
from collections import Counter
from datetime import datetime
import html
import json
import mimetypes
from pathlib import Path
import random


MODULE_DIR = Path(__file__).resolve().parents[1]


def escape(value):
    return html.escape(str(value), quote=True)


def pretty(value):
    return escape(json.dumps(value, ensure_ascii=False, indent=2))


def load_samples(jsonl_path, num_samples=30, seed=42, verdict="all"):
    """Count all results, then reservoir-sample eligible records with bounded memory."""
    rng = random.Random(seed)
    stats = Counter(total=0, processed=0, unprocessed=0, eligible=0, passed=0, failed=0)
    selected = []
    with Path(jsonl_path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{jsonl_path}:{line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"{jsonl_path}:{line_number}: expected an object")
            stats["total"] += 1
            info = record.get("reverse_info") or {}
            summary = info.get("summary") or {}
            status = summary.get("reverse_verdict")
            if status not in ("pass", "fail"):
                stats["unprocessed"] += 1
                continue
            stats["processed"] += 1
            stats["passed" if status == "pass" else "failed"] += 1
            if verdict != "all" and status != verdict:
                continue
            stats["eligible"] += 1
            sample = (line_number, record)
            if len(selected) < num_samples:
                selected.append(sample)
            else:
                index = rng.randrange(stats["eligible"])
                if index < num_samples:
                    selected[index] = sample
    return sorted(selected, key=lambda item: item[0]), stats


def resolve_image(raw_path, jsonl_path, image_base=None):
    """Prefer an explicit image base, then saved paths and input/module locations."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path if path.is_file() else None
    roots = [Path(image_base).expanduser()] if image_base else []
    roots.extend([Path.cwd(), MODULE_DIR, Path(jsonl_path).resolve().parent])
    for root in roots:
        candidate = root / path
        if candidate.is_file():
            return candidate.resolve()
    return None


def image_panel(label, raw_path, jsonl_path, image_base=None):
    path = resolve_image(raw_path, jsonl_path, image_base)
    if path:
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            content = f'<img src="data:{escape(mime)};base64,{encoded}" alt="{escape(label)}" loading="lazy">'
        except OSError as exc:
            content = f'<div class="missing">无法读取图片：{escape(exc)}</div>'
    else:
        content = '<div class="missing">图片不存在或未记录路径</div>'
    return f'<figure><figcaption>{escape(label)}</figcaption>{content}<div class="path">{escape(raw_path or "")}</div></figure>'


def text_box(label, text):
    return f'<section class="instruction"><h3>{escape(label)}</h3><div class="text">{escape(text or "未记录")}</div></section>'


def json_detail(label, value):
    return f'<details><summary>{escape(label)}</summary><pre>{pretty(value)}</pre></details>'


def edit_table(entries, review=False):
    if not entries:
        return '<p class="muted">无逐项记录。</p>'
    columns = [("edit_id", "ID"), ("edit", "实际变化"), ("in_target", "A′ 当前状态"),
               ("in_source", "A 目标状态")]
    if review:
        columns.extend([("reverse_clause", "反向指令原句"), ("ends_at", "执行后状态"),
                        ("checks", "判定 / 票数"), ("note", "审查证据")])
    rows = []
    for entry in entries:
        cells = []
        for key, _ in columns:
            if key == "checks":
                votes = entry.get("vote_distribution") or {}
                value = "\n".join(f'{field}: {entry.get(field, "未记录")} ({votes.get(field, "无票数")})'
                                  for field in ("present", "grounded", "workable", "matches_source"))
            else:
                value = entry.get(key, "")
            cells.append(f'<td>{escape(value)}</td>')
        rows.append('<tr>' + ''.join(cells) + '</tr>')
    header = ''.join(f'<th>{escape(label)}</th>' for _, label in columns)
    return '<div class="table-scroll"><table><thead><tr>' + header + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'


def render_sample(line_number, record, jsonl_path, image_base=None):
    info = record["reverse_info"]
    summary = info.get("summary") or {}
    generated = info.get("generate_info") or {}
    judge = info.get("judge_info") or {}
    status = summary.get("reverse_verdict", "unknown")
    uid = str(record.get("uid", f"line-{line_number}"))
    source_path = info.get("src_path")
    if not resolve_image(source_path, jsonl_path) and image_base:
        source_path = record.get("real_image_ref") or source_path
    images = image_panel("A′ · 反向编辑的输入", info.get("tgt_path"), jsonl_path)
    images += image_panel("A · 反向编辑的目标", source_path, jsonl_path, image_base)
    forward = info.get("forward_instruction") or (record.get("forward_info") or {}).get("summary", {}).get("instruction")
    instructions = text_box("已校验的正向指令 · A → A′", forward)
    instructions += text_box("反向初稿 · A′ → A", generated.get("instruction"))
    instructions += text_box("最终反向指令 · A′ → A", summary.get("instruction"))
    inventory = generated.get("restored_state", judge.get("restored_state", []))
    findings = '<h3>最终逐项审查</h3>' + edit_table(judge.get("grounding", []), review=True)
    findings += json_detail("清单外问题 / 最终失败原因", {
        "other_issues_failed": judge.get("other_issues_failed"),
        "other_issues": judge.get("other_issues", []),
        "fail_reasons": summary.get("final_fail_reasons", judge.get("fail_reasons", [])),
    })
    rounds = []
    for review in judge.get("review_history", []):
        label = f'第 {review.get("attempt", "?")} 轮 · {review.get("ensemble_verdict", "unknown")}'
        body = text_box("本轮审查的反向指令", review.get("instruction"))
        body += edit_table(review.get("ensemble_grounding", []), review=True)
        body += json_detail("本轮清单外问题", review.get("ensemble_other_issues", []))
        body += json_detail("本轮各模型完整审查结果", review.get("model_votes", []))
        rounds.append(f'<details><summary>{escape(label)}</summary>{body}</details>')
    if not rounds:
        rounds.append(json_detail("各模型完整审查结果", judge.get("model_votes", [])))
    return f'''<article class="card" data-key="{escape(uid)}:{line_number}" data-line="{line_number}" data-uid="{escape(uid)}" data-status="{escape(status)}">
<header><strong>{escape(uid)}</strong> <span class="badge {escape(status)}">{escape(status)}</span>
<span class="muted">Fix {escape(summary.get('fix_attempts', 0))} 次 · JSONL 第 {line_number} 行</span></header>
<div class="images">{images}</div>{instructions}
<details><summary>生成阶段的逐项变化清单</summary>{edit_table(inventory)}</details>
{findings}<details><summary>逐轮审查历史（{len(judge.get('review_history', []))} 轮）</summary>{''.join(rounds)}</details>
{json_detail('最后一次 Fix 返回', info.get('fix_info'))}
{json_detail('最终结果摘要', summary)}
<div class="annotation"><span>人工评价：</span><button data-rating="good">合格</button>
<button data-rating="bad">不合格</button><button data-rating="skip">跳过</button>
<input class="note" aria-label="人工备注" placeholder="备注：遗漏、方向、指代等问题"></div></article>'''


STYLE = """
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#080d16;color:#e5eaf2}
body{max-width:1500px;margin:auto;padding:24px;line-height:1.6}h1{margin:0}h3{font-size:15px;margin:8px 0}
.toolbar,.card{background:#111b2b;border:1px solid #293750;border-radius:12px;padding:20px;margin-bottom:20px}
.toolbar{position:sticky;top:0;z-index:2}.muted,.path{color:#a1adc0;font-size:13px}.path{overflow-wrap:anywhere}
header{display:flex;gap:14px;flex-wrap:wrap;align-items:center}.badge{padding:2px 12px;border-radius:20px;background:#34445d}
.pass{background:#11543d}.fail{background:#7b2933}.images{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:16px 0}
figure{margin:0;min-width:0}figcaption{font-weight:600;margin-bottom:6px}img{width:100%;height:420px;object-fit:contain;background:#080d16;border-radius:8px}
.missing{height:180px;display:grid;place-items:center;border:1px dashed #64748b}.instruction{background:#19263a;padding:12px 16px;border-left:3px solid #38bdf8;margin:12px 0}
.text,td{white-space:pre-wrap;overflow-wrap:anywhere}details{margin:12px 0;border:1px solid #293750;padding:10px;border-radius:6px}summary{cursor:pointer;color:#8dd9ff}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}.table-scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid #34445d;padding:10px;text-align:left;min-width:100px;vertical-align:top}
button,select,input{font:inherit;background:#203049;color:#e5eaf2;border:1px solid #526782;border-radius:6px;padding:6px 12px}button{cursor:pointer}button.selected{background:#17648c;border-color:#7dd3fc}.annotation{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:18px}.note{flex:1;min-width:200px}
[hidden]{display:none!important}@media(max-width:750px){body{padding:10px}.images{grid-template-columns:1fr}img{height:320px}.toolbar{position:static}}
"""

SCRIPT = r"""
const meta = JSON.parse(document.getElementById('metadata').textContent);
const storageKey = 'reverse-preview:' + meta.input;
let annotations = {};
try { annotations = JSON.parse(localStorage.getItem(storageKey) || '{}') || {}; } catch (_) {}
const cards = [...document.querySelectorAll('.card')];
function refresh(card) {
  const saved = annotations[card.dataset.key] || {};
  card.querySelectorAll('[data-rating]').forEach(b => b.classList.toggle('selected', b.dataset.rating === saved.rating));
  document.getElementById('annotated').textContent = cards.filter(c => annotations[c.dataset.key]?.rating).length;
}
function save(card, rating) {
  annotations[card.dataset.key] = {uid:card.dataset.uid, line:Number(card.dataset.line),
    rating:rating ?? annotations[card.dataset.key]?.rating ?? null,
    note:card.querySelector('.note').value, timestamp:new Date().toISOString()};
  try {localStorage.setItem(storageKey, JSON.stringify(annotations));} catch (_) {}
  refresh(card);
}
cards.forEach(card => {
  card.querySelector('.note').value = annotations[card.dataset.key]?.note || '';
  card.querySelector('.note').addEventListener('input', () => save(card));
  card.querySelectorAll('[data-rating]').forEach(b => b.addEventListener('click', () => save(card,b.dataset.rating)));
  refresh(card);
});
document.getElementById('filter').addEventListener('change', event => {
  cards.forEach(card => card.hidden = event.target.value !== 'all' && card.dataset.status !== event.target.value);
});
document.getElementById('export').addEventListener('click', () => {
  const data = {...meta, export_time:new Date().toISOString(),
    annotations:cards.map(c => annotations[c.dataset.key]).filter(Boolean)};
  const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const link = document.createElement('a'); link.href=url; link.download='reverse_annotations.json';
  link.click(); setTimeout(() => URL.revokeObjectURL(url),1000);
});
"""


def generate_html(jsonl_path, output_path, image_base_path=None, num_samples=30, seed=42, verdict="all"):
    if num_samples <= 0:
        raise ValueError("num_samples must be positive")
    jsonl_path = Path(jsonl_path).resolve()
    samples, stats = load_samples(jsonl_path, num_samples, seed, verdict)
    cards = ''.join(render_sample(line, record, jsonl_path, image_base_path) for line, record in samples)
    if not cards:
        cards = '<p>没有符合条件的 reverse_info 结果。未处理的记录不作为 pass 或 fail 展示。</p>'
    metadata = {"input": str(jsonl_path), "seed": seed, "verdict": verdict,
                "preview_samples": len(samples), "stats": dict(stats)}
    # Prevent JSON text from terminating its script element.
    payload = json.dumps(metadata, ensure_ascii=False).replace('<', '\\u003c')
    output = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>反向指令结果预览</title>
<style>{STYLE}</style></head><body><div class="toolbar"><h1>反向指令结果预览 · A′ → A</h1>
<div class="path">{escape(jsonl_path)}</div><div class="muted">生成时间：{datetime.now().isoformat(timespec='seconds')}</div>
<p>总记录 {stats['total']} · 已处理 {stats['processed']} · pass {stats['passed']} · fail {stats['failed']} · 无结果 {stats['unprocessed']} · 本页抽样 {len(samples)}</p>
<label>本页筛选 <select id="filter"><option value="all">全部</option><option value="pass">pass</option><option value="fail">fail</option></select></label>
<button id="export">导出人工评价</button> 已评价 <span id="annotated">0</span>
</div>{cards}<script id="metadata" type="application/json">{payload}</script><script>{SCRIPT}</script></body></html>'''
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output, encoding="utf-8")
    print(f"Generated: {output_path} ({len(samples)} samples; {stats['processed']} processed records)")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jsonl', required=True, type=Path, help='08 输出的 hc_labeled.jsonl')
    parser.add_argument('--output', type=Path, help='输出 HTML；默认在 08/outputs/preview/ 下')
    parser.add_argument('--image-base', help='源图目录；优先使用 reverse_info 保存的现存源图路径')
    parser.add_argument('--num-samples', type=int, default=30)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--verdict', choices=('all', 'pass', 'fail'), default='all', help='抽样前筛选结果')
    args = parser.parse_args()
    if args.num_samples <= 0:
        parser.error('--num-samples must be positive')
    if not args.jsonl.is_file():
        parser.error(f'JSONL not found: {args.jsonl}')
    label = '_'.join(args.jsonl.parent.parts[-3:])
    output = args.output or MODULE_DIR / 'outputs' / 'preview' / f'preview_reverse_{label}.html'
    generate_html(args.jsonl, output, args.image_base, args.num_samples, args.seed, args.verdict)


if __name__ == '__main__':
    main()
