#!/usr/bin/env python3
"""统计 04 评估状态，并生成有/无合格图的六组完整候选对照。只读数据，不调用模型。"""
from __future__ import annotations

import base64
import argparse
from collections import Counter
import html
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image, ImageOps

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE / "outputs/04_loop_generate_until_pass"
OUT = MODULE / "outputs/manual/best_qualified_review_20261205"
SAMPLE_SUBSETS = {"imgedit/imgedit/hybrid", "omniedit_original/original", "pico-banana-400k/pico/multi-turn"}


def thresholds(info):
    config = info.get("evaluation_config") or {}
    return {key: info.get(key + "_threshold", config.get(key + "_threshold", default))
            for key, default in (("Q", 6), ("C", 7), ("E", 7), ("P", 7))}


def metrics(entry, limits):
    answers = entry.get("results") or []
    groups = {"Q": answers}
    for key, tag in (("C", "correctness"), ("E", "edit_visual_quality"), ("P", "preserve_quality")):
        groups[key] = [row for row in answers if row["cep_usage"][tag]]
    result = {}
    for key, rows in groups.items():
        scores = [row["quality_score"] for row in rows]
        result[key] = {"min": min(scores) if scores else None,
                       "mean": sum(scores) / len(scores) if scores else None,
                       "failed": sum(score < limits[key] for score in scores),
                       "total": len(scores),
                       "passed": bool(scores) and all(score >= limits[key] for score in scores)}
    # C 没有题目时当前实现使用 all([])=True。
    if not groups["C"]:
        result["C"]["passed"] = True
    return result


def usable(entry):
    return isinstance(entry, dict) and not entry.get("error") and bool(entry.get("results"))


def scan(resume=None):
    total, subsets, samples = Counter(), [], {}
    completed = {}
    if resume:
        for line in Path(resume).read_text().splitlines():
            row = json.loads(line)
            if 'subset' in row:
                completed[row['subset']] = row
        preview = OUT / 'samples_preview.json'
        if preview.exists():
            for sample in json.loads(preview.read_text()):
                samples[sample['subset'] + ':' + sample['category']] = sample
    for path in sorted(ROOT.rglob("hc_labeled.jsonl")):
        subset = str(path.parent.relative_to(ROOT))
        if subset in completed:
            row = completed[subset]
            total.update({key:value for key,value in row.items() if key != 'subset'})
            subsets.append(row)
            print(json.dumps(row,ensure_ascii=False),flush=True)
            continue
        count = Counter()
        with path.open() as stream:
            for line in stream:
                record = json.loads(line)
                count["records"] += 1
                info = record.get("select_edited_image_info")
                if not isinstance(info, dict):
                    count["no_evaluation_field"] += 1
                    continue
                count["evaluation_records"] += 1
                count["status_" + str(info.get("status", "missing"))] += 1
                entries = info.get("results") or []
                valid = [entry for entry in entries if usable(entry)]
                if info.get("best"):
                    count["with_best"] += 1
                if info.get("best_qualified"):
                    count["with_best_qualified"] += 1
                if not valid:
                    count["no_successful_scores"] += 1
                    continue
                count["with_successful_scores"] += 1
                if not info.get("best"):
                    count["missing_best_despite_success"] += 1
                limits = thresholds(info)
                gates = [metrics(entry, limits) for entry in valid]
                has_qualified = any(all(m[k]["passed"] for k in "QCEP") for m in gates)
                if has_qualified:
                    count["qualified_recomputed"] += 1
                if has_qualified != bool(info.get("best_qualified")):
                    count["qualified_presence_mismatch"] += 1
                has_mean_qualified = False
                for m in gates:
                    count["scored_candidates"] += 1
                    for key in "QCEP":
                        if not m[key]["passed"]:
                            count["candidate_fails_" + key] += 1
                    if (m["Q"]["passed"] and m["C"]["passed"]
                            and all(m[k]["mean"] is not None and m[k]["mean"] >= limits[k] for k in "EP")):
                        has_mean_qualified = True
                if has_mean_qualified:
                    count["qualified_if_ep_mean"] += 1
                category = "有 best_qualified" if info.get("best_qualified") else "无 best_qualified"
                sample_key = subset + ":" + category
                if (subset in SAMPLE_SUBSETS and sample_key not in samples and len(entries) >= 2
                        and len(valid) == len(entries) and info.get("status") in ("accepted", "exhausted")):
                    paths = [(entry.get("image_paths") or {}).get("target") for entry in entries]
                    src = info.get("src_path")
                    if src and Path(src).is_file() and all(p and Path(p).is_file() for p in paths):
                        samples[sample_key] = {"subset": subset, "category": category,
                            "uid": record["uid"], "instruction": info.get("instruction"),
                            "src_path": src, "status": info.get("status"), "thresholds": limits,
                            "best": info.get("best"), "best_qualified": info.get("best_qualified"),
                            "results": entries, "gates": gates,
                            "candidates": (record.get("target_image_info") or {}).get("candidates", [])}
        total.update(count)
        subsets.append({"subset": subset, **count})
        print(json.dumps(subsets[-1], ensure_ascii=False), flush=True)
    return {"total": dict(total), "subsets": subsets}, list(samples.values())


