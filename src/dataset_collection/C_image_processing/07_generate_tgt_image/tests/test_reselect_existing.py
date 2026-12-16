"""离线重算不调用模型；验证统一门槛、状态、备份、原始答案和重复执行。"""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(MODULE))
sys.path.insert(0,str(MODULE.parents[2]/'verifier_skill_refinement/sampling_and_filter'))
from scripts.selection_refresh import DEFAULT_THRESHOLDS, refresh_record, selection_is_current
from scripts.reselect_existing import process_file


def entry(c,e,p,path='/a.png'):
    return {'image_paths':{'target':path},'results':[
        {'quality_score':score,'cep_usage':{'correctness':k=='C','edit_visual_quality':k=='E','preserve_quality':k=='P'}}
        for k,score in zip('CEP',(c,e,p))]}


def record(entries):
    return {'uid':'test','select_edited_image_info':{'results':entries,'best':[0],
        'best_qualified':[],'status':'exhausted','interactions':[{'original':'kept'}]},
        'target_image_info':{'candidates':[{'image_id':str(i),'image_path':e['image_paths']['target']} for i,e in enumerate(entries)]},
        'pipeline_drop':{'reason':'no_qualified_target_after_max_images'},
        'loop_edited_image_info':{'final_status':'exhausted','rounds':[{'status':'exhausted'}]}}


class ReselectTests(unittest.TestCase):
    def test_single_candidate_newly_qualified_and_identities(self):
        r=record([entry(7,7,6)])
        before=copy.deepcopy(r)
        self.assertTrue(refresh_record(r))
        s=r['select_edited_image_info']
        self.assertEqual(s['best'],[0]);self.assertEqual(s['best_qualified'],[0])
        self.assertEqual(s['status'],'accepted')
        self.assertEqual(s['selected']['image_path'],'/a.png')
        self.assertEqual(s['best_tgt_path'],'/a.png')
        self.assertEqual(s['results'][0]['results'],before['select_edited_image_info']['results'][0]['results'])
        self.assertEqual(s['interactions'],before['select_edited_image_info']['interactions'])
        self.assertNotIn('pipeline_drop',r)
        self.assertEqual(r['loop_edited_image_info']['rounds'],before['loop_edited_image_info']['rounds'])
        self.assertTrue(selection_is_current(s,DEFAULT_THRESHOLDS))
    def test_two_distinct_defects_do_not_qualify(self):
        only=entry(6,9,7)
        only["results"].append({"quality_score":5,"cep_usage":{
            "correctness":True,"edit_visual_quality":False,"preserve_quality":False}})
        only["results"].append({"quality_score":5,"cep_usage":{
            "correctness":False,"edit_visual_quality":True,"preserve_quality":False}})
        r=record([only]);refresh_record(r)
        self.assertEqual(r["select_edited_image_info"]["best"],[0])
        self.assertEqual(r["select_edited_image_info"]["best_qualified"],[])
    def test_partial_errors_preserved_with_valid_winner(self):
        r=record([{'image_paths':{'target':'/fail.png'},'error':'API failed','results':[]},entry(7,7,6)])
        r['select_edited_image_info']['status']='error'
        refresh_record(r)
        self.assertEqual(r['select_edited_image_info']['best'],[1])
        self.assertEqual(r['select_edited_image_info']['best_qualified'],[1])
        self.assertEqual(r['select_edited_image_info']['status'],'error')
    def test_file_backup_preview_and_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'data.jsonl';raw=json.dumps(record([entry(7,7,6)]))+'\n'
            path.write_text(raw)
            self.assertEqual(process_file(path)['newly_qualified'],1)
            self.assertEqual(path.read_text(),raw)
            result=process_file(path,True)
            self.assertEqual(Path(result['backup']).read_text(),raw)
            again=process_file(path,True)
            self.assertEqual(again['updated'],0)
            self.assertIsNone(again['backup'])
    def test_resume_rejects_old_rule_and_changed_q(self):
        r=record([entry(7,7,6)]);refresh_record(r)
        self.assertFalse(selection_is_current(r['select_edited_image_info'],{**DEFAULT_THRESHOLDS,'Q_threshold':6}))
        r['select_edited_image_info'].pop('selection_version')
        self.assertFalse(selection_is_current(r['select_edited_image_info'],DEFAULT_THRESHOLDS))

    def test_file_checkpoint_resumes_without_losing_records(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'data.jsonl'
            raw=''.join(json.dumps(record([entry(7,7,6)]))+'\n' for _ in range(3))
            path.write_text(raw)
            for expected in [1,2,3]:
                result=process_file(path,True,budget=0)
                self.assertTrue(result['pending'])
                self.assertEqual(result['records'],expected)
                self.assertEqual(path.read_text(),raw)
            result=process_file(path,True,budget=0)
            self.assertEqual(result['updated'],3)
            self.assertEqual(result['newly_qualified'],3)
            self.assertEqual(len(path.read_text().splitlines()),3)
            self.assertFalse(path.with_name(path.name+'.reselect_progress.json').exists())


if __name__=='__main__':unittest.main()
