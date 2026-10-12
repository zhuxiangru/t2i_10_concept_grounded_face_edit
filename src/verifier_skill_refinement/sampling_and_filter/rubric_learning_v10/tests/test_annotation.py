"""Annotation packaging, votes, HTTP routes and JS interactions; no model calls."""
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlencode

import cv2
import numpy as np
from PIL import Image
import pytest

from annotation.analyze_pairwise_labels import analyse
from annotation.build_atomic_question_annotation import build_annotation, main
from annotation.build_human_review import build_review
from annotation.build_pairwise_annotation import main as build_pairwise
from annotation.pairwise_annotation_server import make_handler
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator


@pytest.fixture
def annotation_inputs(tmp_path):
    for name, color in [("source", "white"), ("one", "red"), ("two", "blue")]:
        Image.new("RGB", (24, 16), color).save(tmp_path / f"{name}.png")
    group = {
        "group_id": "any_new_group", "split": "test", "source_uid": "source",
        "src_path": "source.png", "instruction": "Add a slight smile.",
        "atomic_questions": [{"expectation": "LEGACY_POISON"}],
        "candidates": [{"candidate_id": name, "tgt_path": f"{name}.png",
                        "reasoning": "MODEL_POISON"} for name in ("one", "two")],
    }
    questions = [{
        "question_id": "aq_01_smile", "description": "Smile naturally? </script><script>bad()</script>",
        "requirement_mode": "modify",
        "hep_usage": {"correctness_hard_gate": False, "edit_visual_quality": True, "preserve_quality": True},
    }, {
        "question_id": "aq_02_smile", "description": "Is the skin tone preserved?",
        "requirement_mode": "keep",
        "hep_usage": {"correctness_hard_gate": True, "edit_visual_quality": False, "preserve_quality": True},
    }]
    manifest, definitions = tmp_path / "groups.jsonl", tmp_path / "questions.json"
    manifest.write_text(json.dumps(group) + "\n")
    definitions.write_text(json.dumps({group["group_id"]: {"atomic_questions": questions}}))
    return manifest, definitions, group, questions


