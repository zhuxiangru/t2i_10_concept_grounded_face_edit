"""Additional convenience samples; preserve official task and expose direction evidence."""
import json,html,re,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from PIL import Image
from sample_omniedit_review import get,DATASET
BASE=Path(__file__).resolve().parents[2]/'outputs/review/omniedit_original'
OLD=BASE/'sample_review'; OUT=BASE/'expanded_review';OUT.mkdir(exist_ok=True)
old={json.loads(l)['omni_edit_id'] for l in (OLD/'manifest.jsonl').read_text().splitlines()}
rows={}
for p in sorted(OLD.glob('rows_*.json')):
 for x in json.loads(p.read_text())['rows']:rows[x['row']['omni_edit_id']]=x
available=[x for x in sorted(rows.values(),key=lambda x:x['row_idx']) if x['row']['omni_edit_id'] not in old]
groups={'style':[], 'replacement':[], 'background_candidates':[]}
for x in available:
 r=x['row'];prompt=r['edited_prompt_list'][0].lower()
 if r['task']=='style' and len(groups['style'])<30:groups['style'].append(x)
 if r['task']=='swap':
  bg=bool(re.search(r'\b(sky|clouds?|forest|landscape|background|horizon|sunset|sand|snow|galaxy|floor|terrain|mountain|sea|ocean|field|grass|waterfall|rock formation)\b',prompt))
  if bg:groups['background_candidates'].append(x)
  elif len(groups['replacement'])<30:groups['replacement'].append(x)
records=[]
for group,items in groups.items():
 for x in items:
  r=dict(x['row'],row_idx=x['row_idx'],review_group=group,split='train',dataset=DATASET)
  r['group_basis']='instruction keyword candidate; not verified paper Background Swap pipeline' if group=='background_candidates' else 'official style task' if group=='style' else 'official swap task, excluding background keywords'
  records.append(r)
def fetch(r):
 folder=OUT/r['review_group'];folder.mkdir(exist_ok=True)
 paths={side:folder/(r['omni_edit_id']+'_'+side+'.jpg') for side in ['src','tgt']}
 if any(not p.exists() for p in paths.values()):
  fresh=r
  assert fresh['omni_edit_id']==r['omni_edit_id']
  for side,field in [('src','src_img'),('tgt','edited_img')]:
   r[field]=fresh[field]
   if not paths[side].exists():
    tmp=paths[side].with_suffix('.tmp')
    try:data=get(fresh[field]['src']).content
    except Exception:
     fresh=get('https://datasets-server.huggingface.co/rows',{'dataset':DATASET,'config':'default','split':'train','offset':r['row_idx'],'length':1}).json()['rows'][0]['row']
     data=get(fresh[field]['src']).content
    tmp.write_bytes(data)
    with Image.open(tmp) as im:im.verify()
    tmp.replace(paths[side])
 for side,p in paths.items():
  with Image.open(p) as im:im.verify()
  r[side+'_local']=str(p.relative_to(OUT))
 return r
ok=[];errors=[]
with ThreadPoolExecutor(max_workers=3) as pool:
 fs={pool.submit(fetch,r):r for r in records}
 for f in as_completed(fs):
  try:ok.append(f.result());print('ok',len(ok),'/',len(records),flush=True)
  except Exception as e:errors.append({'id':fs[f]['omni_edit_id'],'error':str(e)});print('error',errors[-1],flush=True)
ok.sort(key=lambda r:(r['review_group'],r['row_idx']))
(OUT/'manifest.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in ok))
(OUT/'errors.json').write_text(json.dumps(errors,indent=2))
page=['<!doctype html><meta charset="utf-8"><title>更多 OmniEdit 对照样本</title><style>body{font-family:sans-serif;margin:24px}.pair{display:flex;gap:12px}.pair a{width:49%}img{width:100%;height:440px;object-fit:contain;background:#eee}article{padding:15px;border-top:1px solid #aaa}</style><h1>更多原版 OmniEdit 样本：左 SRC / 右 TGT</h1><p>全部 ID 与首轮审核不同。便利抽样，不代表总体；background_candidates 是按指令关键词选出的 swap 候选，不是已确认的官方 Background Swap 子类。评分文字可能有误，不能单独证明来源。</p>']
for group in groups:
 subset=[r for r in ok if r['review_group']==group];page.append(f'<h2 id="{group}">{group} ({len(subset)} pairs)</h2>')
 for r in subset:
  page.append('<article><b>'+html.escape(r['omni_edit_id'])+'</b> | official task: '+html.escape(r['task'])+'<p>指令：'+html.escape(' | '.join(r['edited_prompt_list']))+'</p><p>原始评分说明：'+html.escape(r['sc_reasoning'])+'</p><div class="pair">')
  for side in ['src','tgt']:
   p=r[side+'_local'];page.append(f'<a href="{p}">{side.upper()}<img loading="lazy" src="{p}"></a>')
  page.append('</div></article>')
(OUT/'index.html').write_text('\n'.join(page))
summary={'counts':{g:sum(r['review_group']==g for r in ok) for g in groups},'new_unique_ids':len({r['omni_edit_id'] for r in ok}),'errors':len(errors)}
(OUT/'summary.json').write_text(json.dumps(summary,indent=2));print(summary)
if errors:raise SystemExit(1)