def esc(value):
    return html.escape(str(value))


def photo(path, width=1024):
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
        image.thumbnail((width, width))
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=87)
    return 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode()


def number(value):
    return "—" if value is None else f"{value:.2f}".rstrip("0").rstrip(".")


def render(stats, samples):
    parts = ['''<!doctype html><html lang="zh"><meta charset="utf-8"><title>候选图与 Q/C/E/P 评分对照</title>
<style>body{font:15px/1.6 system-ui;margin:28px;background:#f3f5f8;color:#18212b}h1{font-size:26px}h2{font-size:21px}
section{background:white;padding:22px;margin:26px 0;border-radius:12px}.source{max-width:640px;max-height:600px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:20px}.card{border:1px solid #ccd3de;border-radius:8px;padding:14px;min-width:0}
.card>img{width:100%;height:420px;object-fit:contain;background:#f5f5f5;cursor:zoom-in}img{cursor:zoom-in}table{border-collapse:collapse;width:100%;margin:12px 0}
td,th{border:1px solid #d5dbe5;text-align:left;padding:7px;vertical-align:top}.bad{background:#ffebe8}.good{background:#e8f6ed}.muted{color:#566579}
.tag{display:inline-block;background:#e8edf5;padding:2px 7px;border-radius:4px;margin:2px}details{margin-top:12px}.atomic{font-size:13px}.atomic td:first-child{width:70px}
.reason{white-space:pre-wrap}dialog{border:0;background:#111d;padding:15px;max-width:96vw;max-height:96vh}dialog img{max-width:92vw;max-height:90vh}nav a{margin-right:15px}
</style><h1>全部候选图与 Q/C/E/P 评分对照</h1>
<p>从 hybrid、omniedit original、pico multi-turn 各取一条有合格图和一条无合格图的记录。按文件顺序选择第一条满足条件的记录：至少两张候选、全部评分成功、图片文件可读。该六组用于人工核查，不用于估计整体准确率。</p>
<p><b>维度是 Q/C/E/P（代码中没有 F）。</b>Q 检查全部题目，C 检查 correctness 题目；E/P 显示均分和最低分，但当前合格判定要求对应的<b>每道题</b>均达到门槛。所有分数在本页统一显示为 0–10。best_qualified 只列合格候选中最优的索引；不在该列表中的候选也可能合格。点击图像可放大，展开详情可查看每道题的观察、理由和扣分。</p>''']
    total = stats["total"]
    difference = stats.get('stage_difference_example')
    if difference:
        parts.append(f'<section><h2>03/04 存在评分不同步的记录</h2><p>{esc(difference["uid"])}：03 为 {esc(difference["stage03_status"])}、best_qualified={esc(difference["stage03_best_qualified"])}；04 为 {esc(difference["stage04_status"])}、best_qualified={esc(difference["stage04_best_qualified"])}。共 {difference["candidate_count"]} 张候选，其中 {difference["different_atomic_scores"]} 张的逐题评分内容不同。因此，两阶段现存通过率也受评分版本差异影响，不能直接当作统一评分结果。下方六组图展示 04 当前保存的评分。</p></section>')
    stage03 = stats.get('stage03')
    if stage03:
        parts.append('<section><h2>03 输出与已评估记录</h2><p>输出文件保留前置筛选未通过的记录。下表“有评估结果”按存在 select_edited_image_info 字段统计，包含 error；并不把所有输出行都算作已评估。</p><table><tr><th>数据集</th><th>输出总记录</th><th>有候选图</th><th>有评估结果</th><th>accepted</th><th>exhausted</th><th>error</th></tr>')
        for name, row in stage03['datasets'].items():
            parts.append('<tr>' + ''.join(f'<td>{esc(value)}</td>' for value in [name,row.get('output_records',0),row.get('with_candidate_images',0),row.get('entered_evaluation',0),row.get('status_accepted',0),row.get('status_exhausted',0),row.get('status_error',0)]) + '</tr>')
        parts.append('</table><p>accepted/exhausted/error 是评分选择状态：exhausted 代表评分完成但无合格图；error 代表运行失败，部分候选仍可能已有有效评分。</p></section>')
    denominator = total.get("with_successful_scores", 0)
    ratio = total.get("with_best_qualified", 0) / denominator * 100 if denominator else 0
    parts.append(f'<section><h2>04 全量统计</h2><p>输出记录 {total["records"]:,}；有评估字段 {total.get("evaluation_records",0):,}；至少一张评分成功 {denominator:,}；有 best {total.get("with_best",0):,}；有 best_qualified {total.get("with_best_qualified",0):,}（占成功评分记录 {ratio:.2f}%）。</p>')
    parts.append(f'<p>按评分选择状态统计：accepted {total.get("status_accepted",0):,}；exhausted {total.get("status_exhausted",0):,}；error {total.get("status_error",0):,}。有成功评分但无 best：{total.get("missing_best_despite_success",0)} 条。</p>')
    parts.append(f'<p>仅作规则敏感性比较：保留 Q/C 判定、将 E/P 的逐题门槛替换成各自均分门槛，则 {total.get("qualified_if_ep_mean",0):,} 条记录至少有一张合格图。此比较未改变任何数据，也不代表均分规则更正确。</p>')
    parts.append('<table><tr><th>子集</th><th>成功评分记录</th><th>accepted</th><th>exhausted</th><th>error</th><th>有 best_qualified</th></tr>')
    for row in stats["subsets"]:
        parts.append('<tr>' + ''.join(f'<td>{esc(value)}</td>' for value in [row['subset'],row.get('with_successful_scores',0),row.get('status_accepted',0),row.get('status_exhausted',0),row.get('status_error',0),row.get('with_best_qualified',0)]) + '</tr>')
    parts.append('</table></section><nav>')
    for i, sample in enumerate(samples):
        parts.append(f'<a href="#sample{i}">{i+1}. {esc(sample["category"])} · {esc(sample["subset"])}</a>')
    parts.append('</nav>')
    for i, sample in enumerate(samples):
        limits = sample['thresholds']
        parts.append(f'<section id="sample{i}"><h2>{i+1}. {esc(sample["category"])} · {esc(sample["subset"])}</h2><p>{esc(sample["uid"])}</p>')
        parts.append(f'<p><b>指令：</b>{esc(sample["instruction"])}</p><p>状态：{esc(sample["status"])}；best={esc(sample["best"])}；best_qualified={esc(sample["best_qualified"])}。索引从 0 开始。</p>')
        if sample.get('recomputed_best') is not None and sample['recomputed_best'] != sample['best']:
            parts.append(f'<p class="bad">该记录原有的非空 best 与当前选择器重算不同：当前 best={esc(sample["recomputed_best"])}。本次补齐仅修改空 best，未覆盖旧的非空值；此差异不影响下列逐题分数及 best_qualified。</p>')
        parts.append('<p>逐题门槛：' + '，'.join(f'{key} ≥ {limits[key]}' for key in 'QCEP') + '</p>')
        parts.append(f'<h3>原图</h3><img class="source" src="{photo(sample["src_path"])}"><div class="grid">')
        model_by_path = {c.get('image_path'):c.get('generation_model','未知') for c in sample['candidates']}
        for index, (entry, m) in enumerate(zip(sample['results'], sample['gates'])):
            path = entry['image_paths']['target']
            badge = ('best ' if index in (sample['best'] or []) else '') + ('best_qualified' if index in (sample['best_qualified'] or []) else '')
            qualification = '合格' if all(m[key]['passed'] for key in 'QCEP') else '不合格'
            badge = qualification + (' · ' + badge if badge else '')
            parts.append(f'<article class="card"><h3>候选 {index} · {esc(Path(path).name)} <span class="tag">{badge}</span></h3><p class="muted">{esc(model_by_path.get(path,"未知模型"))}</p><img loading="lazy" src="{photo(path)}">')
            parts.append('<table><tr><th>维度</th><th>判定</th><th>最低分</th><th>均分</th><th>未达标题数</th></tr>')
            for key in 'QCEP':
                d = m[key]
                parts.append(f'<tr class="{"good" if d["passed"] else "bad"}"><td>{key}</td><td>{"通过" if d["passed"] else "未通过"}</td><td>{number(d["min"])}</td><td>{number(d["mean"])}</td><td>{d["failed"]}/{d["total"]}</td></tr>')
            parts.append('</table><details><summary>逐题分数、扣分理由与观察</summary><table class="atomic"><tr><th>题号 / 分数</th><th>问题、评分理由</th></tr>')
            for answer in entry['results']:
                usage = answer['cep_usage']
                keys = ['Q'] + [k for k,t in [('C','correctness'),('E','edit_visual_quality'),('P','preserve_quality')] if usage[t]]
                failed = [k for k in keys if answer['quality_score'] < limits[k]]
                parts.append(f'<tr class="{"bad" if failed else ""}"><td>#{esc(answer.get("question_index"))}<br><b>{number(answer["quality_score"])}</b><br>{"/".join(keys)}</td><td><b>{esc(answer.get("description",answer.get("question_subject","")))}</b>')
                if failed:
                    parts.append(f'<p>未通过：{" / ".join(failed)}</p>')
                parts.append(f'<p class="reason">{esc(answer.get("reasoning",""))}</p><details><summary>视觉观察</summary>{esc(answer.get("visual_observation",""))}</details></td></tr>')
            parts.append('</table></details></article>')
        parts.append('</div></section>')
    parts.append('''<dialog id="zoom"><img></dialog><script>const z=document.querySelector('#zoom');document.querySelectorAll('img').forEach(i=>i.onclick=()=>{z.querySelector('img').src=i.src;z.showModal()});z.onclick=()=>z.close();</script></html>''')
    return ''.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume', type=Path, help='复用已完成子集的统计日志')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    stats, samples = scan(args.resume)
    stage03_path = OUT / 'stage03_stats.json'
    if stage03_path.exists():
        stats['stage03'] = json.loads(stage03_path.read_text())
    (OUT / 'stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    (OUT / 'samples.json').write_text(json.dumps(samples, ensure_ascii=False, indent=2))
    (OUT / 'report.html').write_text(render(stats, samples))
    print(json.dumps({'report':str(OUT/'report.html'),'samples':len(samples),'total':stats['total']},ensure_ascii=False),flush=True)


if __name__ == '__main__':
    main()
