"""离线回归：完整 Q/C/E/P 门槛与 reward 的候选集合分离。"""
import importlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.orchestrator.dataset_selector import select_candidates
runner = importlib.import_module('src.orchestrator.run_one_sample')


def row(score, c=False, e=False, p=False):
    return {'quality_score': score, 'cep_usage': {
        'correctness': c, 'edit_visual_quality': e, 'preserve_quality': p}}


def candidate(*rows):
    return {'results': list(rows)}


class SelectorGateTest(unittest.TestCase):
    def test_high_mean_does_not_hide_failing_e_or_p_item(self):
        for usage in ('e', 'p'):
            with self.subTest(usage=usage):
                bad = candidate(row(8, c=True, e=True, p=True),
                                row(6, **{usage: True}), row(10, **{usage: True}))
                good = candidate(row(7, c=True, e=True, p=True))
                result = select_candidates({3: bad, 9: good})
                self.assertEqual(result['best'], [3])
                self.assertEqual(result['best_qualified'], [9])

    def test_q_c_and_missing_usage(self):
        for bad in (candidate(row(5), row(9, c=True, e=True, p=True)),
                    candidate(row(6, c=True), row(9, e=True, p=True)),
                    candidate(row(9, c=True, p=True)), candidate(row(9, c=True, e=True))):
            result = select_candidates({7: bad})
            self.assertEqual(result, {'best': [7], 'best_qualified': []})

    def test_boundaries_ties_custom_thresholds_and_errors(self):
        good = candidate(row(7, c=True, e=True, p=True))
        entries = {2: good, 8: good, 10: {'error': 'API failed', **good}, 11: None, 12: {'results': []}}
        self.assertEqual(select_candidates(entries), {'best': [2, 8], 'best_qualified': [2, 8]})
        self.assertEqual(select_candidates(entries, E_threshold=8)['best_qualified'], [])
        self.assertEqual(select_candidates(entries, P_threshold=8)['best_qualified'], [])
        self.assertEqual(select_candidates({}), {'best': [], 'best_qualified': []})
        with self.assertRaises(TypeError):
            select_candidates({0: ((0, 0), 0, .8, .8)})

    def test_runner_retains_unqualified_best_and_single_candidate_override(self):
        entry = {**candidate(row(7, c=True, e=True, p=True)),
                 'image_paths': {'source': '/fake/source', 'target': '/fake/target'},
                 'mode': 'simple'}
        sample = {'uid': 'offline', 'instruction': 'edit', 'src_path': '/fake/source',
                  'tgt_paths': ['/fake/target']}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(runner.SimpleJudgeOnePair, 'judge_one_pair', side_effect=AssertionError('API called')):
            result, success, reason = runner.run_one_sample(
                sample, Path(directory), mode='simple', existing_question_infos=[{'description': 'test'}],
                existing_results=[entry], E_threshold=7, P_threshold=7)
        self.assertTrue(success, reason)
        self.assertEqual(result['best'], [0])
        self.assertEqual(result['best_qualified'], [])
        self.assertIsNone(result['best_tgt_path'])
        self.assertEqual((result['E_threshold'], result['P_threshold']), (8, 8))


if __name__ == '__main__':
    unittest.main()
