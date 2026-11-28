"""Offline tests; no download, model calls, or production output writes."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from PIL import Image

MODULE = Path(__file__).resolve().parents[1] / 'src/imgedit/resolve_local_path.py'
SPEC = importlib.util.spec_from_file_location('imgedit_resolver', MODULE)
resolver = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(resolver)


class ImageResolutionTests(unittest.TestCase):
    def test_add_selects_target_as_real_image(self):
        local = {'src_image_ref': 'source_images/add/original.png',
                 'tgt_image_ref': ['target_images/add/result.png']}
        self.assertEqual(resolver.real_image_ref('add', local),
                         'target_images/add/result.png')
        self.assertEqual(resolver.real_image_ref('remove', local),
                         'source_images/add/original.png')
        self.assertIsNone(resolver.real_image_ref('add', dict(local, tgt_image_ref=[None])))
        self.assertIsNone(resolver.real_image_ref('add', dict(local, tgt_image_ref=[])))

    def test_file_checks_and_exact_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            actual = root / 'result_0.png'
            Image.new('RGB', (8, 8)).save(actual)
            receipt = {'size': actual.stat().st_size, 'sha256': resolver.digest(actual)}
            self.assertEqual(resolver.check_image(('result_0.png', receipt), root)[1], None)
            self.assertEqual(resolver.check_image(('result_1.png', receipt), root)[1], 'missing')
            self.assertEqual(resolver.check_image(('result_0.png', dict(receipt, size=1)), root)[1], 'size_mismatch')
            self.assertEqual(resolver.check_image(('result_0.png', dict(receipt, sha256='bad')), root)[1], 'sha256_mismatch')
            invalid = root / 'invalid.png'
            invalid.write_bytes(b'not an image')
            bad_receipt = {'size': invalid.stat().st_size, 'sha256': resolver.digest(invalid)}
            self.assertTrue(resolver.check_image(('invalid.png', bad_receipt), root)[1].startswith('invalid_image:'))

    def test_missing_turn_preserves_array_slots(self):
        local = {'turns': [
            {'turn_index': 0, 'input_images': [], 'output_images': []},
            {'turn_index': 1, 'input_images': ['source_images/a.png'], 'output_images': ['target_images/b.png']},
            {'turn_index': 2, 'input_images': ['source_images/c.png'], 'output_images': ['target_images/d.png']},
        ], 'intermediate_images': [None, 'target_images/b.png', 'target_images/d.png']}
        states = {'source_images/a.png': None, 'target_images/b.png': 'reported_missing',
                  'source_images/c.png': 'missing', 'target_images/d.png': None}
        result = resolver.resolve_tree(local, states, Path('/images'))
        self.assertEqual(result['turns'][0], local['turns'][0])
        self.assertEqual(result['turns'][1]['input_images'], ['source_images/a.png'])
        self.assertEqual(result['turns'][1]['output_images'], [None])
        self.assertEqual(result['turns'][2]['input_images'], [None])
        self.assertEqual(result['intermediate_images'], [None, None, 'target_images/d.png'])

    def test_unknown_reference_fails_instead_of_dropping_record(self):
        with self.assertRaises(ValueError):
            resolver.resolve_tree({'src_image_ref': 'source_images/unplanned.png'}, {}, Path('/images'))

    def test_action_mapping_keeps_plan_keys_but_writes_physical_path(self):
        mapper = lambda ref: ref.replace('source_images/', 'source_images/action/', 1)
        result = resolver.resolve_tree({'src_image_ref': 'source_images/frame.jpg'},
                                       {'source_images/frame.jpg': None}, Path('/images'), mapper)
        self.assertEqual(result['src_image_ref'], 'source_images/action/frame.jpg')


if __name__ == '__main__':
    unittest.main()
