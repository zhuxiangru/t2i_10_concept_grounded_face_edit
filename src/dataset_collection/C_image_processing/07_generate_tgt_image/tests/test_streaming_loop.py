import importlib
import errno
import json
import sys
import tempfile
import tracemalloc
import unittest
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "verifier_skill_refinement" / "sampling_and_filter"))
from src.streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl
from src import streaming_records

loop = importlib.import_module("src.04_loop_generate_until_pass_new")


class StreamingLoopTest(unittest.TestCase):
    def test_stale_read_resumes_without_duplicates_or_lost_unicode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.jsonl"
            rows = [{"uid": "中文"}, {"uid": "second"}, {"uid": "third"}]
            path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
            real_open = open
            opened = 0

            def flaky_open(*args, **kwargs):
                nonlocal opened
                opened += 1
                stream = real_open(*args, **kwargs)
                if opened != 1:
                    return stream
                proxy = Mock(wraps=stream)
                first = True

                def readline():
                    nonlocal first
                    if first:
                        first = False
                        return stream.readline()
                    stream.read(3)  # 失败前已读部分字节，仍须从完整行边界重试。
                    raise OSError(errno.ESTALE, "stale")

                proxy.readline.side_effect = readline
                return proxy

            with patch.object(streaming_records, "open", side_effect=flaky_open, create=True), \
                    patch.object(streaming_records.time, "sleep"):
                self.assertEqual(list(iter_jsonl(path)), rows)
            self.assertEqual(opened, 2)

    def test_stale_open_has_bounded_retries(self):
        with patch.object(streaming_records, "open", side_effect=OSError(errno.ESTALE, "stale"), create=True) as mocked, \
                patch.object(streaming_records.time, "sleep"):
            with self.assertRaises(OSError):
                list(iter_jsonl("unavailable"))
        self.assertEqual(mocked.call_count, 4)

    def test_index_rejects_replaced_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            path.write_text('{"uid":"first"}\n')
            index = JsonlOffsetIndex(path)
            replacement = Path(directory) / "replacement"
            replacement.write_text('{"uid":"other"}\n')
            replacement.replace(path)
            with self.assertRaisesRegex(RuntimeError, "文件已变化"):
                index.get("first")

    def test_index_memory_unicode_and_duplicate_uid(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.jsonl"
            with path.open("w") as stream:
                for i in range(320):
                    stream.write(json.dumps({"uid": str(i), "payload": "x" * 65536}) + "\n")
                stream.write('\n{"uid":"0","payload":"中文"}\n')
            tracemalloc.start()
            try:
                index = JsonlOffsetIndex(path)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertLess(peak, 2 * 1024 * 1024)
            self.assertEqual(len(index), 320)
            self.assertEqual(index.get("0")["payload"], "中文")
            self.assertEqual(index.get("319")["payload"], "x" * 65536)
            self.assertIsNone(index.get("absent"))

    def test_scheduler_does_not_read_ahead_or_lose_failures(self):
        read = consumed = 0

        def records():
            nonlocal read
            for i in range(40):
                read += 1
                self.assertLessEqual(read - consumed, 3)
                yield i

        def submit(record):
            future = Future()
            if record == 5:
                future.set_exception(ValueError("failed"))
            else:
                future.set_result(record)
            return future

        seen = set()
        for future, record in bounded_completed(records(), submit, 3):
            consumed += 1
            seen.add(record)
            if record == 5:
                with self.assertRaises(ValueError):
                    future.result()
            else:
                self.assertEqual(future.result(), record)
        self.assertEqual(seen, set(range(40)))

    def test_main_streams_filter_history_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.jsonl", root / "output.jsonl"
            config = {"Q_threshold": 5, "C_threshold": 6, "E_threshold": 6, "P_threshold": 6}
            base = {"real_image_ref": "src.png", "image_in_taxonomy": {"in_taxonomy": True},
                    "label": {"is_human_centric": True},
                    "classify_info": {"in_taxonomy": True},
                    "real_image_ref_info": {"size": {"short_side": 1024}, "aesthetic_clipscore": 8},
                    "real_image_ref_portrait_info": {"is_portrait": True, "aesthetic_score": 8},
                    "forward_info": {"summary": {"forward_verdict": "pass", "instruction": "Smile"}},
                    "target_image_info": {"candidates": [{"image_id": "a", "image_path": "/a.png"}]}}
            records = [{**base, "uid": "complete"}, {**base, "uid": "todo"},
                       {"uid": "filtered", "payload": "keep"}]
            source.write_text("".join(json.dumps(r) + "\n" for r in records))
            def scores(candidates):
                return [{"image_paths": {"target": c["image_path"]}, "results": [
                    {"quality_score": 6, "cep_usage": {"correctness": True,
                     "edit_visual_quality": True, "preserve_quality": True}}]}
                    for c in candidates]
            completed = {**records[0], "marker": "official",
                         "loop_edited_image_info": {"final_status": "accepted"},
                         "select_edited_image_info": {"evaluation_config": config,
                             "status": "accepted", "results": scores(records[0]["target_image_info"]["candidates"]),
                             "selection_version": "max_gap_single_defect_e_band_p_v2",
                             "judged_candidates": [{"image_path": "/a.png"}]}}
            prior = {**records[1], "loop_edited_image_info": {"final_status": "error", "n_rounds_run": 1},
                     "target_image_info": {"candidates": [{"image_id": "b", "image_path": "/b.png"}]},
                     "select_edited_image_info": {"marker": "previous"}}
            output.write_text(json.dumps(completed) + "\n")
            Path(str(output) + ".resume.jsonl").write_text(
                json.dumps({**completed, "marker": "old"}) + "\n" + json.dumps(prior) + "\n")

            def process(**kwargs):
                self.assertEqual(kwargs["uid"], "todo")
                self.assertEqual([c["image_path"] for c in kwargs["candidates"]], ["/b.png"])
                self.assertEqual(kwargs["previous_info"]["marker"], "previous")
                self.assertEqual(kwargs["previous_loop_info"]["n_rounds_run"], 1)
                return {"target_image_info": {"candidates": kwargs["candidates"]},
                        "select_edited_image_info": {"evaluation_config": config,
                            "status": "accepted", "results": scores(kwargs["candidates"]),
                            "selection_version": "max_gap_single_defect_e_band_p_v2",
                            "judged_candidates": kwargs["candidates"]},
                        "loop_edited_image_info": {"final_status": "accepted", "n_rounds_run": 2}}, True, ""

            looper = SimpleNamespace(process_one_record=Mock(side_effect=process),
                                     evaluator=SimpleNamespace(counts={}, n_judge_calls=0),
                                     editor=SimpleNamespace(n_gen_calls=0))
            argv = ["loop", "--input_file", str(source), "--output_file", str(output),
                    "--input_image_dir", directory, "--gen_pool_dir", directory,
                    "--auxiliary_root", directory, "--min_short_side", "512",
                    "--min_aesthetic_clip", "5.5", "--min_aesthetic_portrait", "7", "--workers", "2",
                    "--Q_threshold", "5", "--C_threshold", "6", "--E_threshold", "6", "--P_threshold", "6"]
            with patch.object(sys, "argv", argv), patch.object(loop, "GenerateAndSelectLoop", return_value=looper), \
                    patch.object(loop, "load_jsonl_file_uid2info_map", side_effect=AssertionError("bulk load")):
                loop.main()
                looper.process_one_record.assert_called_once()
                looper.process_one_record.reset_mock()
                loop.main()
                looper.process_one_record.assert_not_called()
            saved = {r["uid"]: r for r in iter_jsonl(output)}
            self.assertEqual(len(saved), 3)
            self.assertEqual(saved["complete"]["marker"], "official")
            self.assertEqual(saved["filtered"], records[2])
            self.assertEqual(saved["todo"]["loop_edited_image_info"]["n_rounds_run"], 2)
            self.assertFalse(Path(str(output) + ".resume.jsonl").exists())
            self.assertFalse(list(root.glob("*.pending_*.jsonl")))


if __name__ == "__main__":
    unittest.main()
