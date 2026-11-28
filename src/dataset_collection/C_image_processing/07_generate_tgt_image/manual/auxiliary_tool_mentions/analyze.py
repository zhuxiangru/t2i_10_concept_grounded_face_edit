"""Stream saved 07/03+04 artifacts; count model output, never prompts or paths."""
import collections, hashlib, json, re, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
PATTERNS={
 'chroma_change':r'chroma(?:[ _-]change)?|色度(?:变化|差异|图)|色差图',
 'overlay_brightness':r'overlay[ _-]brightness|(?:lightness|brightness)[ _-](?:change|view|map|overlay)|(?:亮度|明度)(?:变化|差异|图)|亮度叠加',
 'canny_overlay':r'canny[ _-]overlay|edge[ _-]overlay|边缘叠加|轮廓叠加',
 'overlay_color':r'overlay[ _-]color|(?:source[ /-]*target|source/target|equal[ -]weight|50[ /-]*50)[ -]blend|blend(?:ed)?[ -](?:view|image|overlay)|混合(?:视图|图像|图)|融合图',
 'diff_heatmap':r'diff(?:erence)?[ _-]heat[ _-]?map|difference[ _-]map|差异热(?:力)?图|差分热(?:力)?图|差异图',
 'canny_black':r'canny[ _-]black|edges?[ -]on[ -]black|black[ -](?:background[ -])?edge|黑底(?:边缘|轮廓)|黑色背景.*?边缘',
}
RX={k:re.compile(v,re.I) for k,v in PATTERNS.items()}
COMBINED=re.compile("|".join("(?P<"+k+">"+v+")" for k,v in PATTERNS.items()), re.I)
ALIASES={
'chroma_change':['chroma','色度变化','色度差异','色度图','色差图'],
'overlay_brightness':['overlay_brightness','overlay-brightness','overlay brightness','lightness change','lightness-change','lightness view','lightness map','lightness overlay','brightness change','brightness-change','brightness view','brightness map','brightness overlay','亮度变化','明度变化','亮度差异','明度差异','亮度图','明度图','亮度叠加'],
'canny_overlay':['canny_overlay','canny-overlay','canny overlay','edge overlay','edge-overlay','边缘叠加','轮廓叠加'],
'overlay_color':['overlay_color','overlay-color','overlay color','source/target blend','source-target blend','source target blend','equal-weight blend','50/50 blend','50-50 blend','blend view','blended view','blend image','blended image','blend overlay','blended overlay','混合视图','混合图像','混合图','融合图'],
'diff_heatmap':['diff_heatmap','diff-heatmap','diff heatmap','difference heatmap','difference-heatmap','difference map','difference-map','差异热图','差异热力图','差分热图','差分热力图','差异图'],
'canny_black':['canny_black','canny-black','canny black','edges on black','edge on black','edges-on-black','edge-on-black','black-background edge','black background edge','black edge','黑底边缘','黑底轮廓'],
}
GENERIC=re.compile(r'heatmap|heat map|canny|edge map|auxiliary|辅助|热力图|边缘图',re.I)
COMMENT=re.compile(r'helpful|useful|helps?\b|support|confirm|corroborat|mislead|exaggerat|cannot|does not establish|not sufficient|alone|not reliable|有助|帮助|支持|佐证|夸大|误导|不足|不能',re.I)
seen=collections.defaultdict(set);stats={}; examples=collections.defaultdict(list);issues=[];manifest=[]
def bucket(name):
 return stats.setdefault(name,{'units':0,'any_tool':0,'generic_only':0,'tools':dict.fromkeys(RX,0),'exact':dict.fromkeys(RX,0)})
def count(kind,uid,identity,body,stage,dataset,metadata):
 if not body:return
 digest=hashlib.blake2b((str(uid)+'\0'+identity+'\0'+body).encode(),digest_size=16).digest()
 groups=[kind,kind+'/'+stage,kind+'/dataset/'+dataset]
 if all(digest in seen[group] for group in groups):return
 lower=body.lower()
 hits={k for k,aliases in ALIASES.items() if any(alias in lower for alias in aliases)}
 exact={k for k in RX if k in lower}
 generic=any(x in lower for x in ['heatmap','heat map','canny','edge map','auxiliary','辅助','热力图','边缘图'])
 for group in groups:
  if digest in seen[group]:continue
  seen[group].add(digest);b=bucket(group);b['units']+=1;b['any_tool']+=bool(hits);b['generic_only']+=bool(generic and not hits)
  for k in hits:b['tools'][k]+=1
  for k in exact:b['exact'][k]+=1
 if digest in seen['examples/'+kind]:return
 seen['examples/'+kind].add(digest)
 for k in hits:
  if all(len(examples[kind+'/'+k+'/'+tag])>=25 for tag in ['comment','mention']):continue
  for sentence in re.split(r'(?<=[.!?。])\s+|\n',body):
   if RX[k].search(sentence):
    tag='comment' if COMMENT.search(sentence) else 'mention'
    key=kind+'/'+k+'/'+tag
    if len(examples[key])<25:
     examples[key].append({'uid':uid,**metadata,'text':sentence[:2200]})
    break

