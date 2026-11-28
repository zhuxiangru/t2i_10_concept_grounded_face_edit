"""Build a standalone report from the saved reviews; no model calls."""
import base64
import html
import json
import mimetypes
from pathlib import Path


HERE = Path(__file__).resolve().parent
INPUT = HERE.parents[1] / "outputs/judge_and_fix_reverse/pico-banana-400k/pico/sft/hc_labeled.jsonl"
UIDS = ["pico_sft_240976_v0", "pico_sft_240078_v0"]


def esc(value):
    return html.escape(str(value), quote=True)


def paragraph(value):
    return f'<p class="text">{esc(value)}</p>'


def items(values):
    return '<ul>' + ''.join(f'<li>{esc(v)}</li>' for v in values) + '</ul>' if values else '<p class="muted">无</p>'


def photo(label, raw_path):
    path = Path(raw_path)
    data = base64.b64encode(path.read_bytes()).decode('ascii')
    mime = mimetypes.guess_type(path.name)[0] or 'image/png'
    return f'<figure><figcaption>{esc(label)}</figcaption><a href="data:{mime};base64,{data}" target="_blank"><img src="data:{mime};base64,{data}" alt="{esc(label)}"></a><details><summary>图片路径</summary><code>{esc(path)}</code></details></figure>'


def review_card(vote):
    verdict = vote['verdict']
    out = [f'<section class="review"><h3>{esc(vote["model"])} <span class="badge {esc(verdict)}">{esc(verdict)}</span></h3>',
           '<h4>失败理由 · fail_reasons</h4>', items(vote.get('fail_reasons', [])),
           '<h4>清单外问题 · other_issues</h4>', items(vote.get('other_issues', [])),
           '<h4>逐项审查理由 · grounding</h4>']
    for entry in vote.get('grounding', []):
        checks = ' · '.join(f'{k}: {entry.get(k)}' for k in ('present', 'grounded', 'workable', 'matches_source'))
        out += [f'<div class="edit"><strong>#{esc(entry["edit_id"])} {esc(entry["edit"])}</strong>',
                f'<p class="checks">{esc(checks)}</p>', paragraph(entry.get('note', '')),
                '<details><summary>展开状态、指令引用和定位证据</summary><dl>']
        for key in ('in_target', 'in_source', 'reverse_clause', 'ends_at', 'looked_for', 'where', 'how_big'):
            out.append(f'<dt>{esc(key)}</dt><dd>{esc(entry.get(key, ""))}</dd>')
        out.append('</dl></details></div>')
    out += ['<details><summary>完整模型输出 JSON</summary><pre>', esc(json.dumps(vote, ensure_ascii=False, indent=2)), '</pre></details></section>']
    return ''.join(out)


def main():
    records = {}
    with INPUT.open() as source:
        for line in source:
            record = json.loads(line)
            if record.get('uid') in UIDS:
                records[record['uid']] = record
    assert set(records) == set(UIDS), 'Missing requested cases'
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>08 Reverse：两条审查分歧案例</title><style>
*{box-sizing:border-box}body{font:16px/1.65 system-ui,sans-serif;background:#f3f5f8;color:#172336;margin:0}main{max-width:1600px;margin:auto;padding:28px}h1{font-size:28px}h2{margin-top:0}h3{font-size:17px}h4{margin:20px 0 6px}a{color:#1c5baf}.case{background:white;border:1px solid #dbe1e8;border-radius:12px;padding:24px;margin:28px 0}.images{display:grid;grid-template-columns:1fr 1fr;gap:18px}figure{margin:0;min-width:0}figcaption{font-weight:700;margin-bottom:8px}img{width:100%;max-height:760px;object-fit:contain;background:#eef1f5}.instructions{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:20px 0}.instruction{padding:18px;background:#f4f7fc;border-radius:8px}.reviews{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:start}.review{padding:16px;border:1px solid #dbe1e8;border-radius:8px;min-width:0}.edit{border-top:1px solid #dbe1e8;padding:14px 0}.badge{font-size:13px;padding:3px 9px;border-radius:20px}.pass{background:#e0f3e7;color:#17613b}.fail{background:#ffe3e0;color:#a12f26}.muted,.checks{color:#5b687a;font-size:13px}.text{white-space:pre-wrap;margin:8px 0}li{margin:8px 0}ul{padding-left:22px}summary{cursor:pointer;color:#1c5baf}details{margin:12px 0}dt{font-weight:700;margin-top:10px}dd{margin:4px 0;white-space:pre-wrap}pre,code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}nav{display:flex;gap:20px;flex-wrap:wrap}@media(max-width:1000px){.reviews{grid-template-columns:1fr}}@media(max-width:650px){.images,.instructions{grid-template-columns:1fr}main{padding:12px}.case{padding:14px}}
</style><main><h1>08 Reverse：两条审查分歧案例</h1>
<p>反向任务是 <strong>tgt → src</strong>。左图为反向编辑输入，右图为期望结果。以下为已保存的第 0 轮审查原文，未重新调用模型；英文理由保持原样。</p>
<p>两条案例均由 Qwen 和 MiniMax 判 pass、GPT 判 fail，最终多数票 pass，因此 fix_attempts = 0。逐项字段 true/false 为各模型原始判断。</p><nav>''']
    parts += [f'<a href="#{uid}">{uid}</a>' for uid in UIDS]
    parts.append('</nav>')
    for uid in UIDS:
        info = records[uid]['reverse_info']
        summary = info['summary']
        judge = info['judge_info']
        history = judge.get('review_history', [])
        votes = history[0]['model_votes'] if history else judge['model_votes']
        reverse = history[0]['instruction'] if history else summary['instruction']
        parts += [f'<article class="case" id="{uid}"><h2>{uid}</h2>',
                  f'<p>最终结果：<span class="badge {esc(summary["reverse_verdict"])}">{esc(summary["reverse_verdict"])}</span> · fix_attempts = {esc(summary["fix_attempts"])} · 展示第 0 轮生成初稿及审查</p>',
                  '<div class="images">', photo('tgt · 反向输入（IMAGE 1）', info['tgt_path']), photo('src · 期望结果（IMAGE 2）', info['src_path']), '</div>',
                  '<div class="instructions"><section class="instruction"><h3>正向指令 · src → tgt</h3>', paragraph(info['forward_instruction']),
                  '</section><section class="instruction"><h3>生成的逆向指令 · tgt → src</h3>', paragraph(reverse), '</section></div>',
                  '<details><summary>生成阶段的编辑清单 restored_state</summary><pre>', esc(json.dumps(info['generate_info']['restored_state'], ensure_ascii=False, indent=2)), '</pre></details>',
                  '<div class="reviews">']
        parts.extend(review_card(v) for v in votes)
        parts.append('</div></article>')
    parts += [f'<p class="muted">数据来源：{esc(INPUT)}</p></main></html>']
    output = HERE / 'index.html'
    output.write_text(''.join(parts), encoding='utf-8')
    print(output)


if __name__ == '__main__':
    main()
