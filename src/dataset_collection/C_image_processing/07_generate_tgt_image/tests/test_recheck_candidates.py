import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory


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


def test_merge_preserves_unreviewed_scores_and_limits_best_to_verified():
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
