"""Offline checks for optional auxiliary images; no model requests."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.orchestrator import atomic_answers_generator as answers
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.image_inputs import AUXILIARY_DESCRIPTIONS, normalize_auxiliary_tools
from src.orchestrator.judge_one_pair import SimpleJudgeOnePair
from src.orchestrator.run_one_sample import run_one_sample

QUESTIONS = [{"question_index": 1, "description": "Keep identity", "cep_usage": {
    "correctness": True, "edit_visual_quality": True, "preserve_quality": True}}]


class AuxiliaryToolsTest(unittest.TestCase):
    def test_selection_validation(self):
        self.assertEqual(normalize_auxiliary_tools(None), list(AUXILIARY_DESCRIPTIONS))
        self.assertEqual(normalize_auxiliary_tools([]), [])
        self.assertEqual(normalize_auxiliary_tools(['diff_heatmap', 'chroma_change']), ['chroma_change', 'diff_heatmap'])
        for invalid in ('diff_heatmap', ['unknown'], ['diff_heatmap'] * 2):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                normalize_auxiliary_tools(invalid)

    def test_paths_and_prompts_match_actual_images(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for tools in ([], ['diff_heatmap'], ['canny_black', 'chroma_change'], list(AUXILIARY_DESCRIPTIONS)):
                paths = {role: str(root / f'{role}.png') for role in ['source', 'target', *tools]}
                for path in paths.values():
                    Path(path).touch()
                for cls in (answers.FullAtomicAnswersGenerator, answers.SimpleAtomicAnswersGenerator):
                    generator = cls()
                    ordered = generator._validate_image_paths(paths)
                    expected = ['source', 'target', *normalize_auxiliary_tools(tools)]
                    self.assertEqual([Path(path).stem for path in ordered], expected)
                    prompt = generator.build_prompt('edit', QUESTIONS, ordered)
                    for index, role in enumerate(expected, 1):
                        self.assertIn(f'{index}. {role}:', prompt)
                    for missing in set(AUXILIARY_DESCRIPTIONS) - set(tools):
                        self.assertNotIn(f'{missing}:', prompt)
                    if not tools:
                        self.assertIn('No auxiliary images are supplied', prompt)
                        self.assertNotIn('Inspect chroma_change and overlay_brightness', prompt)
                    if len(tools) == 6:
                        self.assertEqual(prompt, generator.build_prompt('edit', QUESTIONS))
                with self.assertRaises(ValueError):
                    generator._validate_image_paths({'source': paths['source']})
                with self.assertRaises(ValueError):
                    generator._validate_image_paths({**paths, 'unknown': paths['source']})

    def test_generate_only_selected_tools(self):
        import numpy as np
        import cv2
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.png', root / 'target.png'
            cv2.imwrite(str(source), np.zeros((4, 4, 3), dtype=np.uint8))
            cv2.imwrite(str(target), np.zeros((4, 4, 3), dtype=np.uint8))
            generator = AuxiliaryImageGenerator(str(source), str(target), root / 'views')
            with patch.dict(generator._TOOLS, {name: unittest.mock.Mock(return_value=np.zeros((4, 4, 3), dtype=np.uint8)) for name in AUXILIARY_DESCRIPTIONS}):
                self.assertEqual(generator.generate_auxiliary_images([]), {})
                self.assertFalse(generator.auxiliary_image_dir.exists())
                result = generator.generate_auxiliary_images(['diff_heatmap'])
                self.assertEqual(list(result), ['diff_heatmap'])
                self.assertTrue(Path(result['diff_heatmap']).is_file())
                for name, tool in generator._TOOLS.items():
                    self.assertEqual(tool.call_count, int(name == 'diff_heatmap'))
                generator.generate_auxiliary_images(['diff_heatmap'])
                self.assertEqual(generator._TOOLS['diff_heatmap'].call_count, 1)

    def test_all_auxiliary_images_use_smaller_input_dimensions_and_replace_old_cache(self):
        import cv2
        import numpy as np
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.png', root / 'target.png'
            cv2.imwrite(str(source), np.full((80, 120, 3), 30, dtype=np.uint8))
            cv2.imwrite(str(target), np.full((60, 40, 3), 180, dtype=np.uint8))
            views = root / 'views'
            views.mkdir()
            cv2.imwrite(str(views / 'diff_heatmap.jpg'), np.zeros((80, 120, 3), dtype=np.uint8))

            paths = AuxiliaryImageGenerator(str(source), str(target), views).generate_six_auxiliary_images()

            self.assertEqual(list(paths), list(AUXILIARY_DESCRIPTIONS))
            for path in paths.values():
                image = cv2.imread(path, cv2.IMREAD_COLOR)
                self.assertEqual((image.shape[1], image.shape[0]), (40, 60))

    def test_simple_pipeline_sends_only_originals_once(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / 'source.png', root / 'target.png']
            for path in paths:
                path.touch()
            with patch.object(answers, 'call_mllm_refine', return_value={'results': [{'question_index': 1, 'quality_score': 9}]}) as call:
                result, success, reason = run_one_sample(
                    {'uid': 'test', 'instruction': 'edit', 'src_path': str(paths[0]), 'tgt_paths': [str(paths[1])]},
                    root / 'output', mode='simple', auxiliary_tools=[], existing_question_infos=QUESTIONS)
            self.assertTrue(success, reason)
            call.assert_called_once()
            self.assertEqual(call.call_args.kwargs['image_paths'], list(map(str, paths)))
            self.assertEqual(result['auxiliary_tools'], [])
            self.assertEqual(result['results'][0]['score']['E'], 0.9)
            self.assertFalse(list((root / 'output').rglob('*.jpg')))

    def test_simple_pair_partial_views(self):
        import numpy as np
        import cv2
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / 'source.png', root / 'target.png'
            for path in (source, target):
                cv2.imwrite(str(path), np.zeros((16, 16, 3), dtype=np.uint8))
            with patch.object(answers, 'call_mllm_refine', return_value={'results': [{'question_index': 1, 'quality_score': 8}]}) as call:
                result, success, reason = SimpleJudgeOnePair().judge_one_pair(
                    'edit', str(source), str(target), str(root / 'views'),
                    question_infos=QUESTIONS, auxiliary_tools=['diff_heatmap'])
            self.assertTrue(success, reason)
            self.assertEqual(list(result['image_paths']), ['source', 'target', 'diff_heatmap'])
            self.assertEqual(len(call.call_args.kwargs['image_paths']), 3)
            self.assertIn('3. diff_heatmap:', call.call_args.kwargs['prompt'])

    def test_full_review_and_revision_use_matching_prompt(self):
        generator = answers.FullAtomicAnswersGenerator()
        paths = ['source.png', 'target.png']
        questions = {1: QUESTIONS[0]}
        pending = {1: {'question_index': 1}}
        with patch.object(answers, 'call_mllm_refine', return_value={'answer_reviews': []}) as call:
            generator._review_answers('edit', paths, questions, pending, {}, [])
            self.assertIn('No auxiliary images are supplied', call.call_args.kwargs['prompt'])
        with patch.object(answers, 'call_mllm_refine', return_value={'results': [{'question_index': 1}]}) as call:
            generator._revise_failed_answers('edit', paths, questions, pending, {}, [])
            self.assertIn('No auxiliary images are supplied', call.call_args.kwargs['prompt'])


if __name__ == '__main__':
    unittest.main()