def walk(node,uid,stage,dataset,file):
 if isinstance(node,list):
  for x in node:walk(x,uid,stage,dataset,file)
 elif isinstance(node,dict):
  # Each candidate has final atomic answers + image identity.
  if isinstance(node.get('image_paths'),dict) and isinstance(node.get('results'),list):
   identity=str(node['image_paths'].get('target',''))
   atoms=node['results'];texts=[]
   for atom in atoms:
    if not isinstance(atom,dict):continue
    body='\n'.join(str(atom.get(k) or '') for k in ['visual_observation','reasoning','answer','explanation'])
    if body.strip():
     texts.append(body)
     count('atomic_answer',uid,identity+'\0'+str(atom.get('question_index',atom.get('question_subject',''))),body,stage,dataset,{'file':file,'target':identity,'question':atom.get('question_index'),'score':atom.get('quality_score')})
   count('candidate_answer',uid,identity,'\n'.join(texts),stage,dataset,{'file':file,'target':identity})
  if node.get('stage') in ['generate_answers','review_answers','revise_answers']:
   raw=node.get('raw_response')
   if not isinstance(raw,str) or not raw.strip():raw=json.dumps(node.get('parsed_result') or {},ensure_ascii=False)
   # Output only; never prompt or supplied image list.
   paths=node.get('image_paths') or []
   if isinstance(paths,dict): identity=str(paths.get('target',''))
   else: identity=str(paths[1] if len(paths)>1 else '')
   count('call_'+node['stage'],uid,identity,raw,stage,dataset,{'file':file,'target':identity,'engine':node.get('engine')})
   return
  for key,value in node.items():
   if key in ['prompt','messages','raw_response','parsed_result','question_generation_info','question_infos','question_review','question_config','image_paths','generation_prompt']:continue
   if isinstance(value,(dict,list)):walk(value,uid,stage,dataset,file)

files=[p for stage in ['03_judge_and_select_best','04_loop_generate_until_pass'] for p in (ROOT/'outputs'/stage).rglob('*') if p.is_file() and 'jsonl' in p.name and '.pending_' not in p.name]
files.sort(key=lambda p:(p.name!='hc_labeled.jsonl',str(p)))
start=time.time()
record_seen=set()
for i,p in enumerate(files,1):
 rel=p.relative_to(ROOT);parts=rel.parts;stage=parts[1][:2];dataset='/'.join(parts[2:-1]);size=p.stat().st_size;lines=bad=0
 with p.open('rb') as f:
  while f.tell()<size:
   line=f.readline()
   if not line:break
   if not line.strip():continue
   if b'select_edited_image_info' not in line and b'candidate_checkpoint' not in str(p).encode() and b'loop_edited_image_info' not in line:
    lines+=1;continue
   record_digest=hashlib.blake2b(stage.encode()+line,digest_size=16).digest()
   if record_digest in record_seen:
    lines+=1;continue
   record_seen.add(record_digest)
   try:r=json.loads(line)
   except (ValueError,UnicodeError):bad+=1;continue
   lines+=1
   if lines%1000==0:print(f'  reading {i}/{len(files)} row={lines} elapsed={time.time()-start:.0f}s',flush=True)
   if not isinstance(r,dict):continue
   uid=r.get('uid','')
   if 'candidate_checkpoint' in p.name:
    walk(r.get('result'),uid,stage,dataset,str(rel));walk(r.get('interactions'),uid,stage,dataset,str(rel))
   else:
    walk(r.get('select_edited_image_info'),uid,stage,dataset,str(rel))
    walk(r.get('loop_edited_image_info'),uid,stage,dataset,str(rel))
 manifest.append({'path':str(rel),'bytes':size,'rows':lines,'invalid_lines':bad})
 print(f'{i}/{len(files)} {rel} rows={lines} bad={bad} elapsed={time.time()-start:.0f}s',flush=True)
 (OUT/'statistics.json').write_text(json.dumps({'stats':stats,'manifest':manifest,'patterns':ALIASES,'elapsed_seconds':time.time()-start},ensure_ascii=False,indent=2))
 (OUT/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2))
