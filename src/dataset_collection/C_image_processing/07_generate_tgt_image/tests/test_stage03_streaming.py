import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
stage = importlib.import_module("src.03_judge_and_select_best")


class Stage03StreamingTest(unittest.TestCase):
    def test_main_streams_history_questions_and_pending_records(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output, questions = (root / name for name in
                                         ("input.jsonl", "output.jsonl", "questions.jsonl"))
            base = {
                "real_image_ref": "src.png",
                "image_in_taxonomy": {"in_taxonomy": True},
                "label": {"is_human_centric": True},
                "classify_info": {"in_taxonomy": True},
                "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
                "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
                "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
                "target_image_info": {"candidates": [{"image_id": "a", "image_path": "/a.png"}]},
            }
            rows = [{**base, "uid": "todo"}, {"uid": "filtered", "payload": "keep"}]
            source.write_text("".join(json.dumps(row) + "\n" for row in rows))
            questions.write_text(json.dumps({
                "uid": "todo", "question_generation_info": {"marker": "question"}
            }) + "\n")
            output.write_text(json.dumps({
                **rows[0], "select_edited_image_info": {
                    "status": "error", "marker": "previous"
                }
            }) + "\n")

            def judge(**kwargs):
                self.assertEqual(kwargs["uid"], "todo")
                self.assertEqual(kwargs["previous_info"]["marker"], "previous")
                self.assertEqual(kwargs["previous_info"]["question_generation_info"]["marker"], "question")
                return {"status": "accepted", "judged_candidates": [{"image_path": "/a.png"}],
                        "evaluation_config": {"E_threshold": 8.0, "P_threshold": 8.0}}, True, ""

            evaluator = SimpleNamespace(judge_and_select=Mock(side_effect=judge),
                                        counts={}, n_judge_calls=0)
            argv = ["stage03", "--input_file", str(source), "--output_file", str(output),
                    "--questions_file", str(questions), "--input_image_dir", directory,
                    "--auxiliary_root", directory, "--min_short_side", "512",
                    "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7",
                    "--workers", "1"]
            with patch.object(sys, "argv", argv), \
                    patch.object(stage, "SelectJudge", return_value=evaluator), \
                    patch.object(stage, "load_jsonl_file_uid2info_map", side_effect=AssertionError("bulk history")), \
                    patch.object(stage, "load_question_info_map", side_effect=AssertionError("bulk questions")):
                stage.main()
            saved = {row["uid"]: row for row in stage.iter_jsonl(output)}
            self.assertEqual(set(saved), {"todo", "filtered"})
            self.assertEqual(saved["filtered"], rows[1])
            self.assertEqual(saved["todo"]["select_edited_image_info"]["status"], "accepted")
            evaluator.judge_and_select.assert_called_once()
            self.assertFalse(list(root.glob("*.pending_*.jsonl")))


if __name__ == "__main__":
    unittest.main()
