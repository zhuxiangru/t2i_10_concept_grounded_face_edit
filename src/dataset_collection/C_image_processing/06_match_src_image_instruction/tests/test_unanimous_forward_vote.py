"""Offline checks for forward review voting and checkpoint reuse."""
import importlib
import unittest
from unittest.mock import patch


stage = importlib.import_module("src.04_judge_and_fix_forward")
MODELS = ["model-a", "model-b", "model-c"]
CATEGORIES = [{"category": "face_editing", "subcategory": "hair"}]


def vote(grounded=True):
    return {"verdict": "pass" if grounded else "fail", "grounding": [{
        "present": True, "grounded": grounded, "workable": True,
        "looked_for": "hair", "note": "", "where": "", "how_big": "",
    }]}


def saved_result(votes):
    return {"forward_info": {
        "summary": {"instruction": "edit hair", "forward_verdict": "pass"},
        "judge_info": {"grounding": [{}], "model_votes": [
            {"model": model, **result} for model, result in zip(MODELS, votes)
        ]},
    }}


class MajorityForwardVoteTest(unittest.TestCase):
    def test_two_of_three_passes_and_one_of_three_fails(self):
        for votes, verdict in [([vote(), vote(), vote(False)], "pass"),
                               ([vote(), vote(False), vote(False)], "fail")]:
            with self.subTest(verdict=verdict):
                with patch.object(stage, "judge_single_model", side_effect=votes):
                    result = stage.judge_forward_with_ensemble(
                        ["edit hair"], CATEGORIES, "unused.jpg", MODELS)
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["grounding"][0]["grounded"], verdict == "pass")
                self.assertEqual(result["grounding"][0]["vote_distribution"]["grounded"],
                                 "2/3" if verdict == "pass" else "1/3")

    def test_existing_final_result_is_reused(self):
        unanimous = saved_result([vote(), vote(), vote()])
        mixed = saved_result([vote(), vote(), vote(False)])
        missing_votes = {"forward_info": {
            "summary": {"instruction": "edit hair", "forward_verdict": "pass"},
            "judge_info": {},
        }}
        self.assertTrue(stage.has_complete_field(unanimous))
        self.assertTrue(stage.has_complete_field(mixed))
        self.assertTrue(stage.has_complete_field(missing_votes))
        inputs = [{"uid": "all"}, {"uid": "mixed"}]
        completed = {"all": {"uid": "all", **unanimous},
                     "mixed": {"uid": "mixed", **mixed}}
        done, todo = stage.split_has_complete_and_todo(inputs, completed)
        self.assertEqual([row["uid"] for row in done], ["all", "mixed"])
        self.assertEqual(todo, [])

    def test_failed_result_is_reprocessed(self):
        failed = saved_result([vote(False), vote(False), vote()])
        failed["forward_info"]["summary"]["forward_verdict"] = "fail"
        source = {"uid": "failed"}
        done, todo = stage.split_has_complete_and_todo(
            [source], {"failed": {"uid": "failed", **failed}})
        self.assertFalse(stage.has_complete_field(failed))
        self.assertEqual(done, [])
        self.assertEqual(todo, [source])


if __name__ == "__main__":
    unittest.main()
