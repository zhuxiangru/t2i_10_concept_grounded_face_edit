import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
stage = importlib.import_module('src.02_judge_image_quality')


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r) + '\n' for r in records))


class ImageQualityStreamingTest(unittest.TestCase):
    def test_same_uncached_image_is_judged_once_and_cross_subset_cache_is_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scan = root / 'scan'
            own = scan / 'own' / 'hc_labeled.jsonl'
            other = scan / 'other' / 'hc_labeled.jsonl'
            source = root / 'input.jsonl'
            info = {'is_portrait': True, 'aesthetic_score': 8, 'aesthetic_note': 'cached',
                    'portrait_note': 'person'}
            cached = {'uid': 'old', 'real_image_ref': 'cached.jpg',
                      'classify_info': {'in_taxonomy': True},
                      'real_image_ref_portrait_info': info}
            uid_cached = {'uid': 'uid-hit', 'real_image_ref': 'different.jpg',
                          'classify_info': {'in_taxonomy': True},
                          'real_image_ref_portrait_info': info, 'marker': 'uid-cache'}
            write(other, [cached, uid_cached])
            base = {'label': {'is_human_centric': True},
                    'classify_info': {'in_taxonomy': True},
                    'real_image_ref_info': {'size': {'short_side': 1024}, 'aesthetic_clipscore': 8}}
            records = [
                {**base, 'uid': 'cache-hit', 'real_image_ref': 'cached.jpg'},
                {**base, 'uid': 'uid-hit', 'real_image_ref': 'different.jpg'},
                {**base, 'uid': 'same-a', 'real_image_ref': 'uncached.jpg'},
                {**base, 'uid': 'same-b', 'real_image_ref': 'uncached.jpg'},
                {'uid': 'filtered', 'real_image_ref': 'filtered.jpg', 'label': {'is_human_centric': False}},
            ]
            write(source, records)
            calls = []
            fresh = {'is_portrait': False, 'aesthetic_score': 3,
                     'aesthetic_note': 'new result', 'portrait_note': 'not a portrait'}
            argv = ['02', '--input_file', str(source), '--input_image_dir', str(root),
                    '--output_file', str(own), '--output_scan_root', str(scan),
                    '--min_short_side', '512', '--min_aesthetic_clip', '5', '--worker', '2']
            with patch.object(sys, 'argv', argv), \
                    patch.object(stage, 'judge_one', side_effect=lambda path, engine: calls.append(path) or fresh):
                stage.main()
            saved = {r['uid']: r for r in (json.loads(line) for line in own.read_text().splitlines())}
            self.assertEqual(len(calls), 1)
            self.assertEqual(saved['cache-hit']['real_image_ref_portrait_info'], info)
            self.assertEqual(saved['uid-hit']['marker'], 'uid-cache')
            self.assertEqual(saved['uid-hit']['real_image_ref_portrait_info'], info)
            self.assertEqual(saved['same-a']['real_image_ref_portrait_info'], fresh)
            self.assertEqual(saved['same-b']['real_image_ref_portrait_info'], fresh)
            self.assertEqual(saved['filtered'], records[-1])
            self.assertFalse(list(own.parent.glob('*.pending_*.sqlite3')))

    def test_current_subset_complete_cache_overrides_cross_subset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scan = root / 'scan'
            own = scan / 'own' / 'hc_labeled.jsonl'
            other = scan / 'other' / 'hc_labeled.jsonl'
            image = 'shared.jpg'
            old = {'is_portrait': True, 'aesthetic_score': 5, 'aesthetic_note': 'old'}
            current = {'is_portrait': False, 'aesthetic_score': 9, 'aesthetic_note': 'current'}
            write(other, [{'uid': 'old', 'real_image_ref': image,
                           'real_image_ref_portrait_info': old}])
            write(own, [{'uid': 'current', 'real_image_ref': image,
                        'real_image_ref_portrait_info': current}])
            loaded = stage.load_subset_seen_imagepath2info(str(own), str(scan), needed_images={image})
            self.assertEqual(loaded[image]['real_image_ref_portrait_info'], current)


if __name__ == '__main__':
    unittest.main()
