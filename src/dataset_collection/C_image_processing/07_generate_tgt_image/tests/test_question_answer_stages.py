"""离线回归：不调用模型，不读写真实数据集或图片池。"""
import ast
import importlib
import json
import sys
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "verifier_skill_refinement" / "sampling_and_filter"))
questions = importlib.import_module("src.01_generate_questions")
answers = importlib.import_module("src.03_judge_and_select_best")
evaluator = importlib.import_module("src.candidate_evaluator_new")
QUESTION_FIELD = "question_generation_info"


class SplitStagesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.args = SimpleNamespace(
            input_file=str(root / "input.jsonl"), output_file=str(root / "questions.jsonl"),
            input_image_dir=str(root), image_key="real_image_ref", output_scan_root=None,
            question_engine="question", question_review_engine="question-review",
            max_question_revisions=3, workers=1, min_short_side=512,
            min_aesthetic_clip=5.5, min_aesthetic_portrait=7,
            judge_engine="answer", answer_review_engine="answer-review", max_answer_revisions=3,
            Q_threshold=6, C_threshold=7, E_threshold=7, P_threshold=7,
            photo_format="jpeg", jpeg_quality=90,
            auxiliary_root=str(root / "auxiliary"),
        )
        self.record = {
            "uid": "sample", "real_image_ref": "source.jpg",
            "label": {"is_human_centric": True},
            "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
            "classify_info": {"in_taxonomy": True},
            "image_in_taxonomy": {"in_taxonomy": True},
            "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
            "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
        }
        self.src = str(root / "source.jpg")
        self.question_config = {
            "question_generate_engine": self.args.question_engine,
            "question_review_engine": self.args.question_review_engine,
            "max_question_revisions": self.args.max_question_revisions,
        }
        self.info = {
            "uid": "sample", "status": "ready", "instruction": "Smile", "src_path": self.src,
            "question_infos": [{"description": "Is the person smiling?"}],
            "question_review": {"passed": True, "reason": ""},
            "question_config": self.question_config, "interactions": [],
        }
        self.candidates = [{"image_id": "gen1", "image_path": "/not-needed-for-mock/target.png"}]
        self.write_input([self.record])

    def write_input(self, records):
        Path(self.args.input_file).write_text("".join(json.dumps(r) + "\n" for r in records))

    def run_questions(self):
        argv = ["questions"]
        for name in ("input_file", "input_image_dir", "image_key", "output_file", "output_scan_root",
                     "question_engine", "question_review_engine", "max_question_revisions",
                     "min_short_side", "min_aesthetic_clip", "min_aesthetic_portrait", "workers"):
            value = getattr(self.args, name)
            if value is not None:
                argv.extend(["--" + name, str(value)])
        with patch.object(sys, "argv", argv):
            try:
                questions.main()
            except SystemExit as exc:
                return exc.code
        return 0

    def test_questions_without_any_target_then_resume(self):
        with patch.object(questions, "generate_question_info", return_value=(self.info, True, "")) as generate:
            self.assertEqual(self.run_questions(), 0)
            generate.assert_called_once_with("sample", self.src, "Smile", self.question_config)
        saved = answers.load_jsonl_records(self.args.output_file)
        self.assertEqual(saved[0][QUESTION_FIELD], self.info)
        self.assertNotIn("target_image_info", saved[0])
        with patch.object(questions, "generate_question_info", side_effect=AssertionError("regenerated")):
            self.assertEqual(self.run_questions(), 0)
        self.assertEqual(len(answers.load_jsonl_records(self.args.output_file)), 1)

    def test_question_stage_uses_judge_one_pair_generate_questions(self):
        Path(self.src).touch()
        generated_questions = self.info["question_infos"]
        with patch.object(questions, "JudgeOnePair") as judge_class:
            judge_class.return_value.generate_questions.return_value = (generated_questions, True, "")
            result, passed, reason = questions.generate_question_info(
                "sample", self.src, "Smile", self.question_config)
        self.assertTrue(passed)
        self.assertEqual(reason, "")
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["question_infos"], generated_questions)
        judge_class.assert_called_once()
        self.assertEqual(judge_class.call_args.kwargs["question_engine"], "question")
        self.assertEqual(judge_class.call_args.kwargs["question_review_engine"], "question-review")
        self.assertEqual(judge_class.call_args.kwargs["max_question_revisions"], 3)
        judge_class.return_value.generate_questions.assert_called_once_with("Smile", self.src)

    def test_questions_ignore_even_malformed_target_metadata(self):
        self.record["target_image_info"] = "unused"
        self.write_input([self.record])
        with patch.object(questions, "generate_question_info", return_value=(self.info, True, "")):
            self.assertEqual(self.run_questions(), 0)

    def test_interrupted_question_stage_keeps_completed_questions(self):
        second = {**self.record, "uid": "second"}
        self.write_input([self.record, second])
        with patch.object(questions, "generate_question_info", side_effect=[(self.info, True, ""), KeyboardInterrupt("interrupted")]), patch.object(questions, "as_completed", side_effect=lambda futures: iter(futures)):
            with self.assertRaisesRegex(KeyboardInterrupt, "interrupted"):
                self.run_questions()
        self.assertEqual(answers.load_jsonl_records(self.args.output_file)[0][QUESTION_FIELD], self.info)
        with patch.object(questions, "generate_question_info", return_value=({**self.info, "uid": "second"}, True, "")) as generate:
            self.assertEqual(self.run_questions(), 0)
            generate.assert_called_once_with("second", self.src, "Smile", self.question_config)
        self.assertEqual(len(answers.load_jsonl_records(self.args.output_file)), 2)

    def test_failed_questions_are_retried(self):
        failed = {**self.info, "status": "error", "question_review": {"passed": False}}
        with patch.object(questions, "generate_question_info", return_value=(failed, False, "review failed")):
            self.assertEqual(self.run_questions(), 1)
        with patch.object(questions, "generate_question_info", return_value=(self.info, True, "")) as generate:
            self.assertEqual(self.run_questions(), 0)
            generate.assert_called_once()

    def test_question_generation_completion_uses_only_status_and_questions(self):
        question_info = {
            **self.info,
            "question_config": {"question_generate_engine": "changed"},
            "question_review": {"passed": False},
            "instruction": "different instruction",
            "src_path": "/different/source.jpg",
        }
        self.assertTrue(questions.has_complete_field({QUESTION_FIELD: question_info}))
        self.assertFalse(questions.has_complete_field({QUESTION_FIELD: {**question_info, "status": "error"}}))
        self.assertFalse(questions.has_complete_field({QUESTION_FIELD: {**question_info, "question_infos": []}}))
        complete, todo = questions.split_has_complete_and_todo(
            [self.record], {"sample": {**self.record, QUESTION_FIELD: question_info}}, self.args)
        self.assertEqual(len(complete), 1)
        self.assertEqual(todo, [])
        self.args.question_engine = "new-engine"
        complete, todo = questions.split_has_complete_and_todo(
            [self.record],
            {"sample": {**self.record, QUESTION_FIELD: question_info}},
            self.args,
        )
        self.assertEqual(len(complete), 1)
        self.assertEqual(todo, [])

    def test_question_generation_invalid_inputs_return_failed_result(self):
        result, passed, reason = questions.generate_question_info(
            "sample", self.src, "", self.question_config)
        self.assertFalse(passed)
        self.assertTrue(reason)
        self.assertEqual(result["status"], "error")

        Path(self.src).touch()
        with patch.object(questions, "JudgeOnePair") as judge_class:
            judge_class.return_value.generate_questions.return_value = ([], True, "")
            result, passed, reason = questions.generate_question_info(
                "sample", self.src, "Smile", self.question_config)
        self.assertFalse(passed)
        self.assertTrue(reason)
        self.assertEqual(result["status"], "error")

        result, passed, reason = questions.generate_question_info(
            "sample", str(Path(self.temp.name) / "missing.jpg"), "Smile", self.question_config)
        self.assertFalse(passed)
        self.assertTrue(reason)
        self.assertEqual(result["status"], "error")

    def test_answer_stage_cannot_generate_missing_or_failed_questions(self):
        with patch.object(evaluator, "run_one_sample") as evaluate:
            judge = evaluator.SelectJudge(self.args)
            for previous in (None, {**self.info, "question_review": {"passed": False}}):
                result, passed, reason = judge.judge_and_select("sample", self.src, "Smile", self.candidates, previous)
                self.assertFalse(passed)
                self.assertEqual(result["status"], "error")
                self.assertIn("01_generate_questions", reason)
            evaluate.assert_not_called()

    def test_answer_reuses_successful_results_and_retries_failed_answers(self):
        success = {"image_paths": {"target": "old.png"}, "results": [{"answer": True}], "score": {}}
        failure = {"image_paths": {"target": "bad.png"}, "results": [], "score": None, "error": "timeout"}
        previous = {**self.info, "results": [success, failure]}
        response = {"question_infos": self.info["question_infos"], "question_review": None,
                    "results": [failure], "interactions": [], "best_qualified": []}
        with patch.object(evaluator, "run_one_sample", return_value=(response, False, "timeout")) as evaluate:
            result, passed, _ = evaluator.SelectJudge(self.args).judge_and_select(
                "sample", self.src, "Smile", self.candidates, previous)
            self.assertFalse(passed)
            self.assertEqual(evaluate.call_args.kwargs["existing_question_infos"], self.info["question_infos"])
            self.assertEqual(evaluate.call_args.kwargs["existing_results"], [success])
            self.assertEqual(evaluate.call_args.kwargs["auxiliary_tools"], [
                "chroma_change", "overlay_brightness", "canny_overlay",
                "overlay_color", "diff_heatmap", "canny_black",
            ])
            self.assertEqual(result["question_review"], self.info["question_review"])

    def test_candidate_checkpoint_saves_each_completed_candidate_and_resumes(self):
        checkpoint_path = str(Path(self.temp.name) / "candidate_checkpoint.jsonl")
        checkpoint = evaluator.CandidateCheckpoint(checkpoint_path)
        candidates = [
            {"image_id": "gen1", "image_path": "/fake/gen1.png"},
            {"image_id": "gen2", "image_path": "/fake/gen2.png"},
        ]
        calls = []
        attempts = {"gen2": 0}

        def evaluate(**kwargs):
            targets = kwargs["sample"]["tgt_paths"]
            self.assertEqual(kwargs["auxiliary_tools"], [
                "chroma_change", "overlay_brightness", "canny_overlay",
                "overlay_color", "diff_heatmap", "canny_black",
            ])
            calls.append(list(targets))
            if len(targets) == 1 and targets[0].endswith("gen2.png"):
                attempts["gen2"] += 1
                if attempts["gen2"] == 1:
                    raise RuntimeError("temporary failure")
            entries = kwargs.get("existing_results")
            if entries is None:
                entries = [{
                    "image_paths": {"target": targets[0]},
                    "results": [
                        {"quality_score": 8, "cep_usage": {"correctness": False,
                            "edit_visual_quality": True, "preserve_quality": False}},
                        {"quality_score": 8, "cep_usage": {"correctness": False,
                            "edit_visual_quality": False, "preserve_quality": True}},
                    ],
                    "score": {"Q": True, "C": True},
                    "rating": ((0, 0), 0, 0.9, 0.9),
                }]
            return ({
                "question_infos": self.info["question_infos"],
                "question_review": None,
                "results": entries,
                "interactions": [],
                "best_qualified": list(range(len(entries))),
            }, True, "")

        with patch.object(evaluator, "run_one_sample", side_effect=evaluate):
            first, passed, _ = evaluator.SelectJudge(self.args).judge_and_select(
                "sample", self.src, "Smile", candidates, self.info,
                checkpoint=checkpoint)
            self.assertFalse(passed)
            self.assertEqual(first["status"], "error")
            self.assertEqual(len(checkpoint.entries), 1)
            self.assertTrue(checkpoint.get("sample", next(iter(checkpoint.entries))[1],
                                           "/fake/gen1.png")["image_path"].endswith("gen1.png"))

            # Simulate restart before the per-sample result reached the main JSONL.
            calls.clear()
            second, passed, reason = evaluator.SelectJudge(self.args).judge_and_select(
                "sample", self.src, "Smile", candidates, self.info,
                checkpoint=evaluator.CandidateCheckpoint(checkpoint_path))

        self.assertTrue(passed, reason)
        self.assertEqual(second["status"], "accepted")
        self.assertEqual(calls[0], [candidates[1]["image_path"]])
        self.assertEqual(calls[1], [candidate["image_path"] for candidate in candidates])
        self.assertEqual(len(evaluator.CandidateCheckpoint(checkpoint_path).entries), 2)

    def test_changed_questions_drop_old_answers(self):
        changed_question_info = {
            **self.info,
            "question_infos": [{"description": "New question"}],
        }
        previous = {
            **self.info,
            "results": [{"old": True}],
            QUESTION_FIELD: changed_question_info,
        }
        response = {
            "question_infos": changed_question_info["question_infos"],
            "question_review": changed_question_info["question_review"],
            "results": [], "interactions": [], "best_qualified": [],
        }
        with patch.object(evaluator, "run_one_sample", return_value=(response, True, "")) as evaluate:
            evaluator.SelectJudge(self.args).judge_and_select(
                "sample", self.src, "Smile", self.candidates, previous)
        self.assertIsNone(evaluate.call_args.kwargs["existing_results"])
        self.assertEqual(evaluate.call_args.kwargs["existing_question_infos"], changed_question_info["question_infos"])

    def test_single_candidate_saved_config_allows_resume(self):
        response = {"results": [{"score": {"Q": False}}],
                    "interactions": [], "best_qualified": []}
        with patch.object(evaluator, "run_one_sample", return_value=(response, True, "")):
            result, passed, _ = evaluator.SelectJudge(self.args).judge_and_select(
                "sample", self.src, "Smile", self.candidates, self.info)
        self.assertTrue(passed)
        self.assertTrue(answers.has_complete_field(
            {"select_edited_image_info": result}, self.candidates,
            E_threshold=7.0, P_threshold=7.0))

    def test_checkpoint_cleanup_streams_and_preserves_unfinished_rows(self):
        path = Path(self.temp.name) / "checkpoint.jsonl"
        checkpoint = evaluator.CandidateCheckpoint(path)
        # 先创建对象再写历史文件，单独测量清理阶段新增的内存。
        row = json.dumps({"uid": "keep", "payload": "x" * 65536}) + "\n"
        with path.open("w") as stream:
            stream.write('{"uid":"done"}\n')
            for _ in range(160):
                stream.write(row)
            stream.write('{"uid":')  # 模拟中断留下的坏尾行
        tracemalloc.start()
        try:
            checkpoint.remove_uids({"done"})
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 2 * 1024 * 1024)
        with path.open() as stream:
            count = 0
            for line in stream:
                self.assertEqual(line, row)
                count += 1
        self.assertEqual(count, 160)

    def test_checkpoint_indexes_large_rows_without_retaining_payloads(self):
        path = Path(self.temp.name) / "checkpoint_large.jsonl"
        with path.open("w") as stream:
            for i in range(160):
                stream.write(json.dumps({"uid": str(i), "evaluation_key": "config",
                                         "image_path": f"/{i}.png", "payload": "x" * 65536}) + "\n")
        tracemalloc.start()
        try:
            checkpoint = evaluator.CandidateCheckpoint(path)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 2 * 1024 * 1024)
        self.assertEqual(checkpoint.get("159", "config", "/159.png")["payload"], "x" * 65536)

    def test_checkpoint_append_after_partial_last_line(self):
        path = Path(self.temp.name) / "checkpoint_partial.jsonl"
        path.write_bytes(b'{"uid":')
        checkpoint = evaluator.CandidateCheckpoint(path)
        checkpoint.record("sample", "config", {"image_id": "gen1", "image_path": "/gen1.png"},
                          {"score": 8}, [])
        self.assertEqual(checkpoint.get("sample", "config", "/gen1.png")["result"], {"score": 8})
        self.assertEqual(len(evaluator.CandidateCheckpoint(path).entries), 1)

    def test_checkpoint_cleanup_failure_keeps_original(self):
        path = Path(self.temp.name) / "checkpoint.jsonl"
        checkpoint = evaluator.CandidateCheckpoint(path)
        original = '{"uid":"done"}\n{"uid":"keep"}\n'
        path.write_text(original)
        with patch.object(evaluator.os, "fsync", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                checkpoint.remove_uids({"done"})
        self.assertEqual(path.read_text(), original)

    def test_answer_completion_retries_errors_but_skips_normal_failures(self):
        for status in ("accepted", "exhausted"):
            record = {"select_edited_image_info": {
                **self.info, "status": status, "judged_candidates": self.candidates}}
            self.assertTrue(answers.has_complete_field(record, self.candidates))
            self.assertFalse(answers.has_complete_field(record, self.candidates + [
                {"image_id": "gen2", "image_path": "/not-needed-for-mock/new.png"}]))
        record["select_edited_image_info"]["status"] = "error"
        self.assertFalse(answers.has_complete_field(record, self.candidates))
        record["select_edited_image_info"].update(
            status="accepted", evaluation_config={"E_threshold": 7.0, "P_threshold": 7.0})
        self.assertFalse(answers.has_complete_field(
            record, self.candidates, E_threshold=8.0, P_threshold=7.0))

    def test_answer_main_preserves_question_file_on_failure(self):
        record = {**self.record, "target_image_info": {"candidates": self.candidates}, QUESTION_FIELD: self.info}
        self.write_input([record])
        Path(self.args.output_file).write_text(json.dumps({**self.record, QUESTION_FIELD: self.info}) + "\n")
        before = Path(self.args.output_file).read_bytes()
        answer_output = str(Path(self.temp.name) / "answers.jsonl")
        argv = ["answers", "--input_file", self.args.input_file,
                "--input_image_dir", self.args.input_image_dir, "--output_file", answer_output,
                "--auxiliary_root", self.args.auxiliary_root, "--min_short_side", "512",
                "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7", "--workers", "1"]
        with patch.object(sys, "argv", argv), patch.object(evaluator, "run_one_sample", side_effect=RuntimeError("answer failed")):
            answers.main()
        self.assertEqual(Path(self.args.output_file).read_bytes(), before)
        saved = answers.load_jsonl_records(answer_output)[0]
        self.assertEqual(saved["select_edited_image_info"][QUESTION_FIELD], self.info)
        self.assertFalse(Path(answer_output + ".resume.jsonl").exists())

    def make_loop(self):
        loop = importlib.import_module("src.04_loop_generate_until_pass_new")
        args = SimpleNamespace(**{
            key: value for key, value in vars(self.args).items()
            if key not in ("question_engine", "question_review_engine", "max_question_revisions")
        })
        args.max_images = 2
        args.num_gen_per_round = 1
        args.gen_concurrency = 1
        args.gen_pool_dir = str(Path(self.temp.name) / "images")
        args.models = ("unused-model",)
        with patch.object(loop, "EditTargetImageGenerator") as editor:
            looper = loop.GenerateAndSelectLoop(args)
        return loop, looper, editor.return_value

    def test_loop_reuses_questions_across_rounds_without_question_options(self):
        loop, looper, editor = self.make_loop()
        editor.edit_one_image.side_effect = [("/fake/gen1.png", ""), ("/fake/gen2.png", "")]

        def evaluate(**kwargs):
            self.assertEqual(kwargs["existing_question_infos"], self.info["question_infos"])
            targets = kwargs["sample"]["tgt_paths"]
            entries = []
            for index, path in enumerate(targets):
                quality = 7 if len(targets) == 2 and index == 1 else 6
                entries.append({
                    "image_paths": {"target": path},
                    "results": [
                        {"quality_score": quality, "cep_usage": {"edit_visual_quality": True}},
                        {"quality_score": quality, "cep_usage": {"preserve_quality": True}},
                    ],
                    "score": {"Q": True, "C": True},
                    "rating": ((0, 0), 0, 0.9, 0.9),
                })
            return {
                "question_infos": kwargs["existing_question_infos"],
                "question_review": None, "interactions": [],
                "best_qualified": list(range(len(targets))),
                "results": entries,
            }, True, ""

        with patch.object(evaluator, "run_one_sample", side_effect=evaluate) as judge, patch.object(loop, "read_generation_metadata", return_value={}):
            result, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", [], previous_info=self.info)
        self.assertTrue(passed, reason)
        self.assertEqual(editor.edit_one_image.call_count, 2)
        self.assertEqual(result["loop_edited_image_info"]["n_rounds_run"], 2)
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "accepted")
        self.assertEqual(result["select_edited_image_info"]["best_qualified"], [1])
        self.assertEqual(result["select_edited_image_info"]["question_infos"], self.info["question_infos"])
        self.assertEqual(judge.call_count, 3)

    def test_loop_without_questions_stops_before_generating_images(self):
        _, looper, editor = self.make_loop()
        with patch.object(evaluator, "run_one_sample") as judge:
            result, passed, reason = looper.process_one_record("sample", self.src, "Smile", [])
        self.assertFalse(passed)
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "error")
        self.assertIn("01_generate_questions", reason)
        editor.edit_one_image.assert_not_called()
        judge.assert_not_called()

    def test_loop_max_images_marks_terminal_drop_and_skips_rerun(self):
        loop, looper, editor = self.make_loop()
        self.assertTrue(loop.has_complete_field({"loop_edited_image_info": {"final_status": "accepted"}}))
        terminal = {"loop_edited_image_info": {"final_status": "exhausted", "image_limit": 2},
                    "pipeline_drop": {"stage": "07_generate_tgt_image"},
                    "select_edited_image_info": {"judged_candidates": self.candidates,
                                                  "evaluation_config": {"E_threshold": 7.0,
                                                                        "P_threshold": 7.0}}}
        self.assertTrue(loop.has_complete_field(terminal, max_images=2, candidates=self.candidates))
        self.assertFalse(loop.has_complete_field(
            terminal, max_images=2,
            candidates=self.candidates + [{"image_id": "gen2", "image_path": "/new.png"}]))
        self.assertFalse(loop.has_complete_field(
            {"loop_edited_image_info": {"final_status": "exhausted", "image_limit": 2},
             "pipeline_drop": {"stage": "07_generate_tgt_image"}}, max_images=4))
        self.assertFalse(loop.has_complete_field({"loop_edited_image_info": {"final_status": "exhausted"}}))
        self.assertFalse(loop.has_complete_field({"loop_edited_image_info": {"final_status": "error"}}))

        candidates = [
            {"image_id": "gen1", "image_path": "/fake/gen1.png"},
            {"image_id": "gen2", "image_path": "/fake/gen2.png"},
        ]
        previous_loop = {"rounds": [], "n_rounds_run": 2, "final_status": "exhausted"}
        previous_loop["image_limit"] = 2
        previous = {**self.info, "status": "exhausted", "selected": None,
                    "judged_candidates": candidates,
                    "results": [{"image_paths": {"target": candidate["image_path"]},
                                 "results": [{"quality_score": 4, "cep_usage": {
                                     "correctness": True, "edit_visual_quality": True,
                                     "preserve_quality": True}}]} for candidate in candidates],
                    "evaluation_config": {"E_threshold": 7.0, "P_threshold": 7.0}}
        with patch.object(looper.evaluator, "judge_and_select") as judge:
            result, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", candidates, previous_info=previous,
                previous_loop_info=previous_loop)

        self.assertTrue(passed, reason)
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "exhausted")
        self.assertEqual(result["loop_edited_image_info"]["n_rounds_run"], 2)
        self.assertEqual(result["pipeline_drop"]["reason"], "no_qualified_target_after_max_images")
        editor.edit_one_image.assert_not_called()
        judge.assert_not_called()

    def test_loop_reopens_exhausted_record_when_limit_is_raised(self):
        loop, looper, editor = self.make_loop()
        looper.max_images = 4
        candidates = [
            {"image_id": "gen1", "image_path": "/fake/gen1.png"},
            {"image_id": "gen2", "image_path": "/fake/gen2.png"},
        ]
        previous = {**self.info, "status": "exhausted", "selected": None,
                    "judged_candidates": candidates}
        previous_loop = {"rounds": [], "n_rounds_run": 2, "final_status": "exhausted",
                         "image_limit": 2, "n_images": 2}
        editor.edit_one_image.side_effect = [("/fake/gen3.png", ""), ("/fake/gen4.png", "")]

        def evaluate(**kwargs):
            selected = len(kwargs["candidates"]) == 4
            return {"status": "accepted" if selected else "exhausted",
                    "selected": selected, "best_qualified": [3] if selected else [],
                    "judged_candidates": kwargs["candidates"]}, True, ""

        with patch.object(looper.evaluator, "judge_and_select", side_effect=evaluate), \
                patch.object(loop, "read_generation_metadata", return_value={}):
            result, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", candidates, previous_info=previous,
                previous_loop_info=previous_loop)

        self.assertTrue(passed, reason)
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "accepted")
        self.assertEqual(len(result["target_image_info"]["candidates"]), 4)
        self.assertEqual(editor.edit_one_image.call_count, 2)

    def test_loop_reopens_exhausted_record_for_unjudged_candidate(self):
        loop, looper, editor = self.make_loop()
        candidates = self.candidates + [{"image_id": "gen2", "image_path": "/fake/gen2.png"}]
        previous = {**self.info, "status": "exhausted", "selected": None,
                    "judged_candidates": self.candidates}
        previous_loop = {"rounds": [], "n_rounds_run": 2, "final_status": "exhausted",
                         "image_limit": 2, "n_images": 1}
        with patch.object(looper.evaluator, "judge_and_select", return_value=(
                {**previous, "status": "accepted", "selected": {"candidate_index": 1}}, True, "")) as judge:
            result, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", candidates, previous_info=previous,
                previous_loop_info=previous_loop)
        self.assertTrue(passed, reason)
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "accepted")
        judge.assert_called_once()
        editor.edit_one_image.assert_not_called()

    def test_ep_thresholds_apply_to_every_tagged_subscore(self):
        passes = evaluator._passes_ep_thresholds
        base = {"results": [
            {"quality_score": 7, "cep_usage": {"edit_visual_quality": True}},
            {"quality_score": 8, "cep_usage": {"preserve_quality": True}},
            {"quality_score": 9, "cep_usage": {"correctness": True}},
        ]}
        self.assertTrue(passes(base, 7, 7))
        self.assertFalse(passes({"results": base["results"] + [
            {"quality_score": 6.9, "cep_usage": {"edit_visual_quality": True}}]}, 7, 7))
        self.assertFalse(passes({"results": base["results"] + [
            {"quality_score": 6.9, "cep_usage": {"preserve_quality": True}}]}, 7, 7))
        self.assertFalse(passes({"results": [
            {"quality_score": 9, "cep_usage": {"edit_visual_quality": True}}]}, 7, 7))

    def test_loop_error_resumes_remaining_rounds_in_same_batch(self):
        loop, looper, editor = self.make_loop()
        looper.max_images = 4
        candidates = [
            {"image_id": "gen1", "image_path": "/fake/gen1.png"},
            {"image_id": "gen2", "image_path": "/fake/gen2.png"},
        ]
        previous_loop = {"rounds": [], "n_rounds_run": 0, "final_status": "error"}
        exhausted = {"status": "exhausted", "selected": None}
        failed = {"status": "error", "selected": None}
        editor.edit_one_image.side_effect = [("/fake/gen3.png", ""), ("/fake/gen4.png", "")]
        with patch.object(looper.evaluator, "judge_and_select", side_effect=[
                (exhausted, True, ""), (failed, False, "timeout")]) as judge, \
                patch.object(loop, "read_generation_metadata", return_value={}):
            result, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", candidates,
                previous_info=self.info, previous_loop_info=previous_loop)
        self.assertFalse(passed)
        self.assertEqual(reason, "timeout")
        self.assertEqual(result["loop_edited_image_info"]["final_status"], "error")
        self.assertEqual(result["loop_edited_image_info"]["image_limit"], 4)
        self.assertEqual(result["loop_edited_image_info"]["n_rounds_run"], 1)

        with patch.object(looper.evaluator, "judge_and_select", return_value=(exhausted, True, "")) as judge, \
                patch.object(loop, "read_generation_metadata", return_value={}):
            resumed, passed, reason = looper.process_one_record(
                "sample", self.src, "Smile", result["target_image_info"]["candidates"],
                previous_info=result["select_edited_image_info"],
                previous_loop_info=result["loop_edited_image_info"])
        self.assertTrue(passed, reason)
        self.assertEqual(resumed["loop_edited_image_info"]["final_status"], "exhausted")
        self.assertEqual(resumed["loop_edited_image_info"]["n_rounds_run"], 2)
        self.assertEqual([call.args[3] for call in editor.edit_one_image.call_args_list], ["gen3", "gen4"])
        self.assertEqual(judge.call_count, 2)

    def test_original_helper_order_and_pre_33_structure(self):
        shared_helpers = ["load_jsonl_records", "load_jsonl_file_uid2info_map", "write_new_jsonl_file",
                    "append_new_jsonl_file", "has_complete_field", "split_has_complete_and_todo",
                    "merge_and_deduplicate_uid_dicts", "filter_records"]
        texts = []
        for module in (questions, answers):
            source = Path(module.__file__).read_text()
            names = [node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)]
            expected = shared_helpers + (["generate_question_info"] if module is questions else []) + ["main"]
            self.assertEqual(names, expected)
            begin = source.index("    # =====================================================================\n    # 原子写入：先写到临时文件，最后 rename")
            end = source.index("    # 3.3 处理真-差集", begin)
            texts.append(source[begin:end])
        question_flow = texts[0].replace("input_records, merged_output_uid2info_dict, args)", "input_records, merged_output_uid2info_dict)")
        question_flow = question_flow.replace("待出题记录", "待补评记录").replace("因此 07/01 不重复", "因此 07/03 不重复")
        question_flow = question_flow.replace(
            "        input_records, merged_output_uid2info_dict)",
            "        input_records, merged_output_uid2info_dict,\n"
            "        E_threshold=args.E_threshold, P_threshold=args.P_threshold)")
        answer_flow = texts[1].replace("        questions_file=args.questions_file,\n", "")
        answer_flow = answer_flow.replace(
            "        input_records, merged_output_uid2info_dict, max_images=args.max_images,\n"
            "        E_threshold=args.E_threshold, P_threshold=args.P_threshold)",
            "        input_records, merged_output_uid2info_dict,\n"
            "        E_threshold=args.E_threshold, P_threshold=args.P_threshold)")
        self.assertEqual(question_flow, answer_flow)

    def test_all_07_stages_disable_cross_subset_scans(self):
        for name in ("01_generate_questions.py", "02_collect_and_generate_candidates.py",
                     "03_judge_and_select_best.py", "04_loop_generate_until_pass_new.py"):
            source = (Path(answers.__file__).parent / name).read_text()
            tree = ast.parse(source)
            self.assertFalse(any(isinstance(node, ast.FunctionDef)
                                 and node.name == "load_subset_seen_uid2info_map"
                                 for node in ast.walk(tree)), name)
            self.assertFalse(any(isinstance(node, ast.Call)
                                 and isinstance(node.func, ast.Name)
                                 and node.func.id == "load_subset_seen_uid2info_map"
                                 for node in ast.walk(tree)), name)

    def test_question_resume_ignores_other_subsets_and_prefers_current_output(self):
        scan_root = Path(self.temp.name) / "scan"
        other = scan_root / "other" / "hc_labeled.jsonl"
        other.parent.mkdir(parents=True)
        other.write_text("invalid JSON: this subset must not be read")
        self.args.output_scan_root = str(scan_root)
        current = {**self.record, QUESTION_FIELD: self.info}
        backup = {**self.record, QUESTION_FIELD: {**self.info, "marker": "backup"}}
        backup_path = Path(self.args.output_file + ".resume.jsonl")
        # 仅恢复备份有记录时仍能复用；旧扫描参数不会触发读取其他 subset。
        backup_path.write_text(json.dumps(backup) + "\n")
        with patch.object(questions, "generate_question_info", side_effect=AssertionError("regenerated")):
            self.assertEqual(self.run_questions(), 0)
        self.assertEqual(answers.load_jsonl_records(self.args.output_file)[0][QUESTION_FIELD],
                         backup[QUESTION_FIELD])
        # 当前输出与恢复备份冲突时，当前输出优先。
        Path(self.args.output_file).write_text(json.dumps(current) + "\n")
        backup_path.write_text(json.dumps(backup) + "\n")
        with patch.object(questions, "generate_question_info", side_effect=AssertionError("regenerated")):
            self.assertEqual(self.run_questions(), 0)
        self.assertEqual(answers.load_jsonl_records(self.args.output_file)[0][QUESTION_FIELD], self.info)

    def test_filtered_empty_candidates_keep_questions_for_loop(self):
        Path(self.args.output_file).write_text(json.dumps({**self.record, QUESTION_FIELD: self.info}) + "\n")
        passed, filtered, _ = answers.filter_records(
            [{**self.record, QUESTION_FIELD: self.info}], 512, 5.5, 7)
        self.assertFalse(passed)
        self.assertEqual(filtered[0][QUESTION_FIELD], self.info)


if __name__ == "__main__":
    unittest.main()
