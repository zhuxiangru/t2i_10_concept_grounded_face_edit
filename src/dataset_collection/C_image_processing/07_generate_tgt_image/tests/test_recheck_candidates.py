import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "recheck_candidates.py"
SPEC = importlib.util.spec_from_file_location("recheck_candidates", SCRIPT)
recheck = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recheck)


def _atoms(correctness, edit, preserve):
    return [
        {"quality_score": correctness,
         "cep_usage": {"correctness": True, "edit_visual_quality": False,
                       "preserve_quality": False}},
        {"quality_score": edit,
         "cep_usage": {"correctness": False, "edit_visual_quality": True,
                       "preserve_quality": False}},
        {"quality_score": preserve,
         "cep_usage": {"correctness": False, "edit_visual_quality": False,
                       "preserve_quality": True}},
    ]


def test_merge_preserves_unreviewed_atoms_and_uses_all_candidates():
    uid = "u1"
    path_a, path_b = "/images/a.png", "/images/b.png"
    record = {
        "uid": uid,
        "target_image_info": {"candidates": [
            {"image_id": "gen1", "image_path": path_a},
            {"image_id": "gen2", "image_path": path_b},
        ]},
        "select_edited_image_info": {
            "evaluation_config": {"judge_engine": "old-gen", "answer_review_engine": "old-review"},
            "results": [
                {"image_paths": {"target": path_a}, "results": _atoms(5, 5, 5), "old": "replace"},
                {"image_paths": {"target": path_b}, "results": _atoms(5, 5, 5), "old": "preserve"},
            ],
            "interactions": [{"old": True}],
        },
    }
    new_result = {"results": _atoms(8, 8, 8), "image_paths": {"target": path_a}}
    scored = {(uid, str(Path(path_a))): {
        "result": new_result, "evaluation_config": {
            "judge_engine": "gpt-6-sol", "answer_review_engine": "gpt-6-sol",
            "mode": "full", "max_answer_revisions": 3,
        }, "interactions": [{"new": True}],
    }}

    assert recheck.merge_record(record, scored) == 1
    info = record["select_edited_image_info"]
    assert info["results"][0]["gpt-6-sol-verified"] is True
    assert info["results"][0]["recheck_config"]["judge_engine"] == "gpt-6-sol"
    assert info["results"][0]["recheck_interactions"] == [{"new": True}]
    assert info["results"][1]["gpt-6-sol-verified"] is False
    assert info["results"][1]["old"] == "preserve"
    assert info["best"] == [0]
    assert info["best_qualified"] == [0]
    assert info["selected"]["image_path"] == path_a


def test_merge_does_not_turn_incomplete_generation_error_into_exhausted():
    uid = "u2"
    path = "/images/a.png"
    record = {
        "uid": uid,
        "target_image_info": {"candidates": [{"image_id": "gen1", "image_path": path}]},
        "select_edited_image_info": {"results": [
            {"image_paths": {"target": path}, "results": _atoms(5, 5, 5)},
        ]},
        "loop_edited_image_info": {"final_status": "error", "error": "generation pending",
                                   "pending_image_ids": ["gen2"]},
    }
    scored = {(uid, str(Path(path))): {
        "result": {"results": _atoms(5, 5, 5), "image_paths": {"target": path}},
        "evaluation_config": {"judge_engine": "gpt-6-sol", "answer_review_engine": "gpt-6-sol",
                              "mode": "full", "max_answer_revisions": 3},
        "interactions": [],
    }}

    recheck.merge_record(record, scored)
    assert record["select_edited_image_info"]["status"] == "error"
    assert record["loop_edited_image_info"]["final_status"] == "error"
    assert record["loop_edited_image_info"]["pending_image_ids"] == ["gen2"]


