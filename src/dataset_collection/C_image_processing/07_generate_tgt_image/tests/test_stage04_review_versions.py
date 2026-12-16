"""Offline selection-policy and authoritative-history regression checks."""
import copy
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[2] / "verifier_skill_refinement/sampling_and_filter"))
loop = importlib.import_module("src.04_loop_generate_until_pass_new")
evaluator = importlib.import_module("src.candidate_evaluator_new")


def record(scores):
    candidates = [{"image_id": str(i), "image_path": f"/saved/{i}.png"} for i in range(len(scores))]
    entries = [{"image_paths": {"target": c["image_path"]}, "results": [
        {"quality_score": score, "cep_usage": {"correctness": True,
         "edit_visual_quality": True, "preserve_quality": True}} for score in values]}
        for c, values in zip(candidates, scores)]
    return {"uid": "u", "image_in_taxonomy": {"in_taxonomy": True},
        "target_image_info": {"candidates": candidates},
        "loop_edited_image_info": {"final_status": "accepted", "image_limit": len(scores)},
        "select_edited_image_info": {"status": "accepted", "results": entries,
        "judged_candidates": candidates, "best": [0], "best_qualified": [0],
        "selected": candidates[0], "evaluation_config": {"E_threshold": 8, "P_threshold": 8}}}


class ReviewVersionTests(unittest.TestCase):
    def test_stage03_input_is_selected_when_no_stage04_history_exists(self):
        incoming = record([[5, 5], [5, 6]])
        incoming.pop("loop_edited_image_info")
        before = copy.deepcopy(incoming)
        complete, pending = loop.split_has_complete_and_todo(
            [incoming], {}, Q_threshold=5, C_threshold=6, E_threshold=6, P_threshold=6)
        self.assertFalse(complete)
        self.assertEqual(pending[0]["select_edited_image_info"]["best_qualified"], [1])
        self.assertEqual(incoming, before)

    def test_saved_result_order_controls_selected_identity(self):
        saved = record([[5, 5], [6, 6]])
        info = saved["select_edited_image_info"]
        info["results"].reverse()
        result, complete = evaluator.select_existing_results(
            info, saved["target_image_info"]["candidates"],
            dict(Q_threshold=5, C_threshold=6, E_threshold=6, P_threshold=6))
        self.assertTrue(complete)
        self.assertEqual(result["best_qualified"], [0])
        self.assertEqual(result["selected"]["image_path"], "/saved/1.png")

    def split(self, saved, **overrides):
        config = dict(Q_threshold=5, C_threshold=6, E_threshold=6, P_threshold=6)
        config.update(overrides)
        with patch.object(evaluator, "run_one_sample", side_effect=AssertionError("model called")):
            return loop.split_has_complete_and_todo(
                [{"uid": "u", "select_edited_image_info": {"results": []}}],
                {"u": saved}, max_images=10, **config)

    def test_selection_updates_without_overwriting_answers_or_using_stage03(self):
        saved = record([[5, 5], [5, 6]])
        before = copy.deepcopy(saved)
        complete, pending = self.split(saved)
        self.assertEqual(pending, [])
        info = complete[0]["select_edited_image_info"]
        self.assertEqual(info["best_qualified"], [1])
        self.assertEqual(info["selected"]["image_path"], "/saved/1.png")
        self.assertEqual(info["results"], before["select_edited_image_info"]["results"])
        self.assertEqual(saved, before)
        self.assertEqual(info["selection_thresholds"]["E_threshold"], 6)

    def test_stricter_policy_returns_saved_record_for_continuation(self):
        saved = record([[6, 6]])
        complete, pending = self.split(saved, E_threshold=8)
        self.assertEqual(complete, [])
        self.assertEqual(pending[0]["target_image_info"], saved["target_image_info"])
        info = pending[0]["select_edited_image_info"]
        self.assertEqual(info["best"], [0])
        self.assertEqual(info["best_qualified"], [])
        self.assertIsNone(info["selected"])
        self.assertEqual(pending[0]["loop_edited_image_info"]["final_status"], "exhausted")

    def test_relaxed_policy_accepts_previously_exhausted_and_removes_drop(self):
        saved = record([[5, 6]])
        saved["loop_edited_image_info"]["final_status"] = "exhausted"
        saved["select_edited_image_info"]["status"] = "exhausted"
        saved["pipeline_drop"] = {"reason": "no_qualified_target_after_max_images"}
        complete, pending = self.split(saved)
        self.assertFalse(pending)
        self.assertEqual(complete[0]["loop_edited_image_info"]["final_status"], "accepted")
        self.assertNotIn("pipeline_drop", complete[0])

    def test_incomplete_or_failed_evaluation_is_not_declared_complete(self):
        for change in ("missing", "error"):
            saved = record([[6], [6]])
            if change == "missing":
                saved["select_edited_image_info"]["results"].pop()
            else:
                saved["select_edited_image_info"]["status"] = "error"
                saved["select_edited_image_info"]["error"] = "timeout"
            complete, pending = self.split(saved)
            self.assertFalse(complete)
            self.assertEqual(len(pending), 1)

    def test_checkpoint_identity_ignores_only_selection_thresholds(self):
        config = dict(Q_threshold=5, C_threshold=6, E_threshold=6, P_threshold=6, judge_engine="a")
        key = evaluator._candidate_evaluation_key
        original = key("u", "edit", "/src", [{"q": "one"}], config)
        self.assertEqual(original, key("u", "edit", "/src", [{"q": "one"}], {**config, "E_threshold": 8}))
        self.assertNotEqual(original, key("u", "edit", "/src", [{"q": "one"}], {**config, "judge_engine": "b"}))
        self.assertNotEqual(original, key("u", "edit", "/src", [{"q": "two"}], config))


if __name__ == "__main__":
    unittest.main()
