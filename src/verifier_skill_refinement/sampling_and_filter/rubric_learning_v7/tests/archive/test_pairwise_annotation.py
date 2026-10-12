from __future__ import annotations

import json

import cv2
import numpy as np

from rubric_learning_v7.scripts.analyze_pairwise_labels import analyse
from rubric_learning_v7.scripts.pairwise_annotation_server import _metrics, _visualisation


def _group():
    return {
        "group_id": "g1",
        "split": "test",
        "source_uid": "src.jpg",
        "src_path": "/tmp/src.jpg",
        "instruction": "edit",
        "candidates": [
            {"candidate_id": "gen1", "tgt_path": "/tmp/gen1.png"},
            {"candidate_id": "gen2", "tgt_path": "/tmp/gen2.png"},
            {"candidate_id": "gen3", "tgt_path": "/tmp/gen3.png"},
        ],
    }


def test_pairwise_analysis_orders_winner_and_penalises_all_bad():
    raw = {
        "g1": {
            "pairs": {
                "gen1|gen2": "gen1",
                "gen1|gen3": "all_bad",
                "gen2|gen3": "gen2",
            },
            "final_winner": "gen2",
        }
    }
    labels, stats = analyse([_group()], raw)
    assert stats["complete"] == 1
    assert [c["candidate_id"] for c in labels[0]["candidates"]] == ["gen2", "gen1", "gen3"]
    assert labels[0]["candidates"][0]["is_winner"] is True
    assert labels[0]["candidates"][0]["preference_rank"] == 1
    assert labels[0]["annotation"]["scores"]["gen1"]["all_bad"] == 1


def test_all_bad_group_is_excluded_from_labels():
    raw = {
        "g1": {
            "pairs": {
                "gen1|gen2": "all_bad",
                "gen1|gen3": "all_bad",
                "gen2|gen3": "all_bad",
            },
            "final_winner": "all_bad",
        }
    }
    labels, stats = analyse([_group()], raw)
    assert labels == []
    assert stats["excluded_all_bad"] == 1


def test_incomplete_group_is_not_written_by_default():
    raw = {"g1": {"pairs": {"gen1|gen2": "gen1"}, "final_winner": "gen1"}}
    labels, stats = analyse([_group()], raw)
    assert labels == []
    assert stats["incomplete"] == 1


def test_changed_pairwise_vote_changes_derived_winner():
    original = {
        "g1": {
            "pairs": {
                "gen1|gen2": "gen1",
                "gen1|gen3": "gen1",
                "gen2|gen3": "gen2",
            },
            "final_winner": "gen1",
        }
    }
    edited = {
        "g1": {
            "pairs": {
                **original["g1"]["pairs"],
                "gen1|gen2": "gen2",
            },
            "final_winner": "gen2",
        }
    }

    original_labels, _ = analyse([_group()], original)
    edited_labels, _ = analyse([_group()], edited)

    assert original_labels[0]["candidates"][0]["candidate_id"] == "gen1"
    assert edited_labels[0]["candidates"][0]["candidate_id"] == "gen2"


def test_pair_diagnostics_return_png_and_metrics(tmp_path):
    src = np.zeros((20, 24, 3), dtype=np.uint8)
    tgt = src.copy()
    tgt[4:12, 7:18] = (10, 80, 220)
    src_path = tmp_path / "src.png"
    tgt_path = tmp_path / "tgt.png"
    assert cv2.imwrite(str(src_path), src)
    assert cv2.imwrite(str(tgt_path), tgt)

    for kind in ("blend", "heatmap", "lightness", "chroma", "canny_black", "canny_src"):
        image = _visualisation(str(src_path), str(tgt_path), kind)
        assert image.startswith(b"\x89PNG\r\n\x1a\n")

    metrics = json.loads(_metrics(str(src_path), str(tgt_path)))
    assert metrics["color_dist"] > 0
    assert 0 <= metrics["ssim"] < 1
    assert metrics["mean_delta_l"] > 0
    assert metrics["mean_abs_delta_l"] > 0
    assert metrics["mean_delta_chroma"] > 0
    assert metrics["mean_delta_e"] > 0
