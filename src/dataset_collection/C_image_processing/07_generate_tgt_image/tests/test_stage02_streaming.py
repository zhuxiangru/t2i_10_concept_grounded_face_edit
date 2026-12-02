import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
stage = importlib.import_module("src.02_collect_and_generate_candidates")


class Stage02StreamingTest(unittest.TestCase):
    def test_streams_uid_history_and_passes_pool_info_to_generator(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.jsonl", root / "output.jsonl"
            base = {
                "image_in_taxonomy": {"in_taxonomy": True},
                "label": {"is_human_centric": True},
                "classify_info": {"in_taxonomy": True},
                "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
                "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
                "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
            }
            cache_entry = {"status": "found", "pool_path": "/shared/cache/image.png"}
            rows = [
                {**base, "uid": f"todo-{i}", "real_image_ref": f"src-{i}.png",
                 "reuse_info": {"pools": {"edited_ref": cache_entry}}}
                for i in range(2)
            ]
            rows.append({**base, "uid": "complete", "real_image_ref": "complete.png"})
            rows.append({"uid": "filtered", "payload": "keep"})
            source.write_text("".join(json.dumps(row) + "\n" for row in rows))
            complete = {"uid": "complete", "target_image_info": {
                "candidates": [{"image_id": "gen1", "image_path": "/old.png"}]}}
            output.write_text(json.dumps(complete) + "\n")

            class FakeEditor:
                instances = []

                def __init__(self, *args):
                    self.counts = {}
                    self.n_gen_calls = 0
                    self.seen_pools = []
                    self.instances.append(self)

                def process_one_record(self, uid, image_path, instruction, pools):
                    self.seen_pools.append((uid, pools))
                    return {"candidates": [{"image_id": "gen1", "image_path": f"/{uid}.png"}]}

            argv = ["stage02", "--input_file", str(source), "--input_image_dir", directory,
                    "--output_image_dir", directory, "--output_file", str(output),
                    "--num_gen", "1", "--models", "test-model", "--min_short_side", "512",
                    "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7", "--workers", "1"]
            with patch.object(sys, "argv", argv), \
                    patch.object(stage, "EditTargetImageGenerator", FakeEditor), \
                    patch.object(stage, "load_jsonl_file_uid2info_map", side_effect=AssertionError("bulk history")):
                stage.main()
            saved = {row["uid"]: row for row in stage.iter_jsonl(output)}
            self.assertEqual(set(saved), {"todo-0", "todo-1", "complete", "filtered"})
            self.assertEqual(saved["filtered"], rows[-1])
            self.assertEqual(saved["complete"]["target_image_info"], complete["target_image_info"])
            self.assertEqual(FakeEditor.instances[0].seen_pools, [
                ("todo-0", {"edited_ref": cache_entry}),
                ("todo-1", {"edited_ref": cache_entry}),
            ])
            self.assertEqual(saved["todo-0"]["reuse_info"]["pools"], {"edited_ref": cache_entry})
            self.assertEqual(saved["todo-1"]["reuse_info"]["pools"], {"edited_ref": cache_entry})
            self.assertFalse(list(root.glob("*.pending_*.jsonl")))


if __name__ == "__main__":
    unittest.main()