def test_current_questions_survive_packaging_and_ui_roundtrip(annotation_inputs, tmp_path):
    manifest, definitions, group, questions = annotation_inputs
    output = tmp_path / "nested/page.html"
    payload = build_annotation(manifest, definitions, output)
    assert payload["questions_by_group"][group["group_id"]] == questions
    assert payload["groups"][0]["src_path"] == str(tmp_path / "source.png")
    assert payload["groups"][0]["source_size"] == [24, 16]
    html = output.read_text()
    assert "__ATOMIC_DATA__" not in html
    assert "LEGACY_POISON" not in html and "MODEL_POISON" not in html
    assert "</script><script>bad()" not in html and "\\u003c/script>" in html
    # Execute the generated page, including initialization and event handlers.
    result = subprocess.run(["node", str(Path(__file__).with_name("atomic_annotation_ui.cjs")),
                             str(output)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    with pytest.raises(ValueError, match="already exists"):
        build_annotation(manifest, definitions, output)


@pytest.mark.parametrize("change", [
    {"requirement_mode": "flexible"},
    {"hep_usage": {"correctness_hard_gate": None, "edit_visual_quality": None, "preserve_quality": None}},
    {"question_id": ""},
    {"description": ""},
])
def test_annotation_rejects_missing_ui_fields(annotation_inputs, tmp_path, change):
    manifest, definitions, group, questions = annotation_inputs
    questions[0].update(change)
    definitions.write_text(json.dumps({group["group_id"]: {"atomic_questions": questions}}))
    output = tmp_path / "invalid.html"
    with pytest.raises(ValueError, match=r"question\[0\]"):
        build_annotation(manifest, definitions, output)
    assert not output.exists()


def test_annotation_accepts_manual_ids_and_ignores_extra_metadata(annotation_inputs, tmp_path):
    manifest, definitions, group, questions = annotation_inputs
    questions[0]["question_id"] = "SMILE-01"
    questions[1]["question_id"] = "custom:smile-blend"
    questions[0]["expectation"] = "reviewed by human"
    definitions.write_text(json.dumps({group["group_id"]: {"atomic_questions": questions}}))

    payload = build_annotation(manifest, definitions, tmp_path / "manual.html")

    saved = payload["questions_by_group"][group["group_id"]]
    assert [question["question_id"] for question in saved] == ["SMILE-01", "custom:smile-blend"]
    assert "expectation" not in saved[0]


def test_annotation_rejects_duplicate_ids(annotation_inputs, tmp_path):
    manifest, definitions, group, questions = annotation_inputs
    questions[1]["question_id"] = questions[0]["question_id"]
    definitions.write_text(json.dumps({group["group_id"]: {"atomic_questions": questions}}))

    with pytest.raises(ValueError, match="duplicate question_id"):
        build_annotation(manifest, definitions, tmp_path / "duplicates.html")


def test_cli_selection_and_definition_changes(annotation_inputs, tmp_path):
    manifest, definitions, group, questions = annotation_inputs
    other = copy.deepcopy(group)
    other["group_id"] = "without_checks"
    with manifest.open("a") as handle:
        handle.write(json.dumps(other) + "\n")
    output = tmp_path / "selected.html"
    assert main(["--manifest", str(manifest), "--questions", str(definitions),
                 "--group", group["group_id"], "--output", str(output)]) == 0
    with pytest.raises(ValueError, match="without_checks.*atomic_questions must be a non-empty list"):
        build_annotation(manifest, definitions, tmp_path / "all.html")
    before = build_annotation(manifest, definitions, tmp_path / "before.html", [group["group_id"]])
    questions[0]["description"] = "A revised question?"
    definitions.write_text(json.dumps({group["group_id"]: {"atomic_questions": questions}}))
    after = build_annotation(manifest, definitions, tmp_path / "after.html", [group["group_id"]])
    assert before["dataset_signature"] != after["dataset_signature"]


def test_pairwise_builder_resolves_restored_template(annotation_inputs, tmp_path):
    manifest, _, group, _ = annotation_inputs
    group["src_path"] = str(tmp_path / group["src_path"])
    for candidate in group["candidates"]:
        candidate["tgt_path"] = str(tmp_path / candidate["tgt_path"])
    manifest.write_text(json.dumps(group))
    output = tmp_path / "pairwise.html"
    assert build_pairwise(["--manifest", str(manifest), "--output", str(output)]) == 0
    assert "__PAIRWISE_DATA__" not in output.read_text()
    assert '"any_new_group"' in output.read_text()


@pytest.fixture
def inventory(tmp_path):
    """Three cases share two sources; poison model labels must be excluded."""
    for name, color in [("a", (30, 70, 150)), ("b", (80, 40, 10)), ("target", (60, 80, 150))]:
        Image.new("RGB", (64, 48), color).save(tmp_path / f"{name}.png")
    groups = []
    for gid, source in [("first", "a"), ("same-source", "a"), ("different", "b")]:
        groups.append({"group_id": gid, "source_uid": source, "src_path": f"{source}.png",
                       "instruction": "Edit </script><script>bad()</script> safely.",
                       "verdict": "MODEL_POISON", "candidates": [
                           {"candidate_id": "one", "tgt_path": "target.png", "quality_score": 9,
                            "reasoning": "MODEL_POISON"}]})
    manifest = tmp_path / "cases.jsonl"
    manifest.write_text("\n".join(json.dumps(g) for g in groups))
    return manifest


def test_portable_originals_safe_payload_source_split_and_no_overwrite(inventory, tmp_path):
    """No mocks: original bytes, stable split, script escaping and attribution."""
    output = tmp_path / "page"
    payload = build_review(inventory, output)
    assert len(payload["groups"]) == 3
    assert payload["groups"][0]["review_split"] == payload["groups"][1]["review_split"]
    assert payload["groups"][0]["review_split"] != payload["groups"][2]["review_split"]
    for g in payload["groups"]:
        for asset in [g["source"], g["candidates"][0]["target"]]:
            assert (output / asset["url"]).read_bytes() == Path(asset["path"]).read_bytes()
            assert hashlib.sha256((output / asset["url"]).read_bytes()).hexdigest() == asset["sha256"]
    html = (output / "index.html").read_text()
    assert "MODEL_POISON" not in html and "quality_score" not in json.dumps(payload)
    assert "</script><script>bad()" not in html and "\\u003c/script>" in html
    assert "__HUMAN_DATA__" not in html
    assert json.loads((output / "dataset.json").read_text()) == payload
    with pytest.raises(ValueError, match="already exists"):
        build_review(inventory, output)


@pytest.mark.parametrize("fmt", ["jpeg", "png"])
def test_all_six_tools_available_for_second_stage(inventory, tmp_path, fmt):
    """Real flat inputs still yield all six JPEG/PNG views, with no model mocks."""
    output = tmp_path / "page"
    payload = build_review(inventory, output, include_tools=True, tool_format=fmt)
    image_paths = []
    for group in payload["groups"]:
        candidate = group["candidates"][0]
        tools = candidate["tools"]
        assert [tool["name"] for tool in tools] == [
            "chroma_change", "overlay_brightness", "canny_overlay",
            "overlay_color", "diff_heatmap", "canny_black",
        ]
        for tool in tools:
            assert tool["status"] == "success"
            image_path = output / unquote(tool["url"])
            image_paths.append(image_path)
            assert image_path.relative_to(output).parts[0] == "auxiliary_images"
            with Image.open(image_path) as image:
                assert image.format.lower() == fmt and image.size == (64, 48)
                image.verify()
            assert hashlib.sha256(image_path.read_bytes()).hexdigest() == tool["sha256"]
    assert len(set(image_paths)) == 18
    assert json.loads((output / "dataset.json").read_text()) == payload
    assert not list(output.rglob("manifest.json"))


def test_human_review_state_and_click_handlers_in_node():
    """Node runs real JS with only browser DOM/storage/download APIs replaced."""
    test = Path(__file__).with_name("human_review_ui.cjs")
    result = subprocess.run(["node", str(test)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr


def test_failed_tool_does_not_publish_review_package(inventory, tmp_path, monkeypatch):
    """Only inject a tool exception; real asset copying and build control flow run."""
    def fail_generation(*args, **kwargs):
        raise RuntimeError("tool failed")
    monkeypatch.setattr(AuxiliaryImageGenerator, "generate_six_auxiliary_images", fail_generation)
    output = tmp_path / "incomplete"
    with pytest.raises(RuntimeError, match="tool failed"):
        build_review(inventory, output, include_tools=True)
    assert not (output / "dataset.json").exists()
    assert not (output / "index.html").exists()


@pytest.mark.parametrize("pairs,winner,order,stat,all_bad", [
    ({"gen1|gen2": "gen1", "gen1|gen3": "all_bad", "gen2|gen3": "gen2"},
     "gen2", ["gen2", "gen1", "gen3"], "complete", 1),
    ({"gen1|gen2": "gen1", "gen1|gen3": "gen1", "gen2|gen3": "gen2"},
     "gen1", ["gen1", "gen2", "gen3"], "complete", 0),
    ({"gen1|gen2": "gen2", "gen1|gen3": "gen1", "gen2|gen3": "gen2"},
     "gen2", ["gen2", "gen1", "gen3"], "complete", 0),
    ({"gen1|gen2": "all_bad", "gen1|gen3": "all_bad", "gen2|gen3": "all_bad"},
     "all_bad", [], "excluded_all_bad", 2),
    ({"gen1|gen2": "gen1"}, "gen1", [], "incomplete", 0),
], ids=["penalty", "original-vote", "changed-vote", "all-bad", "incomplete"])
def test_pairwise_analysis(pairs, winner, order, stat, all_bad):
    group = {
        "group_id": "g1", "split": "test", "source_uid": "src.jpg",
        "src_path": "/tmp/src.jpg", "instruction": "edit",
        "candidates": [{"candidate_id": cid, "tgt_path": f"/tmp/{cid}.png"}
                       for cid in ("gen1", "gen2", "gen3")],
    }
    labels, stats = analyse([group], {"g1": {"pairs": pairs, "final_winner": winner}})
    assert stats[stat] == 1
    if not order:
        assert labels == []
    else:
        assert [candidate["candidate_id"] for candidate in labels[0]["candidates"]] == order
        assert labels[0]["candidates"][0]["is_winner"] is True
        assert labels[0]["candidates"][0]["preference_rank"] == 1
        assert labels[0]["annotation"]["scores"]["gen1"]["all_bad"] == all_bad


def test_annotation_http_routes_keep_images_and_six_tools(tmp_path):
    """Replace the socket; exercise real routing, PNG rendering and path permissions."""
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    src = allowed / "source.png"
    tgt = allowed / "target.png"
    outside = tmp_path / "outside.png"
    pixels = np.zeros((20, 24, 3), dtype=np.uint8)
    assert cv2.imwrite(str(src), pixels)
    pixels[4:12, 7:18] = (10, 80, 220)
    assert cv2.imwrite(str(tgt), pixels)
    assert cv2.imwrite(str(outside), pixels)
    page = allowed / "review.html"
    page.write_text("<html>annotation</html>")
    handler = make_handler(str(page), [str(allowed)])

    class RequestBytes:
        def __init__(self, url):
            self.request = f"GET {url} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode()
            self.response = io.BytesIO()

        def makefile(self, *args):
            return io.BytesIO(self.request)

        def sendall(self, data):
            self.response.write(data)

    def get(route, **query):
        request = RequestBytes(route + ("?" + urlencode(query) if query else ""))
        handler(request, ("127.0.0.1", 0), None)
        headers, body = request.response.getvalue().split(b"\r\n\r\n", 1)
        return int(headers.split()[1]), headers, body

    assert get("/annotate.html")[2] == page.read_bytes()
    status, headers, body = get("/img", p=src)
    assert status == 200 and b"image/png" in headers and body == src.read_bytes()
    for kind in ("blend", "heatmap", "lightness", "chroma", "canny_black", "canny_src"):
        status, headers, body = get("/viz", src=src, tgt=tgt, kind=kind)
        assert status == 200 and b"image/png" in headers
        assert body.startswith(b"\x89PNG\r\n\x1a\n")
        assert cv2.imdecode(np.frombuffer(body, dtype=np.uint8), cv2.IMREAD_COLOR).shape == pixels.shape
    assert get("/viz", src=src, tgt=tgt, kind="sift")[0] == 400
    assert get("/metrics", src=src, tgt=tgt)[0] == 404
    assert get("/img", p=outside)[0] == 403
    assert get("/viz", src=src, tgt=outside, kind="blend")[0] == 403
