import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
stage = importlib.import_module("src.01_generate_questions")


class Stage01StreamingTest(unittest.TestCase):
    def test_main_streams_history_input_and_pending_records(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.jsonl", root / "output.jsonl"
            base = {
                "real_image_ref": "src.png",
                "image_in_taxonomy": {"in_taxonomy": True},
                "label": {"is_human_centric": True},
                "classify_info": {"in_taxonomy": True},
                "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
                "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
                "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
            }
            records = [{**base, "uid": "complete"}, {**base, "uid": "todo"},
                       {"uid": "filtered", "payload": "keep"}]
            source.write_text("".join(json.dumps(row) + "\n" for row in records))
            output.write_text(json.dumps({
                **records[0], "question_generation_info": {
                    "status": "ready", "question_infos": [{"description": "old"}]
                }
            }) + "\n")

            def generate(uid, image_path, instruction, config):
                self.assertEqual(uid, "todo")
                return ({"status": "ready", "question_infos": [{"description": "new"}]}, True, "")

            argv = ["stage01", "--input_file", str(source), "--input_image_dir", directory,
                    "--output_file", str(output), "--min_short_side", "512",
                    "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7", "--workers", "1"]
            with patch.object(sys, "argv", argv), \
                    patch.object(stage, "generate_question_info", side_effect=generate), \
                    patch.object(stage, "load_jsonl_file_uid2info_map", side_effect=AssertionError("bulk history")):
                stage.main()
            saved = {row["uid"]: row for row in stage.iter_jsonl(output)}
            self.assertEqual(set(saved), {"complete", "todo", "filtered"})
            self.assertEqual(saved["complete"]["question_generation_info"]["question_infos"][0]["description"], "old")
            self.assertEqual(saved["todo"]["question_generation_info"]["question_infos"][0]["description"], "new")
            self.assertEqual(saved["filtered"], records[2])
            self.assertFalse(list(root.glob("*.pending_*.jsonl")))


if __name__ == "__main__":
    unittest.main()