def test_jsonl_byte_partitions_cover_each_record_once():
    with TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "rows.jsonl"
        rows = [{"uid": f"u{i}", "payload": "x" * (i * 11 + 1)} for i in range(19)]
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        partitions = [list(recheck.iter_jsonl_partition(path, i, 4)) for i in range(4)]
        seen = [row["uid"] for shard in partitions for row in shard]
        assert len(seen) == len(set(seen)) == len(rows)
        assert set(seen) == {row["uid"] for row in rows}


def test_candidate_journal_skips_corrupt_rows_and_keeps_valid_neighbors():
    with TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "candidate_results.jsonl"
        path.write_bytes(b'{"task_id":"saved"}\n\x00\x00broken\n{"task_id":"later"}\n')
        assert list(recheck.iter_candidate_journal(path)) == [
            {"task_id": "saved"}, {"task_id": "later"},
        ]


def test_stage04_keys_exclude_only_matching_uid_and_path():
    with TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "04.jsonl"
        path.write_text(json.dumps({"uid": "u1", "question_generation_info": {
            "question_infos": [{"question_index": 1}]},
            "target_image_info": {"candidates": [
                {"image_id": "gen1", "image_path": "/images/a.png"},
                {"image_id": "gen2", "image_path": "/images/b.png"}]},
            "select_edited_image_info": {"results": [
                {"image_paths": {"target": "/images/a.png"}, "results": _atoms(7, 7, 7)},
                {"image_paths": {"target": "/images/b.png"}, "results": _atoms(5, 5, 5)},
            ]}}) + "\n", encoding="utf-8")
        assert recheck.stage04_candidate_keys(path) == {
            ("u1", "/images/a.png"), ("u1", "/images/b.png")}
        assert ("u2", "/images/a.png") not in recheck.stage04_candidate_keys(path)


def test_stage03_partial_record_keeps_error_after_recheck():
    record = {
        "uid": "u1",
        "target_image_info": {"candidates": [
            {"image_id": "gen1", "image_path": "/images/a.png"},
            {"image_id": "gen2", "image_path": "/images/b.png"},
        ]},
        "select_edited_image_info": {"status": "error", "results": [
            {"image_paths": {"target": "/images/a.png"}, "results": _atoms(7, 7, 7)},
        ]},
    }
    scored = {("u1", "/images/a.png"): {
        "result": {"image_paths": {"target": "/images/a.png"}, "results": _atoms(8, 8, 8)},
        "evaluation_config": {"judge_engine": "gpt-6-sol", "answer_review_engine": "gpt-6-sol",
                              "mode": "full", "max_answer_revisions": 3},
        "interactions": [],
    }}
    recheck.merge_record(record, scored)
    info = record["select_edited_image_info"]
    assert info["results"][0]["gpt-6-sol-verified"] is True
    assert info["results"][1]["error"] == "candidate has not been scored"
    assert info["status"] == "error"
    assert info["best"] == info["best_qualified"] == [0]
    assert info["selected"]["image_path"] == "/images/a.png"


