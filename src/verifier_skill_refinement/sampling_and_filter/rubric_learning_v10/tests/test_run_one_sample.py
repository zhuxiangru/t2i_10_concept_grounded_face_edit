"""Pico inputs, saved sample results and logs, plus candidate manifest validation."""
import json
from pathlib import Path

from PIL import Image
import pytest

from data.build_candidate_manifest import build_groups, main as build_manifest
from data.candidate_group_validator import main as validate_manifest, validate_candidate_group, validate_manifests
from data.pico import load_pico_samples
from src.orchestrator import atomic_questions_generator, atomic_questions_judge, run_one_sample
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.reporting import generate_html_report


@pytest.fixture
def pico_files(tmp_path):
    """Use the real upstream field layout with relocated roots and two candidates."""
    src_root, tgt_root = tmp_path / "source images", tmp_path / "target images"
    src_root.mkdir()
    Image.new("RGB", (32, 32), "gray").save(src_root / "source.png")
    uid = "pico_sft_example_v0"
    relative_dir = Path("sft/attempts/generator/gpt-image-2/round0/png") / uid
    target_dir = tgt_root / relative_dir
    target_dir.mkdir(parents=True)
    for name in ("gen2.png", "gen1.png", "unlisted.png"):
        Image.new("RGB", (32, 32), "white").save(target_dir / name)
    record = {
        "uid": uid,
        "source_subset": "pico/sft",
        "real_image_ref": "source.png",
        "instructions": ["This earlier instruction must not be used."],
        "forward_info": {"summary": {"instruction": "Change the shirt and keep the background."}},
        "target_image_info": {"candidates": [
            {"image_id": name.removesuffix(".png"), "image_path": str(Path("/old/pico-banana-400k") / relative_dir / name)}
            for name in ("gen2.png", "gen1.png")
        ]},
    }
    path = tmp_path / "instructions.json"
    path.write_text(json.dumps([{"uid": "not_generated"}, record]), encoding="utf-8")
    return path, src_root, tgt_root, record


@pytest.mark.parametrize("format", ["json", "jsonl", "single_json"])
def test_pico_input_uses_roots_forward_instruction_and_candidate_order(pico_files, format):
    path, src_root, tgt_root, record = pico_files
    if format == "jsonl":
        path = path.with_suffix(".jsonl")
        path.write_text(json.dumps({"uid": "not_generated"}) + "\n\n" + json.dumps(record) + "\n")
    elif format == "single_json":
        path.write_text(json.dumps(record))
    samples = load_pico_samples(path, src_root, tgt_root)
    assert len(samples) == 1
    sample = samples[0]
    assert {key: sample[key] for key in record} == record
    assert sample["instruction"] == record["forward_info"]["summary"]["instruction"]
    assert sample["src_path"] == str(src_root / "source.png")
    assert [Path(path).name for path in sample["tgt_paths"]] == ["gen2.png", "gen1.png"]
    assert all(Path(path).is_relative_to(tgt_root) and Path(path).is_file() for path in sample["tgt_paths"])


@pytest.fixture
def review_response():
    return {"issues": []}


@pytest.fixture
def model_calls(monkeypatch, review_response):
    """Replace only the model client; run validation, image tools and selection normally."""
    calls = []

    def client(**kwargs):
        calls.append(kwargs)
        if kwargs["logger_stage"] in ("v10_determine_atomic_questions", "v10_revise_atomic_questions"):
            response = {"atomic_questions": [
                {"question_index": index, "question_subject": subject,
                 "description": description, "requirement_mode": mode,
                 "hep_usage": {"correctness_hard_gate": True,
                               "edit_visual_quality": mode == "modify", "preserve_quality": mode == "keep"}}
                for index, subject, description, mode in (
                    (1, "shirt", "The shirt was edited correctly.", "modify"),
                    (2, "background", "The background is preserved.", "keep"),
                )
            ]}
            ok, response, error = kwargs["post_verification_func"](response)
        elif kwargs["logger_stage"] == "v10_review_atomic_questions":
            assert len(kwargs["image_paths"]) == 1
            ok, response, error = kwargs["post_verification_func"](review_response)
        else:
            assert len(kwargs["image_paths"]) == 8
            scores = (8.9, 9) if Path(kwargs["image_paths"][1]).stem == "gen2" else (9, 7)
            response = {"results": [
                {"question_id": question_id, "quality_score": score, "status": "pass", "confidence": "certain",
                 "src_bbox": [[0, 0, 1000, 1000]], "tgt_bbox": [[0, 0, 1000, 1000]],
                 "visual_observation": "The requested content is visible.", "reasoning": "The original images support this answer."}
                for question_id, score in zip(kwargs["kwargs"]["expected_ids"], scores, strict=True)
            ]}
            ok, response, error = kwargs["post_verification_func"](response, **kwargs["kwargs"])
        assert ok, error
        kwargs["interaction_logger"].log_mllm_call(
            stage=kwargs["logger_stage"], prompt=kwargs["prompt"], image_paths=kwargs["image_paths"],
            raw_response=json.dumps(response), parsed_result=response, engine=kwargs["engine"],
            round_info=kwargs.get("logger_round_info"),
        )
        return response

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", client)
    monkeypatch.setattr(atomic_questions_judge, "call_mllm_refine", client)
    return calls


