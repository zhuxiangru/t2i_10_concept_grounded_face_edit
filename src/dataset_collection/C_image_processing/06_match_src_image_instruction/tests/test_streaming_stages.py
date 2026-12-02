import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(item) + '\n' for item in data))


def allow(records, *args, **kwargs):
    kept = [r for r in records if r['uid'] != 'filtered']
    filtered = [r for r in records if r['uid'] == 'filtered']
    return kept, filtered, {'total': len(records), 'passed': len(kept)}


class StreamingStagesTest(unittest.TestCase):
    def test_stage01_cross_subset_and_own_precedence(self):
        stage = importlib.import_module('src.01_classify_instruction_in_taxonomy')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_file, output = root/'input.jsonl', root/'scan'/'own'/'hc_labeled.jsonl'
            source = [{'uid': uid} for uid in ('complete', 'cross', 'todo', 'filtered')]
            write(input_file, source)
            info = {'in_taxonomy': True, 'categories': [], 'reason': 'ok'}
            write(root/'scan'/'other'/'hc_labeled.jsonl', [
                {'uid': 'complete', 'marker': 'cross', 'classify_info': info},
                {'uid': 'cross', 'marker': 'cross', 'classify_info': info}])
            write(output, [{'uid': 'complete', 'marker': 'own', 'classify_info': info}])
            argv = ['stage01', '--input_file', str(input_file), '--output_file', str(output),
                    '--output_scan_root', str(root/'scan'), '--min_short_side', '512',
                    '--min_aesthetic_clip', '5', '--batch_size', '2', '--worker', '1']
            def classify(batch, engine):
                return [{**r, 'classify_info': info} for r in batch]
            with patch.object(sys, 'argv', argv), patch.object(stage, 'filter_records', side_effect=allow), \
                    patch.object(stage, 'classify_batch', side_effect=classify):
                stage.main()
            saved = {r['uid']: r for r in rows(output)}
            self.assertEqual(saved['complete']['marker'], 'own')
            self.assertEqual(saved['cross']['marker'], 'cross')
            self.assertEqual(saved['filtered'], source[-1])
            self.assertIn('classify_info', saved['todo'])
            self.assertFalse(list(output.parent.glob('*.pending_*.jsonl')))

    def test_stage03_and_04_resume(self):
        for number, module_name, field in (
            ('03', 'src.03_classify_image_in_taxonomy', 'image_in_taxonomy'),
            ('04', 'src.04_judge_and_fix_forward', 'forward_info')):
            with self.subTest(stage=number), tempfile.TemporaryDirectory() as directory:
                stage = importlib.import_module(module_name)
                root = Path(directory)
                input_file, output = root/'input.jsonl', root/'output.jsonl'
                source = [{'uid': 'complete', 'real_image_ref': 'a.png'},
                          {'uid': 'todo', 'real_image_ref': 'b.png', 'instructions': ['change'],
                           'classify_info': {'categories': [{'category': 'face'}]}},
                          {'uid': 'filtered'}]
                write(input_file, source)
                old = {'in_taxonomy': True} if number == '03' else {
                    'summary': {'instruction': 'old', 'forward_verdict': 'pass'}}
                write(output, [{**source[0], field: old}])
                argv = [module_name, '--input_file', str(input_file), '--output_file', str(output),
                        '--input_image_dir', directory, '--min_short_side', '512',
                        '--min_aesthetic_clip', '5', '--min_aesthetic_portrait', '6']
                if number == '03':
                    argv += ['--worker', '1']
                    worker_patch = patch.object(stage, 'judge_one', return_value={'in_taxonomy': True})
                else:
                    argv += ['--workers', '1']
                    worker_patch = patch.object(stage, 'process_one_record', return_value={
                        'summary': {'instruction': 'new', 'forward_verdict': 'pass', 'fix_attempts': 0}})
                with patch.object(sys, 'argv', argv), patch.object(stage, 'filter_records', side_effect=allow), worker_patch:
                    stage.main()
                saved = {r['uid']: r for r in rows(output)}
                self.assertEqual(saved['complete'][field], old)
                self.assertIn(field, saved['todo'])
                self.assertEqual(saved['filtered'], source[-1])
                self.assertFalse(list(root.glob('*.pending_*.jsonl')))


if __name__ == '__main__':
    unittest.main()
