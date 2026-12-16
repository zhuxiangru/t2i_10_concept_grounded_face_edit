import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "shard_stage03.py"
SPEC = importlib.util.spec_from_file_location("shard_stage03", MODULE_PATH)
shard_stage03 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(shard_stage03)


def record(uid, status=None, filtered=False):
    value = {
        "uid": uid,
        "image_in_taxonomy": {"in_taxonomy": not filtered},
        "label": {"is_human_centric": True},
        "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
        "classify_info": {"in_taxonomy": True},
        "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
        "forward_info": {"summary": {"forward_verdict": "pass"}},
        "target_image_info": {"candidates": [{"image_path": f"/tmp/{uid}.jpg"}]},
    }
    if status:
        value["select_edited_image_info"] = {
            "status": status,
            "selection_version": "max_gap_single_defect_e_band_p_v2",
            "evaluation_config": {"Q_threshold": 5.0, "C_threshold": 6.0, "E_threshold": 6.0, "P_threshold": 6.0},
            "judged_candidates": [{"image_path": f"/tmp/{uid}.jpg"}],
        }
    return value


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as stream:
        for value in records:
            stream.write(json.dumps(value) + "\n")


def prepare_args(tmp_path):
    return type("Args", (), {
        "input_file": str(tmp_path / "input.jsonl"),
        "questions_file": str(tmp_path / "questions.jsonl"),
        "output_file": str(tmp_path / "output.jsonl"),
        "work_root": str(tmp_path / "work"),
        "shard_size": 2,
        "Q_threshold": 5.0,
        "C_threshold": 6.0,
        "E_threshold": 6.0,
        "P_threshold": 6.0,
        "min_short_side": 512,
        "min_aesthetic_clip": 5.5,
        "min_aesthetic_portrait": 7,
    })()


class ShardStage03Test(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_prepare_threshold_defaults_match_selection_policy(self):
        args = shard_stage03.build_parser().parse_args([
            "prepare", "--input-file", "in.jsonl", "--questions-file", "questions.jsonl",
            "--output-file", "out.jsonl", "--work-root", "work",
            "--min-short-side", "512", "--min-aesthetic-clip", "5.5",
            "--min-aesthetic-portrait", "7",
        ])
        self.assertEqual(
            (args.Q_threshold, args.C_threshold, args.E_threshold, args.P_threshold),
            (5.0, 6.0, 6.0, 6.0),
        )

    def test_prepare_only_shards_incomplete_records(self):
        write_jsonl(self.tmp_path / "input.jsonl", [record("done"), record("error"), record("missing")])
        write_jsonl(self.tmp_path / "questions.jsonl", [{"uid": uid} for uid in ("done", "error", "missing")])
        write_jsonl(self.tmp_path / "output.jsonl", [record("done", "accepted"), record("error", "error")])

        args = prepare_args(self.tmp_path)
        shard_stage03.prepare(args)

        manifest = json.loads((self.tmp_path / "work" / "manifest.json").read_text())
        self.assertEqual(manifest["complete_count"], 1)
        self.assertEqual(manifest["todo_count"], 2)
        self.assertEqual(manifest["shard_count"], 1)
        shard_input = [
            row[2]["uid"]
            for row in shard_stage03.iter_jsonl_with_raw(
                self.tmp_path / "work" / "shard_0000" / "input.jsonl"
            )
        ]
        self.assertEqual(shard_input, ["error", "missing"])

    def test_filtered_records_bypass_model_shards_and_merge(self):
        write_jsonl(self.tmp_path / "input.jsonl", [record("done"), record("filtered", filtered=True)])
        write_jsonl(self.tmp_path / "questions.jsonl", [{"uid": "done"}, {"uid": "filtered"}])
        write_jsonl(self.tmp_path / "output.jsonl", [])
        args = prepare_args(self.tmp_path)
        shard_stage03.prepare(args)
        shard = self.tmp_path / "work" / "shard_0000"
        write_jsonl(shard / "results.jsonl", [record("done", "accepted")])

        shard_stage03.verify_shard(args.work_root, 0)
        passthrough = [
            row[2]["uid"]
            for row in shard_stage03.iter_jsonl_with_raw(self.tmp_path / "work" / "passthrough.jsonl")
        ]
        self.assertEqual(passthrough, ["filtered"])

        shard_stage03.merge(type("Args", (), {"work_root": args.work_root})())
        merged = [row[2]["uid"] for row in shard_stage03.iter_jsonl_with_raw(self.tmp_path / "output.jsonl")]

        self.assertTrue((shard / "complete.ok").is_file())
        self.assertEqual(merged, ["filtered", "done"])

    def test_merge_overlays_existing_and_appends_missing(self):
        write_jsonl(self.tmp_path / "input.jsonl", [record("retry"), record("new")])
        write_jsonl(self.tmp_path / "questions.jsonl", [{"uid": "retry"}, {"uid": "new"}])
        write_jsonl(self.tmp_path / "output.jsonl", [record("retry", "error"), record("keep", "accepted")])
        args = prepare_args(self.tmp_path)
        shard_stage03.prepare(args)
        shard = self.tmp_path / "work" / "shard_0000"
        write_jsonl(shard / "results.jsonl", [record("retry", "accepted"), record("new", "exhausted")])

        shard_stage03.merge(type("Args", (), {"work_root": args.work_root})())

        merged = [row[2] for row in shard_stage03.iter_jsonl_with_raw(self.tmp_path / "output.jsonl")]
        self.assertEqual([item["uid"] for item in merged], ["retry", "keep", "new"])
        self.assertEqual(merged[0]["select_edited_image_info"]["status"], "accepted")


if __name__ == "__main__":
    unittest.main()
