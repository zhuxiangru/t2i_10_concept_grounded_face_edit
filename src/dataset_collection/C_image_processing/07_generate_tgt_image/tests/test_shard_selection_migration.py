import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT))
from migrate_stage03_selection import evidence
from shard_stage03 import is_complete

class MigrationTests(unittest.TestCase):

    def test_rebase_allows_selection_but_rejects_changed_answers(self):
        old={'uid':'u','select_edited_image_info':{'best':[], 'status':'exhausted','results':[{'results':[{'quality_score':7}],'rating':[1]}]}}
        new=copy.deepcopy(old)
        new['select_edited_image_info'].update(best=[0],status='accepted')
        new['select_edited_image_info']['results'][0]['rating']=[0,.7,.7]
        self.assertEqual(evidence(copy.deepcopy(old)),evidence(copy.deepcopy(new)))
        new['select_edited_image_info']['results'][0]['results'][0]['quality_score']=8
        self.assertNotEqual(evidence(old),evidence(new))

    def test_completion_checks_q_and_c(self):
        summary={'status':'accepted','selection_version':'max_gap_single_defect_e_band_p_v2','config':{'Q_threshold':5.,'C_threshold':6.,'E_threshold':6.,'P_threshold':6.},'paths':set()}
        self.assertTrue(is_complete(summary,{},6.,6.))
        summary['config']['Q_threshold']=6.
        self.assertFalse(is_complete(summary,{},6.,6.))

if __name__=='__main__': unittest.main()
