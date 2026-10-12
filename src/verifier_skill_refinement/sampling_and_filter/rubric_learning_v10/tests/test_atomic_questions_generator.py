"""Question generation, validation and source-only prompting; model transport is replaced."""
import json

import pytest
from src.orchestrator import atomic_questions_generator
from src.orchestrator.atomic_questions_generator import AtomicQuestionGenerator


@pytest.fixture
def question_response():
    """A valid edit-quality question with an independent hard gate."""
    return {"atomic_questions": [{
        "question_index": 1,
        "question_subject": "smile",
        "description": "Does the person have a slight smile?",
        "requirement_mode": "modify",
        "hep_usage": {
            "correctness_hard_gate": True,
            "edit_visual_quality": True,
            "preserve_quality": False,
        },
    }]}


@pytest.mark.parametrize("mode", [[], {}, None])
def test_invalid_mode_returns_repair_feedback(question_response, mode):
    """Malformed JSON values must produce feedback rather than crash validation."""
    question_response["atomic_questions"][0]["requirement_mode"] = mode

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)

    assert ok is False
    assert result is None
    assert "question[0]" in error
    assert "requirement_mode" in error


@pytest.mark.parametrize("mode, hep_usage", [
    ("modify", {"correctness_hard_gate": True, "edit_visual_quality": False, "preserve_quality": False}),
    ("keep", {"correctness_hard_gate": False, "edit_visual_quality": True, "preserve_quality": False}),
])
def test_hep_usage_is_independent_of_requirement_mode(question_response, mode, hep_usage):
    question = question_response["atomic_questions"][0]
    question["requirement_mode"] = mode
    question["hep_usage"] = hep_usage

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)

    assert ok, error


@pytest.mark.parametrize("mode", ["modify", "keep"])
def test_question_with_no_hep_usage_returns_repair_feedback(question_response, mode):
    question = question_response["atomic_questions"][0]
    question["requirement_mode"] = mode
    question["hep_usage"] = {field: False for field in question["hep_usage"]}

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)

    assert not ok and result is None
    assert "at least one true flag" in error


@pytest.mark.parametrize("old,current", [
    ("edit_quality", "edit_visual_quality"),
    ("hard_gate", "correctness_hard_gate"),
    ("H", "correctness_hard_gate"),
])
def test_legacy_hep_key_returns_repair_feedback(question_response, old, current):
    hep_usage = question_response["atomic_questions"][0]["hep_usage"]
    hep_usage[old] = hep_usage.pop(current)
    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)
    assert not ok and result is None
    assert f"unsupported field(s): ['{old}']" in error


def test_repeated_short_names_have_distinct_numbered_ids(question_response, monkeypatch):
    """Cover both padded two-digit and three-digit IDs in one response."""
    count = 100
    template = question_response["atomic_questions"][0]
    questions = [
        {**template, "question_index": index,
         "description": f"Does person {index} from the left have a slight smile?"}
        for index in range(1, count + 1)
    ]
    response = {"atomic_questions": questions}

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(response)

    assert ok, error
    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", lambda **kwargs:
                        {"issues": []} if kwargs["logger_stage"] == "v10_review_atomic_questions" else result)
    output, review = AtomicQuestionGenerator().determine_atomic_questions("Smile.", "source.png")
    assert [question["question_id"] for question in output] == [
        f"aq_{index:02d}_smile" for index in range(1, count + 1)
    ]
    assert all(set(question) == {"question_id", "description", "requirement_mode", "hep_usage"} for question in output)
    assert response["atomic_questions"][0]["question_index"] == 1
    assert "question_id" not in response["atomic_questions"][0]
    assert review == {"status": "pass", "revisions": 0, "issues": []}


@pytest.mark.parametrize("second_index", [1, 3, 0, "2", True, None])
def test_invalid_numbering_returns_repair_feedback(question_response, second_index):
    """Duplicate, skipped, and non-integer indices cannot reach Judge."""
    question_response["atomic_questions"].append({
        **question_response["atomic_questions"][0], "question_index": second_index,
    })

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)

    assert ok is False
    assert result is None
    assert "question[1] question_index must be integer 2" in error


