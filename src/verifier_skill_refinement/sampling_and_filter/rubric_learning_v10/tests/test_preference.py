"""Offline selection checks."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.orchestrator.preference import preferred_indices
from src.orchestrator.rubric_aggregator import RubricAggregator


class PreferenceTest(unittest.TestCase):
    def test_gap_dominates(self):
        self.assertEqual(preferred_indices({0:(2,1,.99,.99),1:(1,4,.1,.1)}), [1])

    def test_defect_count_breaks_equal_gap_tie(self):
        self.assertEqual(preferred_indices({0:(1,2,.99,.99),1:(1,1,.6,.6)}), [1])

    def test_e_then_p(self):
        self.assertEqual(preferred_indices({0:(1,1,.9,.7),1:(1,1,.88,.9)}), [1])

    def test_e_band(self):
        self.assertEqual(preferred_indices({0:(0,0,.9,.7),1:(0,0,.88,.9),2:(0,0,.7,1.)}), [1])
        self.assertEqual(preferred_indices({0:(0,0,.9,.7),1:(0,0,.7,1.)}), [0])

    def test_ties(self):
        rows={8:(0,0,.9,.9),2:(0,0,.9,.9),3:(1,1,1.,1.)}
        self.assertEqual(preferred_indices(rows), [2,8])
        self.assertEqual(preferred_indices(dict(reversed(list(rows.items())))), [2,8])

    def test_invalid_and_empty(self):
        self.assertEqual(preferred_indices({}), [])
        with self.assertRaises(ValueError): preferred_indices({0:(0,.8,.9)})
        with self.assertRaises(ValueError): preferred_indices({0:(0,0,float("nan"),.9)})

    def test_rating_counts_multitag_question_once(self):
        rows=[{"quality_score":5,"cep_usage":{"correctness":True,"edit_visual_quality":True,"preserve_quality":True}}]
        self.assertEqual(RubricAggregator().rating(rows), (1,1,.5,.5))

    def test_rating_counts_distinct_questions(self):
        rows=[
            {"quality_score":5,"cep_usage":{"correctness":True,"edit_visual_quality":False,"preserve_quality":False}},
            {"quality_score":5,"cep_usage":{"correctness":False,"edit_visual_quality":True,"preserve_quality":False}},
            {"quality_score":8,"cep_usage":{"correctness":False,"edit_visual_quality":False,"preserve_quality":True}},
        ]
        self.assertEqual(RubricAggregator().rating(rows), (1,2,.5,.8))


if __name__ == "__main__":
    unittest.main()
