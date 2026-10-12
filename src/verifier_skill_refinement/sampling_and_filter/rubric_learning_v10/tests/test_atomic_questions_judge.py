"""Judge validation and request/answer contracts; model transport is replaced."""
from unittest.mock import Mock

import pytest

from src.orchestrator import atomic_questions_judge
from src.orchestrator.atomic_questions_judge import AtomicQuestionsJudge

FULL_FRAME = [0, 0, 1000, 1000]


def _result(question_id, score=8):
    return {
        "question_id": question_id, "quality_score": score,
        "status": "fail" if score == 0 else "pass", "confidence": "certain",
        "src_bbox": [FULL_FRAME], "tgt_bbox": [FULL_FRAME],
        "visual_observation": f"Observed {question_id}.",
        "reasoning": f"Evidence supports {question_id}.",
    }


def test_request_preserves_paths_zero_scores_and_question_order(monkeypatch, question_infos):
    rows = [_result("aq_one", 0), _result("aq_two", 7)]
    paths = ['source.png', 'target.png', *[f'aux_{i}.jpg' for i in range(6)]]
    logger = object()

    def answer(**kwargs):
        ok, response, error = kwargs['post_verification_func'](
            {"results": rows[::-1]}, **kwargs['kwargs'],
        )
        assert ok, error
        return response

    client = Mock(side_effect=answer)
    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', client)
    results = AtomicQuestionsJudge(engine='test', interaction_logger=logger).judge_questions(
        'instruction', paths, question_infos,
    )
    client.assert_called_once()
    request = client.call_args.kwargs
    assert request['image_paths'] == paths
    assert request['kwargs']['expected_ids'] == ['aq_one', 'aq_two']
    assert request['engine'] == 'test' and request['interaction_logger'] is logger
    assert 'locate first, then observe and answer' in request['prompt']
    assert 'hypothesis' not in request['prompt']
    assert results == [
        {**question, **row, 'score': row['quality_score'],
         'evidence': {'visual_observation': row['visual_observation'], 'reasoning': row['reasoning']}}
        for question, row in zip(question_infos, rows, strict=True)
    ]


def test_request_exception_propagates(monkeypatch, question_infos):
    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', Mock(side_effect=TimeoutError('timed out')))
    with pytest.raises(TimeoutError, match='timed out'):
        AtomicQuestionsJudge().judge_questions('instruction', [], question_infos)


@pytest.mark.parametrize('response,error', [
    ({'results': [_result('aq_one'), _result('aq_one')]}, 'duplicate'),
    ({'results': [_result('unknown')]}, 'unknown or missing'),
    ({'results': [_result('aq_one')]}, 'incomplete'),
    ({'answer': []}, 'results must be a list'),
])
def test_invalid_result_coverage(response, error):
    ok, result, feedback = AtomicQuestionsJudge._validate_results(response, ['aq_one', 'aq_two'])
    assert not ok and result is None
    assert error in feedback


@pytest.mark.parametrize('field', ['visual_observation', 'reasoning', 'tgt_bbox'])
def test_missing_required_fields(field):
    row = _result('aq_one')
    del row[field]
    ok, result, error = AtomicQuestionsJudge._validate_results({'results': [row]}, ['aq_one'])
    assert not ok and result is None
    assert error == f'results[0].{field} is required'


@pytest.mark.parametrize('field', ['visual_observation', 'reasoning'])
@pytest.mark.parametrize('value', [None, '', '   ', 0])
def test_invalid_explanations(field, value):
    row = {**_result('aq_one'), field: value}
    ok, result, error = AtomicQuestionsJudge._validate_results({'results': [row]}, ['aq_one'])
    assert not ok and result is None
    assert error == f'results[0].{field} must be a non-empty string'


def test_invalid_explanation_reaches_client_feedback(monkeypatch, question_infos):
    row = _result('aq_one')
    del row['reasoning']

    def client(**kwargs):
        ok, result, error = kwargs['post_verification_func']({'results': [row]}, **kwargs['kwargs'])
        assert not ok and result is None
        raise RuntimeError(error)

    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', client)
    with pytest.raises(RuntimeError, match=r'results\[0\]\.reasoning is required'):
        AtomicQuestionsJudge().judge_questions('instruction', [], question_infos[:1])


def test_duplicate_input_ids_fail_before_request(monkeypatch, question_infos):
    client = Mock()
    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', client)
    with pytest.raises(RuntimeError, match='duplicate question_id'):
        AtomicQuestionsJudge().judge_questions('instruction', [], [question_infos[0]] * 2)
    client.assert_not_called()


@pytest.mark.parametrize('boxes,expected', [
    (None, []), ([], []), (FULL_FRAME, [FULL_FRAME]), ([FULL_FRAME], [FULL_FRAME]),
    ([[0, 0, 100, 100], [500, 500, 900, 900]], [[0, 0, 100, 100], [500, 500, 900, 900]]),
])
def test_localization_normalization(boxes, expected):
    row = {**_result('aq_one'), 'src_bbox': boxes, 'tgt_bbox': []}
    ok, result, error = AtomicQuestionsJudge._validate_results({'results': [row]}, ['aq_one'])
    assert ok, error
    assert result['results'] == [{**row, 'src_bbox': expected}]


@pytest.mark.parametrize('boxes', [
    [-1, 0, 100, 100], [0, 0, 1001, 1000], [0, 0, 0, 100],
    [False, 0, 100, 100], [0., 0, 100, 100],
])
def test_invalid_localization(boxes):
    row = {**_result('aq_one'), 'src_bbox': boxes}
    ok, result, error = AtomicQuestionsJudge._validate_results({'results': [row]}, ['aq_one'])
    assert not ok and result is None and 'src_bbox' in error