@pytest.mark.parametrize("subject", ["Smile", "smile-blending", "_smile", "smile_", "two__smiles", "", 3])
def test_invalid_subject_returns_repair_feedback(question_response, subject):
    question_response["atomic_questions"][0]["question_subject"] = subject

    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)

    assert not ok and result is None
    assert "question[0] question_subject must be lowercase snake_case" in error


@pytest.mark.parametrize("legacy_form", ["response_key", "id_key", "id_prefix"])
def test_legacy_question_contract_is_rejected(question_response, legacy_form):
    """Old JSON names and prebuilt IDs cannot enter the model-input contract."""
    question = question_response["atomic_questions"][0]
    if legacy_form == "response_key":
        question_response["atomic_checks"] = question_response.pop("atomic_questions")
    elif legacy_form == "id_key":
        question["check_id"] = question.pop("question_subject")
    else:
        question["question_id"] = "ac_01_smile"
    ok, result, error = AtomicQuestionGenerator._validate_atomic_questions(question_response)
    assert not ok and result is None and error


@pytest.mark.parametrize("engine", [None, "test-engine"])
def test_generator_reuse_keeps_case_inputs_separate(monkeypatch, question_response, engine):
    """A reused instance forwards its configuration but builds each case afresh."""
    logger = object()
    generator = AtomicQuestionGenerator(engine=engine, interaction_logger=logger)
    captured = []

    def fake_client(**kwargs):
        """Replace model transport, executing the actual validation callback."""
        captured.append(kwargs)
        if kwargs["logger_stage"] == "v10_review_atomic_questions":
            response = {"issues": []}
        else:
            response = {"atomic_questions": [{
                **question_response["atomic_questions"][0], "question_subject": f"case_{len(captured)}",
            }]}
        ok, result, error = kwargs["post_verification_func"](response)
        assert ok, error
        return result

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", fake_client)
    # Image files are unnecessary: this transport stub only captures paths.
    instructions = ["Make the shirt {blue}.", "Add a small hat."]
    paths = ["first.png", "second.png"]
    first, first_review = generator.determine_atomic_questions(instructions[0], paths[0])
    second, second_review = generator.determine_atomic_questions(instructions[1], paths[1])

    assert first[0]["question_id"] == "aq_01_case_1"
    assert second[0]["question_id"] == "aq_01_case_3"
    assert first_review == second_review == {"status": "pass", "revisions": 0, "issues": []}
    assert len(captured) == 4
    for index, request in enumerate(captured):
        case_index = index // 2
        assert instructions[case_index] in request["prompt"]
        assert instructions[1 - case_index] not in request["prompt"]
        assert request["image_paths"] == [paths[case_index]]
        assert request["interaction_logger"] is logger
        assert "kwargs" not in request
        assert request["engine"] == engine


def test_generation_failure_preserves_cause(monkeypatch):
    """The generator propagates client failure with stage context and cause."""
    failure = TimeoutError("client retries exhausted")

    def failed_client(**_kwargs):
        """Emulate exhausted client retries without performing any network I/O."""
        raise failure

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", failed_client)
    generator = AtomicQuestionGenerator()
    with pytest.raises(RuntimeError, match="atomic question generation failed: TimeoutError") as error:
        generator.determine_atomic_questions("Add a smile.", "source.png")

    assert error.value.__cause__ is failure


