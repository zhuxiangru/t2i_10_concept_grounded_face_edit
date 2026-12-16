import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('audit',Path(__file__).resolve().parents[1]/'scripts/audit_selection.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
def record(scores):
 return {'uid':'test','real_image_ref_info':{'aesthetic_clipscore':5},
 'real_image_ref_portrait_info':{'aesthetic_score':8},'select_edited_image_info':{
 'results':[{'results':[{'quality_score':s,'cep_usage':{'correctness':False,'edit_visual_quality':False,'preserve_quality':True}} for s in scores]}]}}
class AuditTest(unittest.TestCase):
 def test_single_five_and_no_mutation(self):
  import copy
  r=record([5,8]);old=copy.deepcopy(r);c,d=a.audit_record(r)
  self.assertEqual(d['new'],{'best':[0],'best_qualified':[0]})
  self.assertEqual(c['low_source_changed'],1);self.assertEqual(r,old)
 def test_two_fives_fail_qualification(self):
  _,d=a.audit_record(record([5,5]));self.assertEqual(d['new']['best_qualified'],[])
 def test_missing_answers_not_assumed_qualified(self):
  c,d=a.audit_record({'uid':'x'});self.assertIsNone(d)
  self.assertEqual(c['other_source_without_answers'],1)
 def test_failed_candidate_excluded(self):
  r=record([9]);r['select_edited_image_info']['results'][0]['error']='timeout'
  c,d=a.audit_record(r);self.assertEqual(c['runtime_error_records'],1)
  self.assertEqual(c['best_qualified_after'],0)
if __name__=='__main__':unittest.main()
