import ast,collections,datetime,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parent))
from src.streaming_records import iter_jsonl
from image_paths import resolve_image_path
module=ROOT.parent/'08_generate_reverse_instruction/src/01_judge_and_fix_reverse.py'
tree=ast.parse(module.read_text());names={'filter_records','get_revised_forward_instruction','get_best_qualified_target_image_path'}
ns={};exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(module),'exec'),ns)
base=ROOT.parent/'08_generate_reverse_instruction/outputs/01_judge_and_fix_reverse'
images=ROOT.parents[3]/'data/source_image_download'
rows={};manifest=[]
for p in sorted(base.rglob('hc_labeled.jsonl')):
 subset=str(p.parent.relative_to(base));n=0
 for r in iter_jsonl(p):
  n+=1;uid=r.get('uid');rev=r.get('reverse_info') or {};rs=rev.get('summary') or {};fw=(r.get('forward_info') or {}).get('summary') or {}
  target=ns['get_best_qualified_target_image_path'](r);source=r.get('real_image_ref');forward=ns['get_revised_forward_instruction'](r);reverse=rs.get('instruction')
  complete=bool(source and target and forward and isinstance(reverse,str) and reverse.strip())
  item={'uid':uid,'subset':subset,'reverse_verdict':rs.get('reverse_verdict','missing'),'complete_fields':complete,'usable':False}
  if complete:
   if subset.startswith('imgedit/'):image_root=images/'imgedit_download/outputs'
   elif subset.startswith('pico-banana-400k/'):image_root=images/'pico_download/outputs/source_images'
   elif subset.startswith('omniedit_original/'):image_root=images/'omniedit_original_download'
   else:image_root=images/'gpt_image_1_5m_download/outputs/source_images'/subset.split('/')[1]
   sp=resolve_image_path(image_root,source);tp=Path(target)
   item.update(src_path=str(sp),tgt_path=str(tp),source_exists=sp.is_file(),target_exists=tp.is_file())
   passed,_,_=ns['filter_records']([r],512,5.5,7,log_stats=False)
   match=rev.get('forward_instruction')==forward and rev.get('tgt_path')==target
   # 原图使用当前路径解析规则，允许 OmniEdit 官方迁移路径。
   saved_source=rev.get('src_path');source_match=bool(saved_source) and resolve_image_path(image_root,saved_source)==sp
   item.update(upstream_pass=bool(passed),reverse_matches_current=match and source_match)
   item['usable']=bool(passed and rs.get('reverse_verdict')=='pass' and match and source_match and item['source_exists'] and item['target_exists'])
  rows[(subset,uid)]=item
 manifest.append({'file':str(p),'rows':n,'bytes':p.stat().st_size})
 print(subset,n,flush=True)
counts={}
for r in rows.values():
 c=counts.setdefault(r['subset'],collections.Counter());c['records']+=1;c['reverse_'+str(r['reverse_verdict'])]+=1
 for key in ['complete_fields','usable']:c[key]+=bool(r[key])
 if r['complete_fields']:
  c['complete_files']+=r['source_exists'] and r['target_exists']
  c['missing_source']+=not r['source_exists'];c['missing_target']+=not r['target_exists']
  c['mismatch']+=not r['reverse_matches_current'];c['upstream_rejected']+=not r['upstream_pass']
total=sum(counts.values(),collections.Counter())
report={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'criteria':'official outputs; unique subset+uid; current upstream 512/5.5/7; accepted target; reverse pass; matching pair/instruction; both files exist','counts':counts,'total':total,'manifest':manifest}
out=Path(__file__).parent
(out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
with (out/'usable.jsonl').open('w') as f:
 for r in rows.values():
  if r['usable']:f.write(json.dumps(r,ensure_ascii=False)+'\n')
with (out/'incomplete.jsonl').open('w') as f:
 for r in rows.values():
  if r['complete_fields'] and not r['usable']:f.write(json.dumps(r,ensure_ascii=False)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=2))