def test_review_loop_passes_all_feedback_and_reviews_each_revision(monkeypatch, question_response):
    template = question_response["atomic_questions"][0]
    versions = [
        [{**template, "description": "Are skin tone and skin texture preserved?"}],
        [{**template, "description": "Is skin tone preserved?"},
         {**template, "question_index": 2, "description": "Is skin texture natural?"}],
    ]
    versions.append([
        {**versions[1][0], "hep_usage": {"correctness_hard_gate": True,
                                       "edit_visual_quality": False, "preserve_quality": True}},
        versions[1][1],
    ])
    feedback = [
        ['question_index 1: 肤色和纹理可以独立失败；拆题。', 'question_index 1: 保持肤色需要标 P。'],
        ['question_index 1: 设置 "preserve_quality": true，并取消 E。'],
        [],
    ]
    calls, logger = [], object()

    def client(**kwargs):
        calls.append(kwargs)
        revision = kwargs["logger_round_info"]["revision"]
        if kwargs["logger_stage"] == "v10_review_atomic_questions":
            assert json.dumps(versions[revision], ensure_ascii=False) in kwargs["prompt"]
            response = {"issues": feedback[revision]}
        else:
            if revision:
                assert json.dumps(versions[revision - 1], ensure_ascii=False) in kwargs["prompt"]
                assert json.dumps(feedback[revision - 1], ensure_ascii=False) in kwargs["prompt"]
            response = {"atomic_questions": versions[revision]}
        ok, result, error = kwargs["post_verification_func"](json_obj=response)
        assert ok, error
        return result

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", client)
    output, review = AtomicQuestionGenerator(
        engine="generator", review_engine="reviewer", max_revisions=2, interaction_logger=logger,
    ).determine_atomic_questions("Add a smile.", "source.png")

    assert [q["question_id"] for q in output] == ["aq_01_smile", "aq_02_smile"]
    assert [q["hep_usage"] for q in output] == [q["hep_usage"] for q in versions[-1]]
    assert review == {"status": "pass", "revisions": 2, "issues": []}
    assert [call["logger_stage"] for call in calls] == [
        "v10_determine_atomic_questions", "v10_review_atomic_questions",
        "v10_revise_atomic_questions", "v10_review_atomic_questions",
        "v10_revise_atomic_questions", "v10_review_atomic_questions",
    ]
    assert [call["engine"] for call in calls] == ["generator", "reviewer"] * 3
    assert [call["logger_round_info"]["revision"] for call in calls] == [0, 0, 1, 1, 2, 2]
    assert all(call["image_paths"] == ["source.png"] and call["interaction_logger"] is logger for call in calls)


@pytest.mark.parametrize("max_revisions", [0, 2])
def test_review_exhaustion_returns_last_questions_and_all_remaining_issues(monkeypatch, question_response, max_revisions):
    calls = []
    issues = ["question_index 1: split independent requirements", "missing source-preservation check"]

    def client(**kwargs):
        calls.append(kwargs)
        if kwargs["logger_stage"] == "v10_review_atomic_questions":
            return {"issues": issues}
        question = question_response["atomic_questions"][0]
        return {"atomic_questions": [{**question, "description": f"Revision {kwargs['logger_round_info']['revision']}?"}]}

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", client)
    questions, review = AtomicQuestionGenerator(max_revisions=max_revisions).determine_atomic_questions("Smile.", "source.png")
    assert questions[0]["description"] == f"Revision {max_revisions}?"
    assert review == {"status": "fail", "revisions": max_revisions, "issues": issues}
    assert len(calls) == 2 * (max_revisions + 1)
    assert calls[-1]["logger_stage"] == "v10_review_atomic_questions"


def test_reviewer_request_failure_propagates_without_revision(monkeypatch, question_response):
    calls = []

    def client(**kwargs):
        calls.append(kwargs)
        if kwargs["logger_stage"] == "v10_review_atomic_questions":
            raise TimeoutError("reviewer timed out")
        return question_response

    monkeypatch.setattr(atomic_questions_generator, "call_mllm_refine", client)
    with pytest.raises(TimeoutError, match="reviewer timed out"):
        AtomicQuestionGenerator().determine_atomic_questions("Smile.", "source.png")
    assert len(calls) == 2


@pytest.mark.parametrize("response", [None, {}, {"issues": None}, {"issues": "split"},
                                      {"issues": [""]}, {"issues": [1]}, {"issues": [], "pass": True}])
def test_malformed_review_returns_format_feedback(response):
    ok, result, error = AtomicQuestionGenerator._validate_review(response)
    assert not ok and result is None and error


def test_negative_revision_limit_is_rejected():
    with pytest.raises(ValueError, match="max_revisions must be non-negative"):
        AtomicQuestionGenerator(max_revisions=-1)


def test_prompt_contains_generation_rules():
    prompt = " ".join(AtomicQuestionGenerator().build_prompt("preserve the shirt").split())
    for rule in (
        "SOURCE image", "The TARGET image is not provided", "clothing", "accessories",
        "background", "composition", "relationship", "Was anything else changed unnecessarily?",
        '\"Is everything else preserved?\" is too vague',
        "instead of making them separate scored questions",
        "Use the same allowances in every affected question",
        "Write the allowance in each affected question",
        "If the instruction asks for a floating hat, floating is allowed",
        "post-edit visual quality", "independently of requirement_mode",
    ):
        assert rule in prompt
