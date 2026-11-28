import ast,json,logging,subprocess,copy
from pathlib import Path
root = Path(__file__).resolve().parents[1]
manifest = [{'target': str(p), 'staged': str(p)} for directory in ('07_generate_tgt_image', '08_generate_reverse_instruction') for p in (root.parent / directory / 'src').glob('*.py') if 'def filter_records(' in p.read_text()]
for entry in manifest:
 p=Path(entry['staged']);s=p.read_text()
 if p.suffix=='.sh':subprocess.run(['bash','-n',str(p)],check=True);continue
 tree=ast.parse(s)
 funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='filter_records']
 scope={'log':logging.getLogger('test'),'extract_candidates':lambda r:[{}], 'extract_instruction':lambda r:['edit'], 'extract_best_qualified_target_image_path':lambda r:'target.png','Path':Path}
 exec(compile(ast.Module(body=funcs,type_ignores=[]),str(p),'exec'),scope)
 base={'uid':'x','select_edited_image_info':{'status':'rejected'},'label':{'is_human_centric':True},'real_image_ref_info':{'size':{'short_side':1024},'aesthetic_clipscore':8},'classify_info':{'in_taxonomy':True},'real_image_ref_portrait_info':{'is_portrait':True,'aesthetic_score':8},'forward_info':{'summary':{'forward_verdict':'pass'}}}
 for value in [None, {}, {'in_taxonomy': False}, {'in_taxonomy': None}, {'in_taxonomy': 'true'}, {'in_taxonomy': 1}, {'in_taxonomy': True}]:
  r=copy.deepcopy(base);r['image_in_taxonomy']=value;before=copy.deepcopy(r)
  passed,blocked,stats=scope['filter_records']([r],512,5,6)
  expected=isinstance(value, dict) and value.get('in_taxonomy') is True
  assert bool(passed)==expected,(entry['target'],value)
  assert bool(blocked)!=expected
  assert stats['fail_body_visual_region']==int(not expected)
  assert r==before
 print(entry['target'],'PASS')
