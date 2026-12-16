"""Offline checks for one-question qualification exception and ranking."""
import importlib
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.orchestrator.dataset_selector import select_candidates
from src.orchestrator.preference import SELECTION_VERSION
runner=importlib.import_module('src.orchestrator.run_one_sample')

def row(score,c=False,e=False,p=False):
 return {'quality_score':score,'cep_usage':{'correctness':c,'edit_visual_quality':e,'preserve_quality':p}}
def candidate(c,e,p):return {'results':[row(c,c=True),row(e,e=True),row(p,p=True)]}

class SelectorGateTest(unittest.TestCase):
 def test_qualified_winners_are_same(self):
  self.assertEqual(select_candidates({0:candidate(9,9.5,5),1:candidate(8,9,7),2:candidate(7,8.8,9)}),{'best':[2],'best_qualified':[2]})
 def test_one_multitag_question_can_use_exception(self):
  one={'results':[row(5,c=True,e=True,p=True),row(8,e=True),row(8,p=True)]}
  self.assertEqual(select_candidates({0:one}),{'best':[0],'best_qualified':[0]})
 def test_two_deficient_questions_cannot_use_exception(self):
  two={'results':[row(5,c=True),row(5,e=True),row(8,p=True)]}
  self.assertEqual(select_candidates({0:two}),{'best':[0],'best_qualified':[]})
 def test_q_floor_cannot_be_waived(self):
  below={'results':[row(4.5),row(8,e=True),row(8,p=True)]}
  self.assertEqual(select_candidates({0:below}),{'best':[0],'best_qualified':[]})
 def test_defect_count_breaks_same_gap_tie(self):
  two={'results':[row(5,c=True),row(5,e=True),row(10,p=True)]}
  one={'results':[row(5,c=True),row(10,e=True),row(10,p=True)]}
  self.assertEqual(select_candidates({0:two,1:one}),{'best':[1],'best_qualified':[1]})
 def test_best_and_qualified_can_differ(self):
  a={'results':[row(5.5,c=True),row(5.5,e=True),row(10,p=True)]}
  b={'results':[row(5,c=True),row(10,e=True),row(10,p=True)]}
  self.assertEqual(select_candidates({0:a,1:b}),{'best':[0],'best_qualified':[1]})
 def test_saturated_c(self):
  self.assertEqual(select_candidates({0:candidate(10,7,6),1:candidate(7,8,8)}),{'best':[1],'best_qualified':[1]})
 def test_low_item_cannot_hide_behind_mean(self):
  bad=candidate(10,10,10);bad['results'].append(row(5,p=True))
  self.assertEqual(select_candidates({0:bad,1:candidate(7,7,6)}),{'best':[1],'best_qualified':[1]})
 def test_threshold_boundaries_q_and_custom(self):
  good=candidate(7,7,6);good['results'].append(row(5))
  self.assertEqual(select_candidates({4:good}),{'best':[4],'best_qualified':[4]})
  self.assertEqual(select_candidates({4:good},Q_threshold=6),{'best':[4],'best_qualified':[]})
 def test_errors_empty_and_all_c(self):
  self.assertEqual(select_candidates({0:None,1:{'error':'API'},2:{'results':[]},3:{'results':[row(9,c=True)]}}),{'best':[3],'best_qualified':[3]})
 def test_single_candidate_uniform_thresholds_and_existing_answers(self):
  entry={**candidate(7,7,6),'image_paths':{'source':'/fake/src','target':'/fake/tgt'},'mode':'simple','rating':((0,0),0,.7,.6)}
  sample={'uid':'test','instruction':'edit','src_path':'/fake/src','tgt_paths':['/fake/tgt']}
  with tempfile.TemporaryDirectory() as d,patch.object(runner.SimpleJudgeOnePair,'judge_one_pair',side_effect=AssertionError('API called')):
   result,success,reason=runner.run_one_sample(sample,Path(d),mode='simple',existing_question_infos=[{}],existing_results=[entry])
  self.assertTrue(success,reason)
  self.assertEqual(result['best'],[0]);self.assertEqual(result['best_qualified'],[0])
  self.assertEqual((result['E_threshold'],result['P_threshold']),(6,6))
  self.assertEqual(result['results'][0]['rating'],(0,0,.7,.6))
 def test_fractional_single_defect(self):
  self.assertEqual(select_candidates({0:candidate(5.5,8,8)}),{'best':[0],'best_qualified':[0]})
 def test_custom_threshold_gap_above_one(self):
  self.assertEqual(select_candidates({0:candidate(5,8,8)},C_threshold=7),{'best':[0],'best_qualified':[]})
 def test_selection_version(self):
  self.assertEqual(SELECTION_VERSION,'max_gap_single_defect_e_band_p_v2')

if __name__=='__main__':unittest.main()
