"""Refresh four cached row batches and download seven new background candidates."""
import json,html,time
from pathlib import Path
import requests
from PIL import Image,ImageOps,ImageDraw
from sample_omniedit_review import DATASET
BASE=Path(__file__).resolve().parents[2]/'outputs/review/omniedit_original';OLD=BASE/'sample_review';OUT=BASE/'background_review';OUT.mkdir(exist_ok=True)
INDICES=[440000,440006,440008,700005,725001,725009,730000]
def get(url,params=None):
 for i in range(3):
  r=requests.get(url,params=params,timeout=45)
  if r.status_code==429:
   raise RuntimeError('HF rate limit (429); stop and retry later')
  if r.status_code>=500 and i<2:time.sleep(3);continue
  r.raise_for_status();return r
records=[];errors=[]
for start in sorted({i//10*10 for i in INDICES}):
 try:
  cache=OUT/f'rows_{start}.json'
  if cache.exists():batch=json.loads(cache.read_text())
  else:
   res=get('https://datasets-server.huggingface.co/rows',{'dataset':DATASET,'config':'default','split':'train','offset':start,'length':10});cache.write_text(res.text);batch=res.json()
  for item in batch['rows']:
   if item['row_idx'] not in INDICES:continue
   r=dict(item['row'],row_idx=item['row_idx'],review_group='background_candidates',dataset=DATASET,split='train')
   for side,field in [('src','src_img'),('tgt','edited_img')]:
    p=OUT/(r['omni_edit_id']+'_'+side+'.jpg')
    if not p.exists():
     tmp=p.with_suffix('.tmp');tmp.write_bytes(get(r[field]['src']).content)
     with Image.open(tmp) as im:im.verify()
     tmp.replace(p)
    with Image.open(p) as im:im.verify()
    r[side+'_local']=p.name
   records.append(r);print('saved',r['omni_edit_id'],flush=True)
 except Exception as e:
  errors.append({'offset':start,'error':str(e)});print(errors[-1],flush=True)
  if '429' in str(e):break
page=['<!doctype html><meta charset="utf-8"><title>新增背景替换候选</title><style>body{font-family:sans-serif;margin:24px}.pair{display:flex;gap:12px}.pair a{width:49%}img{width:100%;height:450px;object-fit:contain}</style><h1>新增背景/场景替换候选：左 SRC / 右 TGT</h1><p>官方 task 均为 swap。它们是场景/背景内容变化候选，未确认属于论文 Background Swap 流程。全部与首轮图片不同。</p>']
for r in records:
 page.append('<hr><b>'+html.escape(r['omni_edit_id'])+'</b><p>指令：'+html.escape(' | '.join(r['edited_prompt_list']))+'</p><p>评分说明：'+html.escape(r['sc_reasoning'])+'</p><div class="pair">')
 for s in ['src','tgt']:page.append(f'<a href="{r[s+"_local"]}">{s.upper()}<img src="{r[s+"_local"]}"></a>')
 page.append('</div>')
for start in range(0,len(records),4):
 batch=records[start:start+4];im=Image.new('RGB',(1100,340*len(batch)),'white');draw=ImageDraw.Draw(im)
 for i,r in enumerate(batch):
  draw.text((8,340*i+4),r['omni_edit_id']+' | SRC left / TGT right',fill='black')
  for j,s in enumerate(['src','tgt']):
   with Image.open(OUT/r[s+'_local']) as raw:
    thumb=ImageOps.contain(raw.convert('RGB'),(540,300));im.paste(thumb,(550*j+(550-thumb.width)//2,340*i+30))
 im.save(OUT/f'background_{start//4+1:02}.jpg',quality=90)
(OUT/'index.html').write_text('\n'.join(page));(OUT/'manifest.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records));(OUT/'errors.json').write_text(json.dumps(errors,indent=2))
print('pairs',len(records),'errors',len(errors),flush=True)
if errors:raise SystemExit(1)
