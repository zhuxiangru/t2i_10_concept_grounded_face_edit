"""Offline checks for score-only evaluation and mode routing."""
import importlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
answers = importlib.import_module('src.orchestrator.atomic_answers_generator')
runner = importlib.import_module('src.orchestrator.run_one_sample')
judge = importlib.import_module('src.orchestrator.judge_one_pair')
Simple = answers.SimpleAtomicAnswersGenerator
USAGE = dict(correctness=True, edit_visual_quality=True, preserve_quality=True)
QUESTIONS = [dict(question_index=i, description='Preserved?', cep_usage=USAGE.copy())
             for i in (2, 1)]


class SimpleTest(unittest.TestCase):
    def test_score_validation(self):
        validate = Simple._validate_results
        self.assertTrue(validate({'results': [{'question_index': 1, 'quality_score': 0}]}, [1])[0])
        for score in (True, -1, 11, float('nan'), float('inf'), '9', None):
            with self.subTest(score=score):
                self.assertFalse(validate({'results': [{'question_index': 1, 'quality_score': score}]}, [1])[0])
        for rows in ([], [{'question_index': 2, 'quality_score': 9}],
                     [{'question_index': 1, 'quality_score': 9}] * 2):
            self.assertFalse(validate({'results': rows}, [1])[0])

    def test_initial_call_keeps_client_defaults_and_order(self):
        response = {'results': [{'question_index': 1, 'quality_score': 8},
                                {'question_index': 2, 'quality_score': 9}]}
        with patch.object(Simple, '_validate_image_paths', return_value=['source', 'target', 'chroma_change.jpg', 'overlay_brightness.jpg',
                                                                               'canny_overlay.jpg', 'overlay_color.jpg',
                                                                               'diff_heatmap.jpg', 'canny_black.jpg']), \
                patch.object(answers, 'call_mllm_refine', return_value=response) as call:
            result, passed, reason = Simple().generate_answers('edit', {}, QUESTIONS)
        self.assertTrue(passed, reason)
        self.assertEqual(result, [{'quality_score': 9, 'cep_usage': USAGE},
                                  {'quality_score': 8, 'cep_usage': USAGE}])
        call.assert_called_once()
        self.assertNotIn('max_web_retries', call.call_args.kwargs)
        self.assertNotIn('max_parse_retries', call.call_args.kwargs)
        self.assertEqual(call.call_args.kwargs['logger_stage'], 'generate_answers')

    def test_scoring_rules_preserved(self):
        original = answers.FullAtomicAnswersGenerator._ANSWER_PROMPT
        simple = Simple._ANSWER_PROMPT
        for start, end in [('For degree-sensitive questions', 'In visual_observation'),
                           ('Respect the authorized scope.', 'For questions about skin tone'),
                           ('Keeping content does not mean', 'For every fail or deduction'),
                           ('Image guide:', 'failure of the assigned requirement.')]:
            section = original[original.index(start):original.index(end, original.index(start))]
            self.assertIn(section, simple)

    def test_simple_pipeline_and_mode_isolation(self):
        with TemporaryDirectory() as directory, \
                patch.object(judge.AuxiliaryImageGenerator, 'generate_six_auxiliary_images', return_value={}), \
                patch.object(Simple, 'generate_answers', return_value=(
                    [{'quality_score': 9, 'cep_usage': USAGE}], True, '')) as generate, \
                patch.object(judge.FullAtomicAnswersGenerator, 'generate_answers', side_effect=AssertionError('full called')):
            sample = dict(uid='test', instruction='edit', src_path='source', tgt_paths=['target'])
            result, success, reason = runner.run_one_sample(
                sample, Path(directory), mode='simple', existing_question_infos=QUESTIONS)
            self.assertTrue(success, reason)
            self.assertEqual(result['best_qualified'], [0])
            self.assertIsNone(result['results'][0]['answer_review']['passed'])
            generate.assert_called_once()
            with self.assertRaises(ValueError):
                runner.run_one_sample(sample, Path(directory), existing_results=result['results'])


if __name__ == '__main__':
    unittest.main()
