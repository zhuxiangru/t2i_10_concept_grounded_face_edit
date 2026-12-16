"""离线补齐历史 best；保留评分、合格选择和原文件备份。"""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE))
sys.path.insert(0, str(MODULE.parents[2] / "verifier_skill_refinement" / "sampling_and_filter"))
from src.candidate_evaluator_new import SelectJudge
from scripts.backfill_best import repair_file, backfill_best


def entry(score):
    return {"results": [{"quality_score": score, "cep_usage": {
        "correctness": True, "edit_visual_quality": True, "preserve_quality": True}}]}


class BackfillBestTests(unittest.TestCase):
    def test_unqualified_and_failed_candidates_keep_original_indices(self):
        info = {"best": [], "best_qualified": [], "selected": None, "status": "error",
                "results": [{"error": "API failed"}, entry(3), entry(5)]}
        before = copy.deepcopy(info)
        self.assertTrue(backfill_best(info))
        self.assertEqual(info, {**before, "best": [2]})
        self.assertFalse(backfill_best(info))
        self.assertFalse(backfill_best({"results": [{"error": "failed"}]}))

    def test_saved_q_threshold_is_used(self):
        # 所有保存门槛为4时两张均无缺口，再按 E/P 选择第一张。
        first, second = entry(5), entry(6)
        first["results"] += entry(10)["results"]
        second["results"] += entry(6)["results"]
        info = {"results": [first, second], "evaluation_config": {
            "Q_threshold": 4, "C_threshold": 4, "E_threshold": 4, "P_threshold": 4}}
        self.assertTrue(backfill_best(info))
        self.assertEqual(info["best"], [0])



    def test_preview_apply_backup_and_idempotence(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "data.jsonl"
            rows = [{"uid": "unchanged"}, {"uid": "repair", "select_edited_image_info": {
                "results": [entry(3), entry(5)], "best": [], "best_qualified": [],
                "selected": None, "best_tgt_path": None}}]
            original = (json.dumps(rows[0]) + "\n\n" + json.dumps(rows[1]) + "\n").encode()
            path.write_bytes(original)
            self.assertEqual(repair_file(path)["repaired"], 1)
            self.assertEqual(path.read_bytes(), original)
            stats = repair_file(path, apply=True)
            self.assertEqual(Path(stats["backup"]).read_bytes(), original)
            actual = [json.loads(line) for line in path.read_text().splitlines() if line]
            rows[1]["select_edited_image_info"]["best"] = [1]
            self.assertEqual(actual, rows)
            self.assertEqual(repair_file(path, apply=True)["repaired"], 0)
            self.assertEqual(len(list(Path(root).glob("*.best_backup_*"))), 1)

    def test_invalid_json_leaves_original_untouched(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "data.jsonl"
            original = (json.dumps({"select_edited_image_info": {"results": [entry(3)]}}) + "\nBROKEN").encode()
            path.write_bytes(original)
            with self.assertRaises(json.JSONDecodeError):
                repair_file(path, apply=True)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(root).glob("*.best_*")), [])


if __name__ == "__main__":
    unittest.main()
