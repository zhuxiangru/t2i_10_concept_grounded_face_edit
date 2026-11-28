"""Offline integration tests for paired extraction and archive cleanup."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import download_image_pairs as pairs


def single(uid='one', target='g/result.png'):
    return dict(uid=uid, relation='single', instructions=['Edit the person'],
                src_image_ref='g/original.png', tgt_image_ref=[target],
                label={'is_human_centric':True}, source_info={})


def sequential():
    turns = [dict(prompt='Keep warm colors', input_images=[], output_images=[]),
             dict(prompt='Change coat', input_images=['g/origin_0.png'], output_images=['g/result_0.png']),
             dict(prompt='Undo and recolor', input_images=['g/origin_1.png'], output_images=['g/result_1.png'])]
    return dict(uid='sequence', relation='sequential', instructions=[t['prompt'] for t in turns],
                src_image_ref='g/origin_0.png', tgt_image_ref=[],
                intermediate_images=[None,'g/result_0.png','g/result_1.png'],
                final_image_ref='g/result_1.png', source_info={'raw':{'data':turns}},
                label={'is_human_centric':True})


class PairTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name, value in dict(ROOT=root, ARCHIVES=root/'archives', OUTPUT=root/'outputs',
                                LOGS=root/'logs/pairs', PLAN=root/'plan.json').items():
            self.stack.enter_context(patch.object(pairs, name, value))
        # transport globals are assigned by run_download; restore after each test.
        self.stack.enter_context(patch.object(pairs.transport, 'ARCHIVES', pairs.ARCHIVES))
        self.stack.enter_context(patch.object(pairs.transport, 'LOGS', pairs.LOGS))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        pairs.STOP.clear()
        self.addCleanup(pairs.STOP.clear)
        pairs.ARCHIVES.mkdir(parents=True)
        self.root = root

    def fixture(self, records, absent=(), extra=None):
        mapped, needed = [], {}
        for record in records:
            output, refs = pairs.local_record(record)
            mapped.append(output)
            for path, ref in refs.items():
                needed.setdefault(ref, []).append(path)
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w') as tar:
            for ref in list(needed) + (['g/unwanted.png'] if extra is None else extra):
                if ref in absent:
                    continue
                data = ('image:' + ref).encode()
                info = tarfile.TarInfo('./'+ref)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        raw = payload.getvalue()
        parts = []
        # Split inside the first image to exercise cross-part reads.
        for i, chunk in enumerate([raw[:520], raw[520:]]):
            path = pairs.ARCHIVES/f'g.tar.split.{i:03d}'
            path.write_bytes(chunk)
            parts.append(dict(path='Singleturn/'+path.name, size=len(chunk),
                              lfs={'oid':pairs.sha256(path)}, url='https://example.invalid/archive'))
        need, recs = self.root/'need.jsonl', self.root/'records.jsonl'
        pairs.write_jsonl(need, (dict(member=m, paths=sorted(set(p))) for m,p in needed.items()))
        pairs.write_jsonl(recs, mapped)
        group = dict(name='g', need_file=str(need), need_sha256=pairs.sha256(need),
                     records_file=str(recs), records_sha256=pairs.sha256(recs), records=len(records),
                     parts=parts, archive_bytes=len(raw), unique_images=sum(len(set(p)) for p in needed.values()))
        pairs.atomic_json(pairs.PLAN, dict(schema_version=2, groups=[group], records=len(records),
                         source_images=len({p for ps in needed.values() for p in ps if p.startswith('source_images/')}),
                         target_images=len({p for ps in needed.values() for p in ps if p.startswith('target_images/')}),
                         archive_bytes=len(raw)))
        return group

    def test_multiple_targets_shared_source_cleanup_and_resume(self):
        group = self.fixture([single(), single('two','g/second.png')])
        with patch.object(pairs.transport, 'fetch_part') as fetch:
            pairs.run_download()
            fetch.assert_not_called()
            self.assertFalse(any(pairs.ARCHIVES.iterdir()))
            self.assertEqual(len(list((pairs.OUTPUT/'source_images').rglob('*.png'))), 1)
            self.assertEqual(len(list((pairs.OUTPUT/'target_images').rglob('*.png'))), 2)
            self.assertFalse((pairs.OUTPUT/'target_images/g/unwanted.png').exists())
            rows = list(pairs.read_jsonl(pairs.output_records(group)))
            self.assertEqual([r['uid'] for r in rows], ['one','two'])
            pairs.run_download()
            fetch.assert_not_called()
        with redirect_stdout(io.StringIO()) as out:
            pairs.status()
        state = json.loads(out.getvalue())
        self.assertEqual(state['remaining_archive_bytes'], 0)
        self.assertEqual(state['local_archive_bytes'], 0)

    def test_multiturn_preserves_inputs_outputs_and_empty_turn(self):
        original = sequential()
        group = self.fixture([original])
        pairs.run_download()
        row = list(pairs.read_jsonl(pairs.output_records(group)))[0]
        for key, value in original.items():
            self.assertEqual(row[key], value)
        self.assertEqual(row['local_images']['intermediate_images'][0], None)
        self.assertEqual([t['turn_index'] for t in row['local_images']['turns']], [0,1,2])
        self.assertEqual(row['local_images']['turns'][0]['input_images'], [])
        self.assertTrue((pairs.OUTPUT/'source_images/g/origin_1.png').is_file())
        self.assertTrue((pairs.OUTPUT/'target_images/g/result_0.png').is_file())
        self.assertTrue((pairs.OUTPUT/'target_images/g/result_1.png').is_file())

    def test_missing_target_retains_all_archives_and_reports(self):
        group = self.fixture([single()], absent=['g/result.png'])
        with self.assertRaises(SystemExit):
            pairs.run_download()
        self.assertEqual(len(list(pairs.ARCHIVES.iterdir())), 2)
        self.assertFalse(pairs.output_records(group).exists())
        missing = list(pairs.read_jsonl(pairs.LOGS/'g.missing.jsonl'))
        self.assertEqual(missing[0]['paths'], ['target_images/g/result.png'])
        with self.assertRaises(RuntimeError): pairs.cleanup_group(group)

    def test_same_size_corruption_and_modified_records_block_deletion(self):
        group = self.fixture([single()])
        pairs.run_download(cleanup=False)
        target = pairs.OUTPUT/'target_images/g/result.png'
        content = target.read_bytes()
        target.write_bytes(b'x'*len(content))
        with self.assertRaises(RuntimeError): pairs.cleanup_group(group)
        target.write_bytes(content)
        output = pairs.output_records(group)
        output.write_text('{}\n')
        with self.assertRaises(RuntimeError): pairs.cleanup_group(group)
        self.assertEqual(len(list(pairs.ARCHIVES.iterdir())), 2)

    def test_partial_cleanup_restarts_without_redownload(self):
        group = self.fixture([single()])
        pairs.run_download(cleanup=False)
        (pairs.ARCHIVES/Path(group['parts'][0]['path']).name).unlink()
        with patch.object(pairs.transport, 'fetch_part') as fetch:
            pairs.run_download()
            fetch.assert_not_called()
        self.assertFalse(any(pairs.ARCHIVES.iterdir()))

    def test_archived_group_stays_complete_without_redownload(self):
        group = self.fixture([single()])
        pairs.run_download(cleanup=False)
        archived = self.root / 'archive/outputs'
        archived.mkdir(parents=True)
        for role in ('source_images', 'target_images', 'records'):
            shutil.move(str(pairs.OUTPUT / role), str(archived / role))
        self.assertTrue(pairs.check_complete(group))
        self.assertEqual(pairs.output_records(group), archived / 'records/g.jsonl')
        with patch.object(pairs.transport, 'fetch_part') as fetch:
            pairs.run_download()
            fetch.assert_not_called()
        with redirect_stdout(io.StringIO()) as out:
            pairs.status()
        self.assertEqual(json.loads(out.getvalue())['groups_complete'], 1)

    def test_invalid_archive_checksum_preserves_both_parts(self):
        group = self.fixture([single()])
        path = pairs.ARCHIVES/Path(group['parts'][1]['path']).name
        path.write_bytes(b'X'*path.stat().st_size)
        with self.assertRaises(SystemExit): pairs.run_download()
        self.assertEqual(len(list(pairs.ARCHIVES.iterdir())), 2)
        self.assertFalse(pairs.output_records(group).exists())

    def test_legacy_downloader_lock_blocks_pair_job(self):
        self.fixture([single()])
        with pairs.lock_file(pairs.ROOT/'logs/source_images/manager.lock'):
            with self.assertRaises(RuntimeError): pairs.run_download()
        self.assertEqual(len(list(pairs.ARCHIVES.iterdir())), 2)

    def test_sequence_requires_raw_turns_and_order(self):
        record = sequential()
        record['instructions'].reverse()
        with self.assertRaises(ValueError): pairs.local_record(record)

    def test_verified_multiturn_archive_prefix(self):
        group, member = pairs.archive_member('results_content_understanding_part2/id/result_1.png')
        self.assertEqual(group, 'results_content_understanding_part2')
        self.assertEqual(member, 'mnt/data/lzj/codes/shitedit_comfyui/results_content_understanding_part2/id/result_1.png')

    def test_flat_action_paths_use_action_subdirectory(self):
        self.assertEqual(pairs.physical_ref('source_images/frame.jpg'),
                         'source_images/action/frame.jpg')
        self.assertEqual(pairs.physical_ref('target_images/frame.jpg'),
                         'target_images/action/frame.jpg')
        self.assertEqual(pairs.physical_ref('source_images/replace/id/original.png'),
                         'source_images/replace/id/original.png')

    def test_repair_invalidates_old_published_records(self):
        group = self.fixture([single()])
        pairs.run_download(cleanup=False)
        self.assertTrue(pairs.output_records(group).exists())
        pairs.STOP.set()
        with self.assertRaises(InterruptedError): pairs.extract_group(group)
        self.assertFalse(pairs.output_records(group).exists())
        self.assertTrue((pairs.LOGS/'g.previous_records.jsonl').exists())
        record = sequential(); record['source_info'] = {}
        with self.assertRaises(ValueError): pairs.local_record(record)

    def test_source_only_receipt_cannot_authorize_cleanup(self):
        group = self.fixture([single()])
        pairs.atomic_json(pairs.LOGS/'g.complete.json', dict(status='complete', ready_images=1))
        self.assertFalse(pairs.check_complete(group))
        with self.assertRaises(RuntimeError): pairs.cleanup_group(group)


if __name__ == '__main__':
    unittest.main()
