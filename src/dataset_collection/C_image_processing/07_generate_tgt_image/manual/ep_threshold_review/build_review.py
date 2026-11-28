"""Build a self-contained Pico E/P review gallery from existing selected scores."""
import html
import base64
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageOps

MODULE = Path(__file__).resolve().parents[2]
PROJECT = MODULE.parents[3]
OUT = Path(__file__).resolve().parent
SOURCE_IMAGES = PROJECT / 'data/source_image_download/pico_download/outputs/source_images'
LABELS = {'pass': 'E/P 都达标', 'e': '仅 E 不达标', 'p': '仅 P 不达标', 'both': 'E/P 都不达标'}

def esc(value):
    return html.escape(str(value or ''))

def image_asset(source, name):
    source = Path(source)
    target = OUT / 'assets' / (name + '.jpg')
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img).convert('RGB')
        img.thumbnail((1100, 1100))
        img.save(target, quality=90)
    return 'data:image/jpeg;base64,' + base64.b64encode(target.read_bytes()).decode('ascii')

def main():
    (OUT / 'assets').mkdir(exist_ok=True)
    latest = {}
    files = []
    for stage in ('03_judge_and_select_best', '04_loop_generate_until_pass'):
        for subset in ('sft', 'preference', 'multi-turn'):
            folder = MODULE / 'outputs' / stage / 'pico-banana-400k/pico' / subset
            for name in ('hc_labeled.jsonl.resume.jsonl', 'hc_labeled.jsonl'):
                path = folder / name
                if not path.exists():
                    continue
                files.append(str(path))
                for line in path.open():
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    selection = record.get('select_edited_image_info') or {}
                    if not selection:
                        continue
                    selected = selection.get('selected') or {}
                    results = selection.get('results') or []
                    index = selected.get('candidate_index', selection.get('best_tgt_index'))
                    pair = results[index] if isinstance(index, int) and 0 <= index < len(results) else {}
                    # Merge by UID across subsets, as pipeline resume backups include other subsets.
                    latest[record['uid']] = {
                        'uid': record['uid'], 'subset': record.get('source_subset', subset),
                        'status': selection.get('status'), 'selected': selected, 'pair': pair,
                        'instruction': selection.get('instruction') or record.get('generation_prompt'),
                        'source': selection.get('src_path') or str(SOURCE_IMAGES / record['real_image_ref']),
                        'record_file': str(path.relative_to(MODULE)),
                    }
    cases = []
    missing = []
    for row in latest.values():
        if row['status'] != 'accepted' or not row['selected']:
            continue
        pair = row['pair']
        answers = pair.get('results') or []
        e = [a['quality_score'] for a in answers if a.get('cep_usage', {}).get('edit_visual_quality')]
        p = [a['quality_score'] for a in answers if a.get('cep_usage', {}).get('preserve_quality')]
        row['E_mean'] = sum(e) / len(e) if e else None
        row['E'] = min(e) if e else None
        row['E_failed_items'] = sum(x <= 8 for x in e)
        row['E_items'] = len(e)
        row['P_mean'] = sum(p) / len(p) if p else None
        row['P'] = min(p) if p else None
        row['P_failed_items'] = sum(x <= 8 for x in p)
        row['P_items'] = len(p)
        ef = row['E'] is None or row['E'] <= 8
        pf = row['P'] is None or row['P'] <= 8
        row['category'] = 'both' if ef and pf else 'e' if ef else 'p' if pf else 'pass'
        target = row['selected'].get('image_path') or pair.get('image_paths', {}).get('target')
        try:
            row['source_asset'] = image_asset(row['source'], row['uid'] + '-src')
            row['target_asset'] = image_asset(target, row['uid'] + '-tgt')
        except (OSError, TypeError) as error:
            missing.append({'uid': row['uid'], 'error': str(error)})
            row['source_asset'] = row['target_asset'] = ''
        row['target'] = target
        cases.append(row)
    order = {'p': 0, 'both': 1, 'e': 2, 'pass': 3}
    cases.sort(key=lambda r: (order[r['category']], min(r['E'] or 0, r['P'] or 0), r['uid']))
    counts = Counter(r['category'] for r in cases)
    generated = datetime.now(timezone.utc).isoformat(timespec='seconds')
    cards = []
    for row in cases:
        answer_rows = []
        failed_items = []
        for a in row['pair'].get('results') or []:
            usage = a.get('cep_usage', {})
            tags = '/'.join(k for k, v in [('C', usage.get('correctness')), ('E', usage.get('edit_visual_quality')), ('P', usage.get('preserve_quality'))] if v)
            score = a['quality_score']
            if score <= 8 and (usage.get('edit_visual_quality') or usage.get('preserve_quality')):
                failed_items.append(f'<li><b>{esc(tags)} · {score:g} 分</b>：{esc(a.get("description"))}</li>')
            answer_rows.append(f'<tr><td>{esc(tags)}</td><td class="{"low" if score <= 8 else ""}">{score:g}</td><td>{esc(a.get("description"))}<details><summary>观察与评分理由</summary><p>{esc(a.get("visual_observation"))}</p><p>{esc(a.get("reasoning"))}</p></details></td></tr>')
        fmt = lambda x: '缺失' if x is None else f'{x:.3f}'
        uid = esc(row['uid'])
        cards.append(f'''<article data-category="{row['category']}" data-uid="{uid}" data-subset="{esc(row['subset'])}">
<div class="cardhead"><b>{uid}</b><span>{esc(row['subset'])} · {LABELS[row['category']]}</span><strong>最低子项：E {fmt(row['E'])} / P {fmt(row['P'])}</strong></div>
<p>E 未过线子项：{row['E_failed_items']}/{row['E_items']} · P 未过线子项：{row['P_failed_items']}/{row['P_items']}</p>
<p class="instruction">{esc(row['instruction'])}</p>
<div class="failed-items"><b>未过线的 E/P 子项</b><ul>{''.join(failed_items) or '<li>全部 E/P 子项均严格大于 8</li>'}</ul></div>
<div class="images"><figure><figcaption>原图</figcaption><a href="#" class="zoom"><img loading="lazy" src="{row['source_asset']}" alt="原图 {uid}"></a></figure><figure><figcaption>当前选中图 · {esc(row['selected'].get('image_id'))}</figcaption><a href="#" class="zoom"><img loading="lazy" src="{row['target_asset']}" alt="选中图 {uid}"></a></figure></div>
<div class="review"><label>人工意见 <select class="verdict"><option value="">未审查</option><option>可保留</option><option>应淘汰</option><option>评分值得复查</option></select></label><input class="note" placeholder="备注：伪影、身份变化、保留不佳、阈值过严等"></div>
<details><summary>子项评分与理由（{len(answer_rows)} 项）</summary><table><thead><tr><th>用途</th><th>分数</th><th>检查项</th></tr></thead><tbody>{''.join(answer_rows)}</tbody></table></details>
<details><summary>来源与图片路径</summary><p>{esc(row['record_file'])}</p><p>{esc(row['source'])}</p><p>{esc(row['target'])}</p></details></article>''')
    buttons = ''.join(f'<button data-cat="{k}">{LABELS[k]} ({counts[k]})</button>' for k in ('e', 'p', 'both', 'pass'))
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Pico E/P 阈值人工审查</title>
<style>
body{margin:0;background:#f1f4f8;color:#202c3c;font:15px/1.6 system-ui,sans-serif}header,main{max-width:1450px;margin:auto;padding:20px}h1{margin:0;font-size:26px}.toolbar{position:sticky;top:0;z-index:2;background:#fff;padding:12px;box-shadow:0 2px 8px #0002;display:flex;gap:8px;flex-wrap:wrap;align-items:center}button,select,input{font:inherit;padding:6px 10px;border:1px solid #bbc7d7;border-radius:6px}button{cursor:pointer;background:white}button.active{background:#203f7d;color:white}article{background:white;margin:20px 0;padding:20px;border-radius:10px;border-left:5px solid #cf8245}article[data-category=pass]{border-left-color:#348c65}.cardhead{display:flex;gap:20px;flex-wrap:wrap;align-items:center}.cardhead strong{margin-left:auto}.instruction{white-space:pre-wrap;background:#f4f6fa;padding:12px}.images{display:grid;grid-template-columns:1fr 1fr;gap:16px}figure{margin:0;min-width:0}figcaption{font-weight:600;margin-bottom:8px}img{width:100%;height:560px;object-fit:contain;background:#e9edf3}.review{display:flex;gap:12px;margin:16px 0;flex-wrap:wrap}.note{flex:1;min-width:200px}details{margin:10px 0}summary{cursor:pointer;color:#345381}table{width:100%;border-collapse:collapse}td,th{padding:10px;text-align:left;border-bottom:1px solid #ddd;vertical-align:top}.low{color:#b34825;font-weight:bold}[hidden]{display:none!important}#count{margin-left:auto}@media(max-width:700px){.images{grid-template-columns:1fr}img{height:420px}.cardhead strong{margin-left:0}}
</style><header><h1>Pico E/P 阈值人工审查</h1>''' + f'''<p>生成时间：{generated} · 按 UID 去重，共 {len(cases)} 条已 accepted 的选中图。每个 E 子项、每个 P 子项都必须严格大于 8；任意相关子项 ≤8，即对应维度不达标。均分不用于门槛判断。E 为编辑视觉质量，P 为保持质量，均按 10 分制显示。没有对应子项时单独视为缺失、不通过。</p><p>默认展示未过线样本，点击“E/P 都达标”可查看对照样本。页面只展示子项分数及最低子项分数，不展示均分。点击图片可放大，展开查看子项及评分理由。原图与目标图为最大边 1100 像素的审查副本。人工意见自动保存在当前浏览器，可导出 JSON；此页面不修改流水线结果。</p></header><div class="toolbar"><button data-cat="fail" class="active">未过线 ({len(cases)-counts['pass']})</button><button data-cat="all">全部 ({len(cases)})</button>{buttons}<input id="search" placeholder="搜索 UID 或子集"><button id="export">导出人工审查结果</button><span id="count"></span></div><main>{''.join(cards)}</main>''' + '''
<script>
document.querySelectorAll('.zoom').forEach(a=>a.onclick=e=>{e.preventDefault();const d=document.createElement('dialog');d.style.cssText='max-width:95vw;max-height:95vh;padding:8px;border:0';const img=document.createElement('img');img.src=a.querySelector('img').src;img.style.cssText='max-width:90vw;max-height:90vh;width:auto;height:auto';d.append(img);d.onclick=()=>{d.close();d.remove()};document.body.append(d);d.showModal()});
const cards=[...document.querySelectorAll('article')],key='pico-ep-review-per-item-v2';let saved={};try{saved=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}let category='fail';const search=document.querySelector('#search');
function filter(){let n=0;cards.forEach(c=>{c.hidden=!((category==='all'||(category==='fail'&&c.dataset.category!=='pass')||c.dataset.category===category)&&(c.dataset.uid+' '+c.dataset.subset).toLowerCase().includes(search.value.toLowerCase()));if(!c.hidden)n++});document.querySelector('#count').textContent=`显示 ${n} / ${cards.length}`}
document.querySelectorAll('[data-cat]').forEach(b=>b.onclick=()=>{category=b.dataset.cat;document.querySelectorAll('[data-cat]').forEach(x=>x.classList.toggle('active',x===b));filter()});search.oninput=filter;
cards.forEach(c=>{const v=c.querySelector('.verdict'),n=c.querySelector('.note'),s=saved[c.dataset.uid]||{};v.value=s.verdict||'';n.value=s.note||'';function save(){saved[c.dataset.uid]={verdict:v.value,note:n.value,category:c.dataset.category,updated_at:new Date().toISOString()};try{localStorage.setItem(key,JSON.stringify(saved))}catch(e){document.querySelector('#count').textContent='浏览器无法保存，请及时导出'}}v.onchange=save;n.oninput=save});
document.querySelector('#export').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(saved,null,2)],{type:'application/json'}));a.download='pico_ep_manual_reviews.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};filter();
</script></html>'''
    (OUT / 'index.html').write_text(page)
    metadata = {'threshold_rule': 'every E item > 8 and every P item > 8; missing dimension fails', 'generated_at': generated, 'unique_accepted': len(cases), 'counts': {LABELS[k]: counts[k] for k in LABELS}, 'missing_images': missing, 'source_files': files, 'cases': [{k: v for k, v in r.items() if k != 'pair'} for r in cases]}
    (OUT / 'manifest.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    print(json.dumps({k: metadata[k] for k in ('unique_accepted', 'counts', 'missing_images')}, ensure_ascii=False, indent=2), flush=True)
    print(OUT / 'index.html', flush=True)

if __name__ == '__main__':
    main()
