"""Sample orchestration, selection and failures; integration cases use real images."""
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from src.orchestrator import atomic_questions_judge
from src.orchestrator.atomic_questions_generator import AtomicQuestionGenerator
from src.orchestrator.atomic_questions_judge import AtomicQuestionsJudge
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.judge_one_sample import JudgeOne
from src.orchestrator.rubric_aggregator import RubricAggregator


def test_judge_one_image_forwards_configuration_and_keeps_zero(monkeypatch, question_infos):
    question_infos = question_infos[:1]
    logger = object()
    rows = [{**question_infos[0], 'quality_score': 0}]

    def answer(judge, instruction, image_paths, questions):
        assert judge.engine == 'judge-test' and judge.interaction_logger is logger
        assert instruction == 'instruction' and image_paths == ['source', 'target']
        assert questions is question_infos
        return rows

    monkeypatch.setattr(AtomicQuestionsJudge, 'judge_questions', answer)
    result, score = JudgeOne(judge_engine='judge-test', interaction_logger=logger).judge_one_image(
        'instruction', question_infos, ['source', 'target'],
    )
    assert result is rows
    assert score == {'Q': False, 'H': False, 'E': 0.0, 'P': None}


def test_judge_one_image_propagates_request_failure(monkeypatch, question_infos):
    monkeypatch.setattr(AtomicQuestionsJudge, 'judge_questions', Mock(side_effect=RuntimeError('timed out')))
    with pytest.raises(RuntimeError, match='timed out'):
        JudgeOne().judge_one_image('instruction', question_infos, ['source', 'target'])


@pytest.fixture
def prepared_sample(monkeypatch, question_infos):
    """Replace question/image preparation for selection tests only."""
    generator = Mock(return_value=(question_infos, {"status": "pass", "revisions": 0, "issues": []}))
    monkeypatch.setattr(AtomicQuestionGenerator, 'determine_atomic_questions', generator)
    monkeypatch.setattr(AuxiliaryImageGenerator, 'generate_six_auxiliary_images', Mock(return_value=['aux'] * 6))
    return generator


def test_sample_reuses_questions_and_selects_by_qhep(monkeypatch, question_infos, prepared_sample):
    scores = {
        'gen1': {'Q': False, 'H': True, 'E': 0.99, 'P': 1.0},
        'gen2': {'Q': True, 'H': True, 'E': 0.88, 'P': 0.85},
        'gen3': {'Q': True, 'H': True, 'E': 0.86, 'P': 0.99},
        'gen4': {'Q': True, 'H': True, 'E': 0.90, 'P': 0.75},
    }
    judged = []

    def judge_image(self, instruction, questions, paths, Q_threshold, H_threshold):
        assert questions is question_infos
        assert instruction == 'instruction' and (Q_threshold, H_threshold) == (6.5, 7.5)
        judged.append(paths[1])
        return [], scores[paths[1]]

    monkeypatch.setattr(JudgeOne, 'judge_one_image', judge_image)
    results, best, review = JudgeOne().judge_one_sample(
        'instruction', 'source', list(scores), list(scores), 6.5, 7.5,
    )
    prepared_sample.assert_called_once_with('instruction', 'source')
    assert judged == list(scores)
    assert best == 'gen2'
    assert review == {"status": "pass", "revisions": 0, "issues": []}
    assert results == [
        {'results': [], 'score': score, 'image_paths': ['source', target, *['aux'] * 6]}
        for target, score in scores.items()
    ]


@pytest.mark.parametrize('usage,scores,winner', [
    ((False, True, False), (5, 8), 'target_b'),
    ((False, True, False), (5, 5), None),
    ((True, False, False), (6, 8), 'target_b'),
    ((True, False, False), (6, 6), None),
    ((True, False, True), (6, 8), 'target_b'),
    ((False, True, False), (8, 8), 'target_a'),
])
def test_selection_gates_missing_ep_and_ties(monkeypatch, question_infos, prepared_sample, usage, scores, winner):
    del question_infos[1:]
    question = question_infos[0]
    question['hep_usage'] = dict(zip(
        ('correctness_hard_gate', 'edit_visual_quality', 'preserve_quality'), usage, strict=True,
    ))
    targets = ['target_a', 'target_b']

    def answer(self, instruction, paths, questions):
        return [{**question, 'quality_score': scores[targets.index(paths[1])]}]

    monkeypatch.setattr(AtomicQuestionsJudge, 'judge_questions', answer)
    results, best, review = JudgeOne().judge_one_sample('instruction', 'source', targets, ['aux_a', 'aux_b'])
    assert best == winner
    if usage == (True, False, False):
        assert all(entry['score']['E'] is None and entry['score']['P'] is None for entry in results)
        assert [entry['score']['H'] for entry in results] == [score >= 7 for score in scores]


