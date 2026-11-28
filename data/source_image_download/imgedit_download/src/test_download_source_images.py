"""Offline checks; run with bash scripts/test_download_source_images.sh."""
import io
from contextlib import redirect_stdout, ExitStack
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import download_source_images as downloader

from download_source_images import SplitReader, extract_group, safe_ref, sha256


class SourceDownloadTests(unittest.TestCase):
    def cleanup_fixture(self, root, missing=False):
        archives, images, logs = root/'archives', root/'images', root/'logs'
        archives.mkdir(); logs.mkdir()
        archive = archives/'sample.tar.split.000'
        with tarfile.open(archive, 'w') as tar:
            info = tarfile.TarInfo('source.png'); info.size = 5
            tar.addfile(info, io.BytesIO(b'image'))
        need = root/'need.jsonl'
        refs = ['source.png', 'missing.png'] if missing else ['source.png']
        need.write_text(''.join(json.dumps({'src_image_ref':r,'tar_member':r})+'\n' for r in refs))
        entry = {'path':'Singleturn/'+archive.name,'size':archive.stat().st_size,
                 'lfs':{'oid':sha256(archive)},'url':'https://example.invalid/archive'}
        group = {'name':'sample','need_file':str(need),'need_sha256':sha256(need),
                 'unique_images':len(refs),'archive_bytes':entry['size'],'parts':[entry]}
        plan = root/'plan.json'
        plan.write_text(json.dumps({'groups':[group],'archive_bytes':entry['size'],
                                   'records':len(refs),'unique_images':len(refs)}))
        stack = ExitStack()
        for name, value in {'ROOT':root,'ARCHIVES':archives,'IMAGES':images,'LOGS':logs,'PLAN':plan}.items():
            stack.enter_context(patch.object(downloader,name,value))
        return stack, group, archive, images, logs

    def test_cleanup_and_restart_skip_without_redownload(self):
        with tempfile.TemporaryDirectory() as directory:
            stack, group, archive, images, logs = self.cleanup_fixture(Path(directory))
            with stack, patch.object(downloader, 'fetch_part') as fetch:
                downloader.run_download(1, cleanup_archives=True)
                self.assertFalse(archive.exists())
                self.assertEqual((images/'source.png').read_bytes(), b'image')
                downloader.run_download(1, cleanup_archives=True)
                fetch.assert_not_called()
                with redirect_stdout(io.StringIO()) as output:
                    downloader.status()
                state = json.loads(output.getvalue())
                self.assertEqual(state['local_archive_bytes'], 0)
                self.assertEqual(state['remaining_archive_bytes'], 0)
                self.assertEqual(state['downloaded_archive_bytes'], group['archive_bytes'])
                (images/'source.png').unlink()
                self.assertFalse(downloader.completed_images(group))
                with redirect_stdout(io.StringIO()) as output:
                    downloader.status()
                self.assertEqual(json.loads(output.getvalue())['remaining_archive_bytes'], group['archive_bytes'])

    def test_missing_images_preserve_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            stack, group, archive, images, logs = self.cleanup_fixture(Path(directory), missing=True)
            with stack:
                with self.assertRaises(SystemExit):
                    downloader.run_download(1, cleanup_archives=True)
                self.assertTrue(archive.exists())
                with self.assertRaises(RuntimeError): downloader.cleanup_group(group)
                self.assertTrue(archive.exists())

    def test_cleanup_refuses_changed_images_or_need_list(self):
        with tempfile.TemporaryDirectory() as directory:
            stack, group, archive, images, logs = self.cleanup_fixture(Path(directory))
            with stack:
                downloader.extract_group(group)
                (images/'source.png').write_bytes(b'bad')
                with self.assertRaises(RuntimeError): downloader.cleanup_group(group)
                self.assertTrue(archive.exists())
                (images/'source.png').write_bytes(b'image')
                Path(group['need_file']).write_text('{}\n')
                with self.assertRaises(RuntimeError): downloader.cleanup_group(group)
                self.assertTrue(archive.exists())

    def test_interrupted_cleanup_can_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            stack, group, archive, images, logs = self.cleanup_fixture(Path(directory))
            with stack:
                downloader.extract_group(group)
                with patch.object(Path, 'unlink', side_effect=OSError('simulated interruption')):
                    with self.assertRaises(OSError): downloader.cleanup_group(group)
                self.assertTrue(downloader.completed_images(group))
                self.assertTrue(archive.exists())
                downloader.run_download(1, cleanup_archives=True)
                self.assertFalse(archive.exists())

    def test_default_retains_archives_and_legacy_receipt_is_not_trusted(self):
        with tempfile.TemporaryDirectory() as directory:
            stack, group, archive, images, logs = self.cleanup_fixture(Path(directory))
            with stack:
                downloader.run_download(1)
                self.assertTrue(archive.exists())
                (logs/'sample.images.json').unlink()
                self.assertFalse(downloader.completed_images(group))
                downloader.run_download(1, cleanup_archives=True)
                self.assertFalse(archive.exists())

    def test_archive_verification_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archives, logs = root/'archives', root/'logs'
            archives.mkdir(); logs.mkdir()
            partial = archives/'sample.tar.split.000.partial'
            partial.write_bytes(b'valid archive bytes')
            entry = {'path':'Singleturn/sample.tar.split.000', 'size':partial.stat().st_size,
                     'lfs':{'oid':sha256(partial)}, 'url':'https://example.invalid/pinned-file'}
            with patch.object(downloader,'ARCHIVES',archives), patch.object(downloader,'LOGS',logs):
                progress=io.StringIO()
                with patch.object(downloader.subprocess,'Popen') as spawn, redirect_stdout(progress):
                    proc=spawn.return_value.__enter__.return_value
                    proc.wait.return_value=0
                    proc.poll.return_value=0
                    self.assertTrue(downloader.download_part(entry))
                    self.assertIn('--continue',spawn.call_args.args[0])
                    self.assertEqual(spawn.call_args.args[0][-1],entry['url'])
                    self.assertNotIn('start_new_session',spawn.call_args.kwargs)
                self.assertIn('100.0%',progress.getvalue())
                self.assertIn('MiB/s',progress.getvalue())
                self.assertIn('ETA',progress.getvalue())
                final=archives/'sample.tar.split.000'
                self.assertTrue(final.exists())
                self.assertFalse(partial.exists())
                with patch.object(downloader.subprocess,'Popen') as spawn:
                    self.assertTrue(downloader.download_part(entry))
                    spawn.assert_not_called()
                final.write_bytes(b'wrong archive bytes')
                self.assertFalse(downloader.download_part(entry))
                state=json.loads((logs/'sample.tar.split.000.status.json').read_text())
                self.assertEqual(state['status'],'failed')
                self.assertIn('SHA-256',state['error'])

    def test_stop_terminates_transfer_and_preserves_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            partial=Path(directory)/'sample.partial'
            partial.write_bytes(b'keep this progress')
            entry={'size':100,'url':'https://example.invalid/pinned-file'}
            with patch.object(downloader.subprocess,'Popen') as spawn:
                proc=spawn.return_value.__enter__.return_value
                proc.poll.return_value=None
                proc.wait.return_value=0
                downloader.STOP.set()
                try:
                    with self.assertRaises(InterruptedError):
                        downloader.fetch_part(entry,partial,io.StringIO())
                    proc.terminate.assert_called_once()
                    self.assertEqual(partial.read_bytes(),b'keep this progress')
                finally:
                    downloader.STOP.clear()

    def test_split_reader_seek_and_cross_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = bytes(range(251)) * 51
            paths = []
            start = 0
            for i, end in enumerate([513, 1691, len(payload)]):
                path = root / str(i)
                path.write_bytes(payload[start:end])
                paths.append(path)
                start = end
            with SplitReader(paths) as reader:
                self.assertEqual(reader.read(), payload)
                reader.seek(500)
                self.assertEqual(reader.read(2000), payload[500:2500])
                reader.seek(-37, 2)
                self.assertEqual(reader.read(100), payload[-37:])
                self.assertEqual(reader.read(10), b'')

    def test_extract_only_sources_and_report_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = io.BytesIO()
            expected = b'source-image' * 200
            with tarfile.open(fileobj=payload, mode='w') as tar:
                for name, data in [('./results/id/original.png', expected),
                                   ('results/id/edited.png', b'not-requested'),
                                   ('part1/frame.jpg', b'frame')]:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
            raw = payload.getvalue()
            parts = []
            for i, chunk in enumerate([raw[:1025], raw[1025:]]):
                name = f'test.tar.split.{i:03d}'
                (root/name).write_bytes(chunk)
                parts.append({'path':'Singleturn/'+name})
            rows = [
                {'src_image_ref':'replace/id/original.png','tar_member':'results/id/original.png','uids':['one']},
                {'src_image_ref':'frame.jpg','tar_member':'part1/frame.jpg','uids':['two','three']},
                {'src_image_ref':'absent.png','tar_member':'absent.png','uids':['four']},
            ]
            need=root/'need.jsonl'
            need.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            group={'name':'test','need_file':str(need),'need_sha256':sha256(need),'parts':parts}
            images, logs = root/'images', root/'logs'
            first=extract_group(group,root,images,logs)
            self.assertEqual(first['new_images'],2)
            self.assertEqual(first['missing_images'],1)
            self.assertEqual((images/'replace/id/original.png').read_bytes(),expected)
            self.assertEqual((images/'frame.jpg').read_bytes(),b'frame')
            self.assertEqual(len(list(images.rglob('*.png'))),1)
            self.assertFalse((images/'results/id/edited.png').exists())
            second=extract_group(group,root,images,logs)
            self.assertEqual(second['reused_images'],2)
            self.assertEqual(second['new_images'],0)
            self.assertEqual(json.loads((logs/'test.missing.jsonl').read_text())['src_image_ref'],'absent.png')
            (images/'frame.jpg').write_bytes(b'bad')
            third=extract_group(group,root,images,logs)
            self.assertEqual(third['new_images'],1)
            self.assertEqual((images/'frame.jpg').read_bytes(),b'frame')

    def test_reference_safety(self):
        for ref in ['/etc/passwd','../x','x/../../y','x\\y','']:
            with self.assertRaises(ValueError): safe_ref(ref)
        self.assertEqual(safe_ref('./results/x/original.png'),'results/x/original.png')


if __name__=='__main__': unittest.main()
