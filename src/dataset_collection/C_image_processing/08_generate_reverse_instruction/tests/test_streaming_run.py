import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


module = importlib.import_module("src.01_judge_and_fix_reverse")


class StreamingRunTest(unittest.TestCase):
    def test_reuses_completed_rows_and_processes_remaining_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_file = root / "input.jsonl"
            output_file = root / "output.jsonl"
            records = [
                {"uid": "filtered", "real_image_ref": "f.jpg"},
                {"uid": "complete", "real_image_ref": "c.jpg"},
                {"uid": "pending", "real_image_ref": "p.jpg"},
            ]
            input_file.write_text("".join(json.dumps(r) + "\n" for r in records))
            output_file.write_text(json.dumps({
                **records[1], "reverse_info": {
                    "tgt_path": "target.jpg", "forward_instruction": "forward",
                    "summary": {"instruction": "old", "reverse_verdict": "pass"},
                },
            }) + "\n")

            def filter_record(items, *args, **kwargs):
                row = items[0]
                filtered = row["uid"] == "filtered"
                return ([] if filtered else items, items if filtered else [],
                        {"total": 1, "passed": int(not filtered)})

            argv = ["program", "--input_file", str(input_file),
                    "--input_image_dir", str(root), "--output_file", str(output_file),
                    "--min_short_side", "512", "--min_aesthetic_clip", "5.5",
                    "--min_aesthetic_portrait", "7", "--workers", "1"]
            with (patch.object(sys, "argv", argv),
                  patch.object(module, "filter_records", side_effect=filter_record),
                  patch.object(module, "get_best_qualified_target_image_path", return_value="target.jpg"),
                  patch.object(module, "get_revised_forward_instruction", return_value="forward"),
                  patch.object(module, "process_one_record", return_value={
                      "summary": {"instruction": "new", "reverse_verdict": "pass", "fix_attempts": 0}
                  }) as process):
                module.main()

            result = [json.loads(line) for line in output_file.read_text().splitlines()]
            self.assertEqual({r["uid"] for r in result}, {"filtered", "complete", "pending"})
            self.assertEqual(next(r for r in result if r["uid"] == "complete")["reverse_info"]["summary"]["instruction"], "old")
            self.assertEqual(next(r for r in result if r["uid"] == "pending")["reverse_info"]["summary"]["instruction"], "new")
            process.assert_called_once()


if __name__ == "__main__":
    unittest.main()
