import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
MODULE=Path(__file__).resolve().parents[1]
class ApplyAuditTest(unittest.TestCase):
 def test_audit_then_apply_and_backup(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); p=root/'inputs/03_judge_and_select_best/gpt-image-edit-1.5m/test/hc_labeled.jsonl'
   p.parent.mkdir(parents=True)
   row={'uid':'sample','select_edited_image_info':{'status':'exhausted','results':[{
    'image_paths':{'target':'/test/image.png'},'results':[{'quality_score':8,'cep_usage':{
     'correctness':True,'edit_visual_quality':False,'preserve_quality':False}}]}]}}
   original=json.dumps(row)+'\n';p.write_text(original)
   subprocess.run([sys.executable,str(MODULE/'scripts/audit_selection.py'),'--datasets','gie','--input-root',str(root/'inputs'),'--report-dir',str(root/'report')],check=True,capture_output=True)
   self.assertEqual(p.read_text(),original)
   subprocess.run([sys.executable,str(MODULE/'scripts/apply_selection_audit.py'),str(root/'report/summary.json')],check=True,capture_output=True)
   info=json.loads(p.read_text())['select_edited_image_info']
   self.assertEqual(info['best'],[0]);self.assertEqual(info['best_qualified'],[0])
   self.assertEqual(info['best_tgt_path'],'/test/image.png')
   self.assertEqual(next(p.parent.glob('*.audit_backup_*')).read_text(),original)
if __name__=='__main__': unittest.main()
