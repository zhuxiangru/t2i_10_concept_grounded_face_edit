import importlib
import ast
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "verifier_skill_refinement" / "sampling_and_filter"))
stage = importlib.import_module("src.03_judge_and_select_best")


class Stage03StreamingTest(unittest.TestCase):
    def test_cli_is_stage04_without_generation_options(self):
        def arguments(path):
            tree = ast.parse(path.read_text())
            return {node.args[0].value: ast.dump(ast.List(elts=node.args[1:] + [
                        ast.Tuple(elts=[ast.Constant(k.arg), k.value], ctx=ast.Load())
                        for k in node.keywords if k.arg != "help"], ctx=ast.Load()))
                    for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument"
                    and node.args and isinstance(node.args[0], ast.Constant)}
        source_dir = Path(stage.__file__).parent
        actual = arguments(Path(stage.__file__))
        expected = arguments(source_dir / "04_loop_generate_until_pass_new.py")
        for name in ("--gen_pool_dir", "--max_images", "--num_gen_per_round", "--models", "--gen_concurrency"):
            del expected[name]
        # The review copy restores Git defaults; compare the shared CLI contract
        # independently from stage-specific default threshold values.
        for name in ("--Q_threshold", "--C_threshold", "--E_threshold", "--P_threshold"):
            self.assertIn(name, actual)
            self.assertIn(name, expected)
            del actual[name]
            del expected[name]
        self.assertEqual(actual, expected)
        self.assertNotIn("--questions_file", actual)

    def test_filter_reads_missing_fields_without_inserting_null(self):
        record = {"uid": "missing", "image_in_taxonomy": {"in_taxonomy": True}}
        before = copy.deepcopy(record)
        passed, filtered, _ = stage.filter_records([record], 512, 5.5, 7, log_stats=False)
        self.assertEqual(passed, [])
        self.assertEqual(filtered, [before])
        self.assertEqual(record, before)

    def test_missing_or_invalid_body_check_is_filtered(self):
        for fields in ({}, {"image_in_taxonomy": None},
                       {"image_in_taxonomy": {}},
                       {"image_in_taxonomy": {"in_taxonomy": False}},
                       {"image_in_taxonomy": {"in_taxonomy": None}}):
            with self.subTest(fields=fields):
                record = {"uid": "filtered", "question_generation_info": None, **fields}
                passed, filtered, stats = stage.filter_records(
                    [record], 512, 5.5, 7, log_stats=False)
                self.assertEqual(passed, [])
                self.assertEqual(filtered, [record])
                self.assertEqual(stats["fail_body_visual_region"], 1)
                self.assertIsNone(record["question_generation_info"])

    def test_main_streams_filter_history_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.jsonl", root / "output.jsonl"
            config = {"Q_threshold": 5, "C_threshold": 6, "E_threshold": 6, "P_threshold": 6}
            selection = {"status": "accepted", "evaluation_config": config,
                         "selection_version": "max_gap_single_defect_e_band_p_v2",
                         "judged_candidates": [{"image_path": "/a.png"}]}
            base = {
                "real_image_ref": "src.png",
                "image_in_taxonomy": {"in_taxonomy": True},
                "label": {"is_human_centric": True},
                "classify_info": {"in_taxonomy": True},
                "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
                "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
                "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
                "target_image_info": {"candidates": [{"image_id": "a", "image_path": "/a.png"}]},
                "question_generation_info": {"marker": "question"},
            }
            rows = [{**base, "uid": "todo"}, {**base, "uid": "completed"},
                    {**base, "uid": "empty_candidates", "target_image_info": {"candidates": []}},
                    {"uid": "filtered", "payload": "keep",
                     "image_in_taxonomy": {"in_taxonomy": False},
                     "question_generation_info": None}]
            source.write_text("".join(json.dumps(row) + "\n" for row in rows))
            prior = {
                **rows[0], "select_edited_image_info": {
                    "status": "error", "marker": "previous"
                }
            }
            completed = {
                **rows[1], "question_generation_info": None,
                "marker": "official", "select_edited_image_info": selection,
            }
            output.write_text(json.dumps(completed) + "\n")
            Path(str(output) + ".resume.jsonl").write_text(
                json.dumps({**completed, "marker": "old"}) + "\n" + json.dumps(prior) + "\n")

            def judge(**kwargs):
                self.assertEqual(kwargs["uid"], "todo")
                self.assertEqual(kwargs["previous_info"]["marker"], "previous")
                self.assertEqual(kwargs["previous_info"]["question_generation_info"]["marker"], "question")
                self.assertEqual(kwargs["candidates"], base["target_image_info"]["candidates"])
                return dict(selection), True, ""

            evaluator = SimpleNamespace(judge_and_select=Mock(side_effect=judge),
                                        counts={}, n_judge_calls=0)
            argv = ["stage03", "--input_file", str(source), "--output_file", str(output),
                    "--input_image_dir", directory,
                    "--auxiliary_root", directory, "--min_short_side", "512",
                    "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7",
                    "--workers", "1"]
            with patch.object(sys, "argv", argv), \
                    patch.object(stage, "SelectJudge", return_value=evaluator), \
                    patch.object(stage, "load_jsonl_file_uid2info_map", side_effect=AssertionError("bulk history")):
                stage.main()
                evaluator.judge_and_select.assert_called_once()
                evaluator.judge_and_select.reset_mock()
                stage.main()
                evaluator.judge_and_select.assert_not_called()
            saved_rows = list(stage.iter_jsonl(output))
            self.assertEqual(len(saved_rows), len(rows))
            self.assertTrue(all(isinstance(row, dict) for row in saved_rows))
            saved = {row["uid"]: row for row in saved_rows}
            self.assertEqual(set(saved), {"todo", "filtered", "completed", "empty_candidates"})
            self.assertEqual(saved["completed"]["marker"], "official")
            self.assertIsNone(saved["completed"]["question_generation_info"])
            self.assertEqual(saved["empty_candidates"], rows[2])
            expected_filtered = dict(rows[3])
            self.assertEqual(saved["filtered"], expected_filtered)
            self.assertEqual(saved["todo"]["select_edited_image_info"]["status"], "accepted")
            self.assertEqual(saved["todo"]["question_generation_info"], base["question_generation_info"])
            self.assertFalse(Path(str(output) + ".resume.jsonl").exists())
            self.assertFalse(list(root.glob("*.pending_*.jsonl")))


if __name__ == "__main__":
    unittest.main()