@pytest.mark.parametrize('scores,epsilon', [
    ([0.8], 0.02), ([0.89, 0.9], 0.02),
    ([0.7, 0.8, 0.85, 0.88, 0.9], 0.08), ([0.6, 0.7, 0.8, 0.9, 1.0], 0.1),
])
def test_selection_epsilon_keeps_iqr_bounds(scores, epsilon):
    assert JudgeOne.compute_epsilon_E(scores) == pytest.approx(epsilon)


@pytest.fixture
def case(tmp_path, monkeypatch, question_infos):
    source, target = tmp_path / 'source.png', tmp_path / 'target.png'
    image = np.full((64, 96, 3), 90, dtype=np.uint8)
    assert cv2.imwrite(str(source), image)
    image[20:40, 20:40] = (20, 50, 200)
    assert cv2.imwrite(str(target), image)
    monkeypatch.setattr(AtomicQuestionGenerator, 'determine_atomic_questions',
                        Mock(return_value=(question_infos, {"status": "pass", "revisions": 0, "issues": []})))
    return {'instruction': 'Recolor the patch', 'src_path': str(source), 'tgt_paths': [str(target)],
            'auxiliary_image_dirs': [str(tmp_path / 'outputs')]}


def test_real_auxiliary_paths_reach_judge_and_saved_results(case, monkeypatch, question_infos):
    def answer(**kwargs):
        paths = kwargs['image_paths']
        assert paths[:2] == [case['src_path'], case['tgt_paths'][0]]
        assert [Path(path).stem for path in paths[2:]] == [
            'chroma_change', 'overlay_brightness', 'canny_overlay', 'overlay_color', 'diff_heatmap', 'canny_black',
        ]
        assert all(cv2.imread(path) is not None and path not in kwargs['prompt'] for path in paths)
        response = {'results': [
            {'question_id': question_id, 'quality_score': 8, 'status': 'pass', 'confidence': 'certain',
             'src_bbox': [[0, 0, 1000, 1000]], 'tgt_bbox': [[0, 0, 1000, 1000]],
             'visual_observation': 'The requested content is visible.', 'reasoning': 'The images support this answer.'}
            for question_id in kwargs['kwargs']['expected_ids']
        ]}
        ok, result, error = kwargs['post_verification_func'](response, **kwargs['kwargs'])
        assert ok, error
        return result

    client = Mock(side_effect=answer)
    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', client)
    results, best, review = JudgeOne().judge_one_sample(**case)
    client.assert_called_once()
    assert best == case['tgt_paths'][0]
    assert results[0]['score'] == {'Q': True, 'H': True, 'E': 0.8, 'P': 0.8}
    assert results[0]['image_paths'] == client.call_args.kwargs['image_paths']
    assert [row['question_id'] for row in results[0]['results']] == [q['question_id'] for q in question_infos]


@pytest.mark.parametrize('failure', ['generation', 'request', 'coverage'])
def test_failures_stop_before_aggregation(case, monkeypatch, failure):
    client, aggregate = Mock(), Mock()
    monkeypatch.setattr(RubricAggregator, 'hep_aggregate', aggregate)
    if failure == 'generation':
        monkeypatch.setattr(AuxiliaryImageGenerator, '_generate_auxiliary_image', Mock(side_effect=RuntimeError('tool failed')))
    elif failure == 'request':
        client.side_effect = TimeoutError('request failed')
    else:
        def incomplete(**kwargs):
            ok, _, error = kwargs['post_verification_func']({'results': []}, **kwargs['kwargs'])
            assert not ok
            raise RuntimeError(error)
        client.side_effect = incomplete
    monkeypatch.setattr(atomic_questions_judge, 'call_mllm_refine', client)
    with pytest.raises(TimeoutError if failure == 'request' else RuntimeError):
        JudgeOne().judge_one_sample(**case)
    assert client.call_count == (0 if failure == 'generation' else 1)
    aggregate.assert_not_called()
