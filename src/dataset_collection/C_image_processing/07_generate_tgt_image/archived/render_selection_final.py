#!/usr/bin/env python3
import json,html,base64
from pathlib import Path
from collections import Counter,defaultdict
from PIL import Image,ImageOps,ImageDraw
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/manual/failure_review_Q5_C6_E6_P6'

def aggregate(rows):
 c=Counter()
 for r in rows:
  if r['error']:continue
  c['evaluated']+=1;c['qualified']+=r['qualified'];c['unqualified']+=not r['qualified']
  if not r['qualified']:
   for d in r['fail']:c['fail_'+d]+=1
   c['gap_'+str(r['gap'])]+=1
 return dict(c)

def main():
 allrows={};stage_rows={};formal={}
 for ds in ['pico-banana-400k','imgedit','omniedit_original']:
  state=json.loads((OUT/(ds+'.state.json')).read_text());assert state['done']
  for l in (OUT/(ds+'.jsonl')).open():
   r=json.loads(l);key=(ds,r['stage'],r['uid']);stage_rows[key]=r
   if not r['shard']:formal[key]=r
 # Count a UID as qualified if any normal 03/04 evaluation has best_qualified.
 grouped=defaultdict(list)
 for (ds,stage,uid),row in stage_rows.items():
  if not row['error']:grouped[(ds,uid)].append(row)
 for key,rows in grouped.items():
  latest=max(rows,key=lambda r:r['stage'])
  combined=dict(latest,qualified=any(r['qualified'] for r in rows))
  allrows[key]=combined
 summary={'thresholds':{'Q':5,'C':6,'E':6,'P':6},'deduplicated':aggregate(allrows.values()),'datasets':{},'stages':{},'formal_stages':{}}
 failed=[r for r in allrows.values() if not r['qualified']]
 fail_counts={k:sum(k in r['fail'] for r in failed) for k in ['C','E','P','Q']}
 summary['unqualified_diagnostics']={'fail_dimensions':fail_counts,'within_one_point':sum(r['gap']<=1.0000001 for r in failed)}
 for ds in ['pico-banana-400k','imgedit','omniedit_original']:
  summary['datasets'][ds]=aggregate(r for (d,u),r in allrows.items() if d==ds)
  for st in ['03','04']:
   summary['stages'][st+'/'+ds]=aggregate(r for (d,s,u),r in stage_rows.items() if d==ds and s==st)
   summary['formal_stages'][st+'/'+ds]=aggregate(r for (d,s,u),r in formal.items() if d==ds and s==st)
 (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
 chosen=[]
 for ds in ['pico-banana-400k','imgedit','omniedit_original']:
  pool=json.loads((OUT/(ds+'.samples.json')).read_text())
  def b(s):return next(c for c in s['candidates'] if c['index']==s['best'][0])
  # Show two distinct failure patterns, preferring 04 (multiple attempts) and near-threshold examples.
  pool.sort(key=lambda s:(s['stage']!='04',b(s)['gap']>1,len(b(s)['fail']),s['uid']))
  used=set()
  for s in pool:
   pattern=tuple(b(s)['fail'])
   if pattern in used:continue
   if not all(c['path'] and Path(c['path']).exists() for c in s['candidates']):continue
   chosen.append(s);used.add(pattern)
   if len(used)==2:break
 (OUT/'samples.json').write_text(json.dumps(chosen,ensure_ascii=False,indent=2)+'\n')
 esc=lambda x:html.escape(str(x))
 parts=['<!doctype html><meta charset="utf-8"><title>未达标候选复核</title><style>body{font:16px sans-serif;max-width:1500px;margin:auto;padding:24px;background:#f6f7f9}section,article{background:white;padding:20px;margin:20px 0;border-radius:10px}img{max-width:100%}table{border-collapse:collapse;width:100%}td,th{border:1px solid #bbb;padding:7px;text-align:left}.bad{color:#ba2020}summary{cursor:pointer}</style><h1>统一阈值下的未达标候选</h1><p>只分析正常完成评分的记录，排除请求错误。Q≥5、C≥6、E≥6、P≥6均逐题检查；E/P均分仅参与候选排序，均分达标不代表每题达标。P 即此前提及的保持质量维度。</p>']
 parts+=['<pre>'+esc(json.dumps(summary,ensure_ascii=False,indent=2))+'</pre>']
 md=['# 未达标候选复核','','统计排除请求错误；03（含未合并分片）与04按 UID 去重，任一阶段有合格图即计为合格。未达标维度按最新的正常评估结果计算，可多维同时失败。','','## 按数据集去重','','| 数据集 | 正常评分记录 | 有 best_qualified | 无 best_qualified |','|---|---:|---:|---:|']
 for ds,c in summary['datasets'].items():md.append(f"| {ds} | {c.get('evaluated',0)} | {c.get('qualified',0)} | {c.get('unqualified',0)} |")
 md += ['', '## 分阶段统计（03 含未合并分片，阶段间有重复 UID，不可直接相加）', '', '| 阶段/数据集 | 正常评分记录 | 有 best_qualified | 无 best_qualified |', '|---|---:|---:|---:|']
 for name,c in summary['stages'].items():md.append(f"| {name} | {c.get('evaluated',0)} | {c.get('qualified',0)} | {c.get('unqualified',0)} |")
 f=summary['unqualified_diagnostics']['fail_dimensions']; n=summary['deduplicated']['unqualified']; near=summary['unqualified_diagnostics']['within_one_point']
 md += ['', '## 未达标原因（同一候选可有多个短板）', '', f'未达标 UID 中，C 至少一题低于 6：{f["C"]}（{f["C"]/n:.1%}）；E 至少一题低于 6：{f["E"]}（{f["E"]/n:.1%}）；P 至少一题低于 6：{f["P"]}（{f["P"]/n:.1%}）；Q 至少一题低于 5：{f["Q"]}（{f["Q"]/n:.1%}）。最大缺口不超过 1 分的记录：{near}（{near/n:.1%}）。这些比例可重叠。']
 for no,s in enumerate(chosen,1):
  parts.append(f'<section><h2>例 {no} · {esc(s["dataset"])} / {s["stage"]}</h2><p>{esc(s["uid"])}</p><p>{esc(s["instruction"])}</p>')
  imgs=[]
  for label,path in [('SOURCE',s['src_path'])]+[(f'CANDIDATE {c["index"]}'+(' BEST' if c['index'] in s['best'] else ''),c['path']) for c in s['candidates']]:
   tile=Image.new('RGB',(360,390),'white');draw=ImageDraw.Draw(tile);draw.text((10,7),label,fill='black')
   try:
    with Image.open(path) as im:im=ImageOps.contain(ImageOps.exif_transpose(im).convert('RGB'),(350,350));tile.paste(im,((360-im.width)//2,32+(350-im.height)//2))
   except Exception:draw.text((10,70),'Image unavailable',fill='red')
   imgs.append(tile)
  cols=min(4,len(imgs));sheet=Image.new('RGB',(360*cols,390*((len(imgs)+cols-1)//cols)),'#ddd')
  for i,t in enumerate(imgs):sheet.paste(t,((i%cols)*360,(i//cols)*390))
  filename=f'example_{no}.jpg';sheet.save(OUT/filename,quality=88)
  image_data=base64.b64encode((OUT/filename).read_bytes()).decode('ascii')
  parts.append(f'<img src="data:image/jpeg;base64,{image_data}"><table><tr><th>候选</th><th>Q最小</th><th>C最小</th><th>E最小 / 均分</th><th>P最小 / 均分</th><th>最大缺口</th><th>未过维度</th></tr>')
  best=next(c for c in s['candidates'] if c['index']==s['best'][0])
  md += ['',f'## 例 {no}: {s["dataset"]} / {s["stage"]}', '',s['uid'],'',str(s['instruction']),'',f'best={s["best"]}；最小分={best["min"]}；均分={best["mean"]}；缺口={best["gap"]}；未过={best["fail"]}', '',f'![所有候选及原图]({filename})']
  for c in s['candidates']:
   mn=c['min'];av=c['mean'];fmt=lambda v:'—' if v is None else f'{v:.2f}'
   parts.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [str(c['index'])+(' best' if c['index'] in s['best'] else ''),mn['Q'],mn['C'],fmt(mn['E'])+' / '+fmt(av['E']),fmt(mn['P'])+' / '+fmt(av['P']),c['gap'],','.join(c['fail'])])+'</tr>')
  parts.append('</table>')
  for c in s['candidates']:
   parts.append(f'<details><summary>候选 {c["index"]}：所有逐题分数、观察与理由</summary><table><tr><th>题号</th><th>维度</th><th>分数</th><th>问题</th><th>观察</th><th>理由</th></tr>')
   for r in c['answers']:
    dims=[k for k,u in {'C':'correctness','E':'edit_visual_quality','P':'preserve_quality'}.items() if r['cep_usage'][u]]
    failed=r['quality_score']<max([5]+[{'C':6,'E':6,'P':6}[k] for k in dims])
    parts.append('<tr'+(' class="bad"' if failed else '')+'>'+''.join('<td>'+esc(v)+'</td>' for v in [r.get('question_index'),','.join(dims),r['quality_score'],r.get('description'),r.get('visual_observation'),r.get('reasoning')])+'</tr>')
   parts.append('</table></details>')
  parts.append('</section>')
 (OUT/'report.html').write_text('\n'.join(parts));(OUT/'summary.md').write_text('\n'.join(md)+'\n');print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