def test_manifest_cli_uses_shared_pico_paths_and_preserves_candidate_order(pico_files, tmp_path):
    path, src_root, tgt_root, record = pico_files
    output = tmp_path / "groups.jsonl"
    assert build_manifest([
        "--instruction-json", str(path), "--src-root", str(src_root),
        "--tgt-root", str(tgt_root), "--output", str(output),
    ]) == 0
    group = json.loads(output.read_text())
    sample = load_pico_samples(path, src_root, tgt_root)[0]
    assert group["source_uid"] == record["real_image_ref"]
    assert group["instruction"] == sample["instruction"] and group["src_path"] == sample["src_path"]
    assert group["candidates"] == [
        {"candidate_id": candidate["image_id"], "tgt_path": target}
        for candidate, target in zip(record["target_image_info"]["candidates"], sample["tgt_paths"])
    ]
    assert validate_manifest([str(output)]) == 0
    Path(group["candidates"][0]["tgt_path"]).unlink()
    assert validate_manifest([str(output)]) == 1
    assert validate_manifest([str(output), "--skip-path-check"]) == 0
    unpublished = tmp_path / "invalid.jsonl"
    assert build_manifest([
        "--instruction-json", str(path), "--src-root", str(src_root),
        "--tgt-root", str(tgt_root), "--output", str(unpublished),
    ]) == 2
    assert not unpublished.exists()


def test_annotation_manifest_retains_filtering_and_instruction_fallback(pico_files):
    path, src_root, tgt_root, record = pico_files
    fallback = {**record, "uid": "fallback", "forward_info": None}
    records = [
        {"uid": "not_generated"},
        {**record, "target_image_info": None},
        {**record, "target_image_info": {"candidates": {}}},
        {**record, "target_image_info": {"candidates": record["target_image_info"]["candidates"][:1]}},
        {**record, "forward_info": None, "instructions": []},
        {**record, "real_image_ref": "missing.png"},
        record, fallback,
    ]
    path.write_text(json.dumps(records))
    groups, stats = build_groups([path], src_root, tgt_root, "train")
    assert stats == {"records": 8, "no_candidates": 4, "no_instruction": 1, "missing_src": 1, "emitted": 2}
    assert [g["instruction"] for g in groups] == [
        record["forward_info"]["summary"]["instruction"], record["instructions"][0],
    ]
    assert all(g["split"] == "train" for g in groups)
    path.write_text(json.dumps(fallback))
    with pytest.raises(TypeError):
        load_pico_samples(path, src_root, tgt_root)


