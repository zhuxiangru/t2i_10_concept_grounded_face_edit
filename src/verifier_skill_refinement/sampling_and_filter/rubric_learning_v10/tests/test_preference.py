"""离线验证缺口比较、平局和已有合格筛选策略。"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.orchestrator.rubric_aggregator import RubricAggregator
from src.orchestrator.dataset_selector import select_candidates
from src.orchestrator.preference import compute_epsilon_E, preferred_indices


def answers(score):
    return [{"quality_score": score, "cep_usage": {
        "correctness": True, "edit_visual_quality": True, "preserve_quality": True}}]


class PreferenceTest(unittest.TestCase):
    def test_all_failed_still_has_best(self):
        scorer = RubricAggregator()
        ratings = {i: scorer.rating(answers(s)) for i, s in enumerate([2, 5, 5])}
        self.assertEqual(select_candidates({i: {"results": answers(s)} for i, s in enumerate([2, 5, 5])}), {"best": [1, 2], "best_qualified": []})

    def test_serious_tie_ignores_later_layers(self):
        ratings = {0: ((1, 2), 1, .9, .9), 1: ((1, 2), 3, .5, .5)}
        self.assertEqual(preferred_indices(ratings), [0, 1])

    def test_c_gap_before_e_and_saturation(self):
        ratings = {0: ((0, 0), 1, 1., 1.), 1: ((0, 0), .5, .5, .5)}
        self.assertEqual(preferred_indices(ratings), [1])
        scorer = RubricAggregator()
        self.assertEqual(scorer.rating(answers(7))[:2], scorer.rating(answers(10))[:2])

    def test_e_range_then_p_and_ties(self):
        ratings = {0: ((0, 0), 0, .90, .80), 1: ((0, 0), 0, .89, .95),
                   2: ((0, 0), 0, .89, .95), 3: ((0, 0), 0, .70, 1.)}
        self.assertEqual(preferred_indices(ratings), [1, 2])
        self.assertEqual(set(preferred_indices(dict(reversed(list(ratings.items()))))), {1, 2})

    def test_empty_and_missing_usage(self):
        self.assertEqual(select_candidates({}), {'best': [], 'best_qualified': []})
        self.assertEqual(preferred_indices({0: ((0, 0), 0, None, None)}), [0])
        with self.assertRaises(ValueError):
            RubricAggregator().rating([])

    def test_existing_saved_results_preserve_qualified_winners(self):
        root = Path(__file__).resolve().parents[1]
        paths = list((root / 'outputs').glob('**/result.json'))
        checked = 0
        for path in paths:
            data = json.loads(path.read_text())
            rows = data.get('results', [])
            if not rows or not isinstance(rows[0], dict) or 'score' not in rows[0]:
                continue
            scorer = RubricAggregator(data.get('Q_threshold', 6), data.get('C_threshold', 7),
                                      data.get('E_threshold', 7), data.get('P_threshold', 7))
            ratings = {i: scorer.rating(r['results']) for i, r in enumerate(rows)
                       if r.get('results') and not r.get('error')}
            legacy = {i: scorer.score(scorer.cep_aggregate(rows[i]['results'])) for i in ratings}
            legacy = {i: s for i, s in legacy.items()
                      if all(scorer.cep_aggregate(rows[i]['results'])[k]['qualified'] for k in ('Q', 'C', 'E', 'P'))}
            es = [s['E'] for s in legacy.values() if s['E'] is not None]
            if es:
                threshold = max(es) - compute_epsilon_E(es)
                legacy = {i: s for i, s in legacy.items() if s['E'] is not None and s['E'] >= threshold}
            expected = []
            if legacy:
                peak = max(s['P'] or 0 for s in legacy.values())
                expected = [i for i, s in legacy.items() if (s['P'] or 0) == peak]
            self.assertEqual(select_candidates(dict(enumerate(rows)), Q_threshold=scorer.Q_threshold,
                                               C_threshold=scorer.C_threshold, E_threshold=scorer.E_threshold,
                                               P_threshold=scorer.P_threshold)['best_qualified'], expected, str(path))
            checked += 1
        if not checked:
            self.skipTest('No saved evaluation results available')


if __name__ == '__main__':
    unittest.main()
