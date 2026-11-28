"""Additional swap review, with manual-rule background candidates clearly separated."""
import json,re,html,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import requests
from PIL import Image,ImageOps,ImageDraw
BASE=Path(__file__).resolve().parents[2]/'outputs/review/omniedit_original';OUT=BASE/'swap_review_more';OUT.mkdir(exist_ok=True)
DATASET='TIGER-Lab/OmniEdit-Filtered-1.2M'
def get(url,params=None):
 for attempt in range(3):
  try:r=requests.get(url,params=params,timeout=60)
  except requests.RequestException:
   if attempt==2:raise
   time.sleep(3);continue
  if r.status_code==429:raise RuntimeError('429 rate limited; retry later')
  if r.status_code>=500 and attempt<2:time.sleep(3);continue
  r.raise_for_status();return r
excluded=set()
for d in ['sample_review','expanded_review','background_review']:
 p=BASE/d/'manifest.jsonl'
 if p.exists():excluded.update(json.loads(l)['omni_edit_id'] for l in p.read_text().splitlines())
selected={'background_candidates':{},'replacement':{}}
for offset in [460000,550000,650000,680000,570000,620000]:
 p=OUT/f'rows_{offset}.json'
 if p.exists():data=json.loads(p.read_text())
 else:
  r=get('https://datasets-server.huggingface.co/rows',{'dataset':DATASET,'config':'default','split':'train','offset':offset,'length':100});p.write_text(r.text);data=r.json()
 for item in data['rows']:
  row=item['row'];oid=row['omni_edit_id']
  if oid in excluded or row['task']!='swap':continue
  prompt=row['edited_prompt_list'][0].lower()
  bg=bool(re.search(r'\b(sky|clouds?|forest|landscape|background|horizon|sunset|sand|snow|galaxy|floor|terrain|mountains?|sea|ocean|field|grass|waterfall|rock formation|beach|desert|cityscape|scenery)\b',prompt))
  group='background_candidates' if bg else 'replacement'
  target=30 if bg else 50
  if len(selected[group])<target:selected[group][oid]=dict(row,row_idx=item['row_idx'],review_group=group,group_basis='instruction-keyword convenience selection; official task remains swap',dataset=DATASET,split='train')
 print('selected',offset,{g:len(v) for g,v in selected.items()},flush=True)
 if len(selected['background_candidates'])>=30 and len(selected['replacement'])>=50:break
records=[r for group in selected.values() for r in group.values()]
def download(r):
 folder=OUT/r['review_group'];folder.mkdir(exist_ok=True)
 for side,field in [('src','src_img'),('tgt','edited_img')]:
  p=folder/(r['omni_edit_id']+'_'+side+'.jpg')
  if not p.exists():
   tmp=p.with_suffix('.tmp');tmp.write_bytes(get(r[field]['src']).content)
   with Image.open(tmp) as im:im.verify()
   tmp.replace(p)
  with Image.open(p) as im:im.verify()
  r[side+'_local']=str(p.relative_to(OUT))
 return r
ok=[];errors=[]
with ThreadPoolExecutor(max_workers=4) as pool:
 fs={pool.submit(download,r):r for r in records}
 for f in as_completed(fs):
  try:
   ok.append(f.result())
   if len(ok)%10==0:print('downloaded',len(ok),'/',len(records),flush=True)
  except Exception as e:errors.append({'id':fs[f]['omni_edit_id'],'error':str(e)});print('ERROR',errors[-1],flush=True)
ok.sort(key=lambda r:(r['review_group'],r['row_idx']))
(OUT/'manifest.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in ok));(OUT/'errors.json').write_text(json.dumps(errors,indent=2))
head='<!doctype html><meta charset="utf-8"><style>body{font-family:sans-serif;margin:24px}.pair{display:flex;gap:12px}.pair a{width:49%}img{width:100%;height:430px;object-fit:contain;background:#eee}article{border-top:1px solid #aaa;padding:16px}</style>'
index=[head,'<h1>更多 Swap 审核样本</h1><p>左 SRC，右 TGT。所有样本与前几轮不同。官方 task 均为 swap；背景候选按指令关键词归组，未确认属于论文 Background Swap 专家流程。便利抽样不能估计来源比例。</p>']
for group in selected:
 subset=[r for r in ok if r['review_group']==group]
 page=[head,f'<h1>{group}: {len(subset)} 对</h1><p>左 SRC，右 TGT；官方 task=swap。背景候选不是已确认的论文 Background Swap 类。</p>']
 for r in subset:
  page.append('<article><b>'+html.escape(r['omni_edit_id'])+'</b><p>指令：'+html.escape(' | '.join(r['edited_prompt_list']))+'</p><p>评分说明：'+html.escape(r['sc_reasoning'])+'</p><div class="pair">')
  for side in ['src','tgt']:
   rel=r[side+'_local'];page.append(f'<a href="{rel}">{side.upper()}<img loading="lazy" src="{rel}"></a>')
  page.append('</div></article>')
 (OUT/f'{group}.html').write_text('\n'.join(page));index.append(f'<h2><a href="{group}.html">{group}: {len(subset)} 对</a></h2>')
 for start in range(0,len(subset),5):
  batch=subset[start:start+5];sheet=Image.new('RGB',(1100,340*len(batch)),'white');draw=ImageDraw.Draw(sheet)
  for i,r in enumerate(batch):
   draw.text((8,i*340+5),r['omni_edit_id']+' | SRC left / TGT right',fill='black')
   for j,s in enumerate(['src','tgt']):
    with Image.open(OUT/r[s+'_local']) as im:
     thumb=ImageOps.contain(im.convert('RGB'),(540,300));sheet.paste(thumb,(j*550+(550-thumb.width)//2,i*340+30))
  name=f'{group}_{start//5+1:02}.jpg';sheet.save(OUT/name,quality=90);index.append(f'<a href="{name}">第 {start//5+1} 页缩略图</a> ')
(OUT/'index.html').write_text('\n'.join(index));summary={'counts':{g:sum(r['review_group']==g for r in ok) for g in selected},'unique_ids':len({r['omni_edit_id'] for r in ok}),'errors':len(errors),'previous_overlap':len({r['omni_edit_id'] for r in ok}&excluded)};(OUT/'summary.json').write_text(json.dumps(summary,indent=2));print(summary,flush=True)
if errors:raise SystemExit(1)