def test_pipeline_saves_all_candidates_logs_and_renders_without_running(pico_files, model_calls, tmp_path, monkeypatch):
    path, src_root, tgt_root, record = pico_files
    auxiliary_root = tmp_path / "auxiliary results"
    assert run_one_sample.main([
        "--instruction-json", str(path), "--src-root", str(src_root), "--tgt-root", str(tgt_root),
        "--auxiliary-root", str(auxiliary_root), "--question-engine", "question-test", "--judge-engine", "judge-test",
        "--question-review-engine", "review-test", "--max-question-revisions", "0",
    ]) == 0
    result_path = auxiliary_root / record["uid"] / "result.json"
    sample = json.loads(result_path.read_text())
    assert {key: sample[key] for key in record} == record
    assert sample["tgt_paths"] == [image["image_paths"][1] for image in sample["results"]]
    assert len(sample["results"]) == 2
    assert [call["engine"] for call in model_calls] == ["question-test", "review-test", "judge-test", "judge-test"]
    assert len({id(call["interaction_logger"]) for call in model_calls}) == 1
    assert len(json.loads(Path(sample["interactions_path"]).read_text())) == 4
    assert sample["best_tgt_path"] == sample["results"][0]["image_paths"][1]
    assert sample["results"][0]["score"] == {"Q": True, "H": True, "E": 0.89, "P": 0.9}
    assert sample["question_review"] == {"status": "pass", "revisions": 0, "issues": []}
    aux_paths = [path for image in sample["results"] for path in image["image_paths"][2:]]
    assert len(set(aux_paths)) == 12 and all(Path(path).is_file() for path in aux_paths)

    def unexpected_run(*args, **kwargs):
        pytest.fail("Reading a report must not run judging or generate auxiliary images")

    monkeypatch.setattr(run_one_sample.JudgeOne, "judge_one_sample", unexpected_run)
    monkeypatch.setattr(AuxiliaryImageGenerator, "generate_six_auxiliary_images", unexpected_run)
    before = result_path.read_bytes()
    output = tmp_path / "report" / "candidate.html"
    assert generate_html_report.main(["--input", str(result_path), "--candidate-index", "1", "--output", str(output)]) == 0
    html = output.read_text()
    assert "Score: 0.900" in html and "Score: 0.700" in html
    assert result_path.read_bytes() == before


def test_pipeline_uses_last_questions_and_saves_failed_review(pico_files, model_calls, review_response, tmp_path):
    path, src_root, tgt_root, record = pico_files
    review_response["issues"] = ["question_index 1: split the independent requirements"]
    auxiliary_root = tmp_path / "aux"
    assert run_one_sample.main([
        "--instruction-json", str(path), "--src-root", str(src_root), "--tgt-root", str(tgt_root),
        "--auxiliary-root", str(auxiliary_root), "--question-engine", "question-test",
        "--max-question-revisions", "1",
    ]) == 0
    sample_dir = auxiliary_root / record["uid"]
    sample = json.loads((sample_dir / "result.json").read_text())
    assert sample["question_review"] == {"status": "fail", "revisions": 1, "issues": review_response["issues"]}
    assert len(sample["results"]) == 2 and sample["best_tgt_path"] == sample["tgt_paths"][0]
    assert all(image["score"]["Q"] and image["score"]["H"] for image in sample["results"])
    records = json.loads((sample_dir / "interactions.json").read_text())
    assert [r["stage"] for r in records] == [
        "v10_determine_atomic_questions", "v10_review_atomic_questions",
        "v10_revise_atomic_questions", "v10_review_atomic_questions",
        "v10_atomic_questions_judge", "v10_atomic_questions_judge",
    ]
    assert [r["round_info"]["revision"] for r in records[:4]] == [0, 0, 1, 1]
    assert records[3]["parsed_result"] == review_response
    assert all(call["image_paths"] == [str(src_root / "source.png")] for call in model_calls[:4])
    assert all(call["engine"] == "question-test" for call in model_calls[:4])
    assert all(call["engine"] == "gpt-5.6-luna" for call in model_calls[4:])


def test_pipeline_keeps_logs_and_propagates_request_errors(pico_files, tmp_path, monkeypatch):
    path, src_root, tgt_root, _ = pico_files
    sample = load_pico_samples(path, src_root, tgt_root)[0]

    def fail_request(self, **kwargs):
        self.interaction_logger.log_mllm_call(
            stage="judge", prompt="test", image_paths=[sample["src_path"]], success=False, error_msg="timed out",
        )
        raise TimeoutError("timed out")

    monkeypatch.setattr(run_one_sample.JudgeOne, "judge_one_sample", fail_request)
    with pytest.raises(TimeoutError, match="timed out"):
        run_one_sample.run_one_sample(sample, tmp_path / "aux", "question-test", "judge-test")
    sample_dir = tmp_path / "aux" / sample["uid"]
    assert not (sample_dir / "result.json").exists()
    assert json.loads((sample_dir / "interactions.json").read_text())[0]["error_msg"] == "timed out"


