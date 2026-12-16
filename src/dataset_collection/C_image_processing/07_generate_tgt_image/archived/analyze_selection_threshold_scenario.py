#!/usr/bin/env python3
"""Read-only bounded scans of formal results and unmerged shards; no model calls."""
import argparse,json,time,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[2]/'verifier_skill_refinement/sampling_and_filter'))
from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
USAGE={'C':'correctness','E':'edit_visual_quality','P':'preserve_quality'}
TH={'Q':5,'C':7,'E':7,'P':6}

def candidate(entry,index):
 rows=entry.get('results') or []
 if entry.get('error') or not rows:return None
 vals={'Q':[r['quality_score'] for r in rows]}
 vals.update({k:[r['quality_score'] for r in rows if r['cep_usage'][u]] for k,u in USAGE.items()})
 if not vals['E'] or not vals['P']:return None
 mins={k:min(v) if v else None for k,v in vals.items()}
 return {'index':index,'path':(entry.get('image_paths') or {}).get('target'),'min':mins,'mean':{k:sum(v)/len(v) if v else None for k,v in vals.items()},'fail':[k for k,v in mins.items() if v is not None and v<TH[k]],'gap':max([0]+[TH[k]-v for k,v in mins.items() if v is not None]),'answers':rows}

def main():
 p=argparse.ArgumentParser();p.add_argument('dataset');p.add_argument('--budget',type=float,default=8);p.add_argument('--Q',type=float,default=5);p.add_argument('--C',type=float,default=6);p.add_argument('--E',type=float,default=5);p.add_argument('--P',type=float,default=6);a=p.parse_args()
 global TH
 TH={'Q':a.Q,'C':a.C,'E':a.E,'P':a.P}
 out=ROOT/'outputs/manual/failure_review_Q5_C6_E5_P6';out.mkdir(parents=True,exist_ok=True)
 statep=out/(a.dataset+'.state.json');compact=out/(a.dataset+'.jsonl');samplesp=out/(a.dataset+'.samples.json')
 state=json.loads(statep.read_text()) if statep.exists() else {'file':0,'offset':0,'output_size':0,'samples':{},'done':False,'thresholds':TH}
 if state.get('thresholds') != TH: raise SystemExit('Thresholds differ from scan checkpoint')
 if state['done']:print(a.dataset,'done');return
 paths=[]
 for stage in ['03_judge_and_select_best','04_loop_generate_until_pass']:
  paths += sorted((ROOT/'outputs'/stage/a.dataset).rglob('hc_labeled.jsonl'))
 shardroot=ROOT/'outputs/03_judge_and_select_best_shards'/a.dataset
 # resume contributes missing UIDs; active results take precedence later.
 for root in sorted(shardroot.rglob('manifest.json')) if shardroot.exists() else []:
  if (root.parent/'merged.json').exists() or '.pre_' in str(root):continue
  paths+=sorted(root.parent.glob('shard_*/results.jsonl.resume.jsonl'))
  paths+=sorted(root.parent.glob('shard_*/results.jsonl'))
 if 'paths' not in state:
  state['paths']=[{'path':str(x),'size':x.stat().st_size} for x in paths]
 paths=state['paths'];started=time.monotonic()
 with compact.open('r+b' if compact.exists() else 'w+b') as target:
  target.truncate(state['output_size']);target.seek(state['output_size'])
  while state['file']<len(paths):
   spec=paths[state['file']];path=Path(spec['path']);stage='04' if '04_loop' in str(path) else '03';shard='shards' in str(path)
   with path.open('rb') as stream:
    stream.seek(state['offset'])
    while stream.tell()<spec['size']:
     raw=stream.readline()
     if not raw:break
     if not raw.endswith(b'\n'):
      break
     state['offset']=stream.tell()
     r=json.loads(raw);info=r.get('select_edited_image_info') or {}
     if info:
      entries=info.get('results') or []
      cs=[c for i,e in enumerate(entries) if (c:=candidate(e,i))]
      status=info.get('status');error=status not in ('accepted','exhausted') or bool(info.get('error')) or len(cs)!=len(entries) or not cs
      row={'uid':r.get('uid'),'stage':stage,'dataset':a.dataset,'shard':shard,'error':error}
      if not error:
       sel=select_candidates(dict(enumerate(entries)),Q_threshold=a.Q,C_threshold=a.C,E_threshold=a.E,P_threshold=a.P)
       best=next(c for c in cs if c['index']==sel['best'][0]);qualified=bool(sel['best_qualified'])
       row.update(qualified=qualified,fail=best['fail'],gap=best['gap'],min=best['min'],mean=best['mean'])
       # A few deterministic cases per failure pattern/stage, all candidate scores retained.
       key=stage+':'+','.join(best['fail'])+':'+('border' if best['gap']<=1 else 'large')
       if not qualified and key not in state['samples'] and len(cs)<=10:
        sample={'uid':r.get('uid'),'dataset':a.dataset,'stage':stage,'instruction':info.get('instruction') or r.get('generation_prompt'),'src_path':info.get('src_path') or (entries[0].get('image_paths') or {}).get('source'),'best':sel['best'],'candidates':cs,'file':str(path),'thresholds':TH}
        state['samples'][key]=sample
      target.write((json.dumps(row,ensure_ascii=False)+'\n').encode())
     if time.monotonic()-started>=a.budget:break
    else:pass
    ended=stream.tell()>=spec['size'] or not raw or not raw.endswith(b'\n')
   if ended:state['file']+=1;state['offset']=0
   if time.monotonic()-started>=a.budget:break
  target.flush();state['output_size']=target.tell()
 state['done']=state['file']==len(paths)
 temp=statep.with_suffix('.tmp');temp.write_text(json.dumps(state,ensure_ascii=False));os.replace(temp,statep)
 print(json.dumps({'dataset':a.dataset,'file':state['file'],'files':len(paths),'offset':state['offset'],'done':state['done']}),flush=True)
 if state['done']:samplesp.write_text(json.dumps(list(state['samples'].values()),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