def test_stage03_only_score_and_merge_leave_stage04_untouched():
    with TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        input03, input04 = root / "03.jsonl", root / "04.jsonl"
        def record(paths):
            return {"uid": "u1", "real_image_ref": "source.jpg",
                    "forward_info": {"summary": {"instruction": "edit face"}},
                    "question_generation_info": {"question_infos": [{"question_index": 1}]},
                    "target_image_info": {"candidates": [
                        {"image_id": f"gen{i+1}", "image_path": path}
                        for i, path in enumerate(paths)]},
                    "select_edited_image_info": {"results": [
                        {"image_paths": {"target": path}, "results": _atoms(7, 7, 7)}
                        for path in paths]}}
        input03.write_text(json.dumps(record(["/images/a.png", "/images/b.png"])) + "\n")
        input04.write_text(json.dumps(record(["/images/a.png"])) + "\n")
        original04 = input04.read_bytes()
        calls = []

        class FakeJudge:
            def __init__(self, **kwargs):
                pass

            def judge_one_pair(self, **kwargs):
                calls.append(kwargs["tgt_path"])
                return ({"image_paths": {"target": kwargs["tgt_path"]},
                         "results": _atoms(8, 8, 8)}, True, "done")

        score_args = SimpleNamespace(command="score03", mode="imgedit", subset="action",
                                     shard_index=0, shard_count=1, workers=1,
                                     gen_model="gpt-6-sol", review_model="gpt-6-sol",
                                     max_answer_revisions=3, resume=True)
        merge_args = SimpleNamespace(command="merge03", mode="imgedit", subset="action",
                                     shard_count=1)
        with patch.object(recheck, "SCORE_ROOT", root / "scores"), \
             patch.object(recheck, "dataset_paths", return_value=(input04, input03, root)), \
             patch.object(recheck, "FullJudgeOnePair", FakeJudge), \
             patch.object(recheck, "resolve_image_path", return_value=root / "source.jpg"):
            recheck.score(score_args)
            assert calls == ["/images/b.png"]
            recheck.merge(merge_args)
        assert input04.read_bytes() == original04
        merged = json.loads(input03.read_text())
        results = merged["select_edited_image_info"]["results"]
        assert results[0]["gpt-6-sol-verified"] is False
        assert results[1]["gpt-6-sol-verified"] is True


def test_resume_reuses_successes_from_other_models_and_retries_only_missing():
    with TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        source = root / "04.jsonl"
        paths = ["/images/a.png", "/images/b.png"]
        source.write_text(json.dumps({
            "uid": "u1", "real_image_ref": "source.jpg",
            "forward_info": {"summary": {"instruction": "edit face"}},
            "question_generation_info": {"question_infos": [{"question_index": 1}]},
            "target_image_info": {"candidates": [
                {"image_id": f"gen{i+1}", "image_path": path}
                for i, path in enumerate(paths)]},
            "select_edited_image_info": {"results": [
                {"image_paths": {"target": path}, "results": _atoms(7, 7, 7)}
                for path in paths]},
        }) + "\n")
        shard = root / "scores" / "imgedit" / "action" / "shard_0000_of_0001"
        shard.mkdir(parents=True)
        old_config = {"judge_engine": "old-model", "answer_review_engine": "old-review",
                      "mode": "full", "max_answer_revisions": 3,
                      **recheck.SELECTION_THRESHOLDS}
        old_row = {"task_id": recheck.task_id("u1", paths[0]), "uid": "u1",
                   "candidate_index": 0, "image_id": "gen1", "image_path": paths[0],
                   "success": True, "reason": "done", "interactions": [{"old": True}],
                   "result": {"image_paths": {"target": paths[0]}, "results": _atoms(8, 8, 8)},
                   "evaluation_config": old_config}
        (shard / "candidate_results.jsonl").write_text(json.dumps(old_row) + "\n")
        calls = []

        class FakeJudge:
            def __init__(self, **kwargs):
                pass

            def judge_one_pair(self, **kwargs):
                calls.append(kwargs["tgt_path"])
                return ({"image_paths": {"target": kwargs["tgt_path"]},
                         "results": _atoms(8, 8, 8)}, True, "done")

        args = SimpleNamespace(command="score", mode="imgedit", subset="action",
                               shard_index=0, shard_count=1, workers=1,
                               gen_model="new-model", review_model="new-review",
                               max_answer_revisions=3, resume=True)
        with patch.object(recheck, "SCORE_ROOT", root / "scores"), \
             patch.object(recheck, "dataset_paths", return_value=(source, root / "03.jsonl", root)), \
             patch.object(recheck, "FullJudgeOnePair", FakeJudge), \
             patch.object(recheck, "resolve_image_path", return_value=root / "source.jpg"):
            recheck.score(args)
            assert calls == [paths[1]]
            published = list(recheck.iter_jsonl(shard / "results.jsonl"))
            assert len(published) == 1
            assert {entry["evaluation_config"]["judge_engine"]
                    for entry in published[0]["candidates"]} == {"old-model", "new-model"}
            recheck.score(args)
            assert calls == [paths[1]]