def test_pipeline_saves_zero_scores_before_console_output(pico_files, tmp_path, monkeypatch):
    path, src_root, tgt_root, _ = pico_files
    sample = load_pico_samples(path, src_root, tgt_root)[0]

    def zero_scores(self, **kwargs):
        return ([{"results": [{"quality_score": 0}], "score": {"Q": False, "H": False, "E": 0.0, "P": 0.0},
                  "image_paths": [sample["src_path"], target]} for target in sample["tgt_paths"]], None,
                {"status": "pass", "revisions": 0, "issues": []})

    def broken_console(*args):
        raise BrokenPipeError("console closed")

    monkeypatch.setattr(run_one_sample.JudgeOne, "judge_one_sample", zero_scores)
    monkeypatch.setattr(run_one_sample, "print", broken_console, raising=False)
    with pytest.raises(BrokenPipeError):
        run_one_sample.run_one_sample(sample, tmp_path / "aux", "question-test", "judge-test")
    saved = json.loads((tmp_path / "aux" / sample["uid"] / "result.json").read_text())
    assert saved["best_tgt_path"] is None
    assert all(image["results"][0]["quality_score"] == 0 for image in saved["results"])


def test_main_selects_uid_across_instruction_files(pico_files, tmp_path, monkeypatch):
    path, src_root, tgt_root, record = pico_files
    other = {**record, "uid": "another_sample"}
    second_path = tmp_path / "second.json"
    second_path.write_text(json.dumps(other))
    seen = []
    monkeypatch.setattr(run_one_sample, "run_one_sample", lambda sample, *args: seen.append(sample["uid"]))
    common = ["--instruction-json", str(path), str(second_path), "--src-root", str(src_root),
              "--tgt-root", str(tgt_root), "--auxiliary-root", str(tmp_path / "aux")]
    assert run_one_sample.main(common) == 0
    assert seen == [record["uid"], "another_sample"]
    seen.clear()
    assert run_one_sample.main([*common, "--uid", ""]) == 0
    assert seen == [record["uid"], "another_sample"]
    seen.clear()
    assert run_one_sample.main([*common, "--uid", "another_sample"]) == 0
    assert seen == ["another_sample"]


def _group(candidate_ids=("gen1", "gen2"), **extra):
    group = {
        "group_id": "g1",
        "split": "test",
        "source_uid": "s1",
        "src_path": "/tmp/src.png",
        "instruction": "give the man a subtle smile",
        "candidates": [
            {"candidate_id": cid, "tgt_path": f"/tmp/{cid}.png"} for cid in candidate_ids
        ],
    }
    group.update(extra)
    return group


def test_group_validator_rejects_duplicate_candidate_ids():
    errors = validate_candidate_group(_group(candidate_ids=("gen1", "gen1")))
    assert any("unique" in error for error in errors)


def test_source_uid_leakage_across_splits_is_rejected():
    train = [_group(split="train")]
    test = [_group(group_id="g2")]
    errors = validate_manifests(train, test)
    assert any("leaks across train/test" in error for error in errors)


@pytest.mark.parametrize("entry", [None, {}, {"candidates": 3}])
def test_manifest_cli_reports_invalid_input_without_summarising_it(tmp_path, capsys, entry):
    path = tmp_path / "invalid.jsonl"
    path.write_text(json.dumps(entry))
    assert validate_manifest([str(path), "--skip-path-check"]) == 1
    assert "FAILED" in capsys.readouterr().err


def test_manifest_cli_checks_source_separation_and_labels(tmp_path, capsys):
    train, test = tmp_path / "train.jsonl", tmp_path / "test.jsonl"
    train.write_text(json.dumps(_group(split="train")))
    test.write_text(json.dumps(_group(group_id="g2")))
    assert validate_manifest([
        "--train", str(train), "--test", str(test), "--skip-path-check", "--require-labels",
    ]) == 1
    feedback = capsys.readouterr().err
    assert "leaks across train/test" in feedback and "preference_rank is required" in feedback
