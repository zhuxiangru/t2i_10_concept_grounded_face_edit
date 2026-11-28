"""Offline regression tests for the independent 03 and legacy migration."""
import ast
import copy
import importlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

stage = importlib.import_module('src.03_classify_image_in_taxonomy')
common = stage
migration = importlib.import_module('scripts.migrate_image_in_taxonomy')


def record(uid):
    return {'uid': uid, 'real_image_ref': 'face.jpg', 'instructions': ['edit'],
            'label': {'is_human_centric': True},
            'real_image_ref_info': {'size': {'short_side': 1024}, 'aesthetic_clipscore': 7},
            'classify_info': {'in_taxonomy': True, 'categories': [{'category': 'face_editing'}]},
            'real_image_ref_portrait_info': {'is_portrait': True, 'aesthetic_score': 7}}


class CheckpointTest(unittest.TestCase):
    def test_interruption_resume_and_upstream_immutability(self):
        rows = [record(str(i)) for i in range(4)]
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'in.jsonl', Path(directory) / 'out.jsonl'
            source.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            def invoke(call):
                argv = ['03', '--input_file', str(source), '--output_file', str(target),
                        '--input_image_dir', directory, '--engine', 'test', '--worker', '1',
                        '--min_short_side', '512', '--min_aesthetic_clip', '5',
                        '--min_aesthetic_portrait', '6']
                with patch('sys.argv', argv), patch.object(stage, 'call_mllm_refine', call), \
                        patch.object(stage, 'as_completed', lambda futures: iter(futures)):
                    stage.main()
            calls = []

            def interrupted(**kwargs):
                calls.append(kwargs)
                if len(calls) == 3:
                    raise KeyboardInterrupt()
                return [{'category': 'face_editing', 'in_taxonomy': len(calls) == 1, 'reason': 'test'}]

            with self.assertRaises(KeyboardInterrupt):
                invoke(interrupted)
            self.assertEqual(len(list(common.load_jsonl_records(target))), 2)
            calls.clear()

            def success(**kwargs):
                calls.append(kwargs)
                return [{'category': 'face_editing', 'in_taxonomy': True, 'reason': 'visible'}]

            invoke(success)
            self.assertEqual(len(calls), 2)
            output = list(common.load_jsonl_records(target))
            self.assertEqual(len(output), 4)
            output.sort(key=lambda r: r['uid'])
            self.assertIs(output[1]["image_in_taxonomy"]['in_taxonomy'], False)
            for original, saved in zip(rows, output):
                saved.pop("image_in_taxonomy", None)
                self.assertEqual(original, saved)
            calls.clear()
            invoke(success)
            self.assertEqual(len(calls), 0)

    def test_error_is_retryable_and_forward_does_not_bypass_normal_check(self):
        row = record('x')
        row['forward_info'] = {'summary': {'forward_verdict': 'pass'}}
        original = copy.deepcopy(row)
        def bad(**kwargs):
            valid, _, error = kwargs['post_verification_func'](
                json_obj=[{'category': 'face_editing', 'in_taxonomy': 'false', 'reason': 'invalid'}])
            self.assertFalse(valid)
            raise ValueError(error)
        with patch.object(stage, 'call_mllm_refine', bad):
            with self.assertRaises(ValueError):
                stage.judge_one({c['category'] for c in row['classify_info']['categories']}, Path(row['real_image_ref']), 'test')
        self.assertEqual(row, original)

    def test_03_completion_and_current_subset_reuse(self):
        row = record('x')
        self.assertFalse(stage.has_complete_field(row))
        self.assertFalse(stage.has_complete_field(None))
        for incomplete in [None, [], {}, {"in_taxonomy": "false"}, {"in_taxonomy": 0}, {"categories": []}]:
            self.assertFalse(stage.has_complete_field({"image_in_taxonomy": incomplete}))
        for verdict in [None, "false", True, False]:
            saved = copy.deepcopy(row)
            saved["image_in_taxonomy"] = {'categories': [{'category': 'face_editing', 'in_taxonomy': verdict, 'reason': 'reason'}], 'in_taxonomy': verdict}
            self.assertEqual(stage.has_complete_field(saved), type(verdict) is bool)
        for verdict in [True, False]:
            self.assertTrue(stage.has_complete_field({"image_in_taxonomy": {"in_taxonomy": verdict}}))
        with tempfile.TemporaryDirectory() as directory:
            sibling = Path(directory) / 'other' / 'hc_labeled.jsonl'
            sibling.parent.mkdir()
            sibling.write_text('invalid JSON: other subset must not be read')
            own = Path(directory) / 'own' / 'hc_labeled.jsonl'
            own.parent.mkdir()
            own.write_text(json.dumps(saved) + '\n')
            source = Path(directory) / 'input.jsonl'
            source.write_text(json.dumps(row) + '\n')
            argv = ['03', '--input_file', str(source), '--output_file', str(own),
                    '--input_image_dir', directory, '--output_scan_root', directory,
                    '--worker', '1', '--min_short_side', '512',
                    '--min_aesthetic_clip', '5', '--min_aesthetic_portrait', '6']
            with patch('sys.argv', argv), patch.object(stage, 'judge_one', side_effect=AssertionError('rejudged')):
                stage.main()
            seen = stage.load_jsonl_file_uid2info_map(own)
            done, todo = stage.split_has_complete_and_todo([row], seen)
            self.assertEqual(len(done), 1)
            self.assertFalse(todo)
            self.assertIs(done[0], seen['x'])
            changed = copy.deepcopy(row)
            changed['classify_info']['categories'] = []
            done, todo = stage.split_has_complete_and_todo([changed], seen)
            self.assertIs(done[0], seen['x'])
            self.assertEqual(len(done), 1)
            self.assertFalse(todo)

    def test_03_saves_only_model_response_and_retries_errors(self):
        row = record('x')
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'in.jsonl', Path(directory) / 'out.jsonl'
            source.write_text(json.dumps(row) + '\n')
            argv = ['03', '--input_file', str(source), '--output_file', str(target),
                    '--input_image_dir', directory, '--worker', '1',
                    '--min_short_side', '512', '--min_aesthetic_clip', '5',
                    '--min_aesthetic_portrait', '6']
            with patch('sys.argv', argv), patch.object(stage, 'call_mllm_refine', side_effect=RuntimeError('offline')):
                stage.main()
            self.assertEqual(list(stage.load_jsonl_records(target)), [row])
            answer = [{'category': 'face_editing', 'in_taxonomy': False, 'reason': 'required region not visible'}]
            with patch('sys.argv', argv), patch.object(stage, 'call_mllm_refine', return_value=answer) as call:
                stage.main()
                call.assert_called_once()
            saved = list(stage.load_jsonl_records(target))[0]
            self.assertEqual(saved.pop("image_in_taxonomy"), {"categories": answer, "in_taxonomy": False})
            self.assertEqual(saved, row)
            with patch('sys.argv', argv), patch.object(stage, 'call_mllm_refine') as call:
                stage.main()
                call.assert_not_called()

    def test_category_results_are_validated_and_aggregated(self):
        row = record('x')
        row['classify_info']['categories'] += [
            {'category': 'body_limbs_editing'}, {'category': 'face_editing'}]
        answer = [
            {'category': 'face_editing', 'in_taxonomy': True, 'reason': 'face visible'},
            {'category': 'body_limbs_editing', 'in_taxonomy': False, 'reason': 'legs absent'}]
        def model(**kwargs):
            valid, result, error = kwargs['post_verification_func'](json_obj=answer)
            self.assertTrue(valid, error)
            self.assertEqual(kwargs['prompt'].count('face_editing:'), 1)
            return result
        with patch.object(stage, 'call_mllm_refine', model):
            info = stage.judge_one({c['category'] for c in row['classify_info']['categories']}, Path(row['real_image_ref']), 'test')
        self.assertEqual(info, {'categories': answer, 'in_taxonomy': False})
        saved = dict(row, **{"image_in_taxonomy": info})
        self.assertTrue(stage.has_complete_field(saved))
        info['in_taxonomy'] = True
        self.assertTrue(stage.has_complete_field(saved))
        for invalid in [[], answer[:1], answer + [answer[0]],
                        [{'category': 'hair_editing', 'in_taxonomy': True, 'reason': 'hair'}]]:
            self.assertFalse(stage.make_verifier(['face_editing', 'body_limbs_editing'])(invalid)[0])
        answer[1]['in_taxonomy'] = True
        with patch.object(stage, 'call_mllm_refine', model):
            self.assertTrue(stage.judge_one({c['category'] for c in row['classify_info']['categories']}, Path(row['real_image_ref']), 'test')['in_taxonomy'])
        self.assertIsNone(migration.recover(row, row, 'Some category failed', [512, 5, 6]))

    def test_jsonl_loader_matches_existing_stages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rows.jsonl"
            self.assertEqual(stage.load_jsonl_records(path), [])
            path.write_text('\n{"uid": "x"}\n\n')
            self.assertEqual(stage.load_jsonl_records(path), [{"uid": "x"}])
            path.write_text('{"partial":')
            with self.assertRaises(json.JSONDecodeError):
                stage.load_jsonl_records(path)

    def test_migration_rules(self):
        row = record('x')
        thresholds = [512, 5, 6]
        self.assertIsNone(migration.recover(row, None, None, thresholds))
        self.assertIsNone(migration.recover(row, row, None, thresholds))
        self.assertIsNone(migration.recover(row, row, '', thresholds))
        old = dict(row, forward_info={'summary': {'forward_verdict': 'fail'}})
        self.assertIs(migration.recover(row, old, None, thresholds)['in_taxonomy'], True)
        self.assertEqual(migration.recover(row, old, 'not visible', thresholds),
                         {'categories': [{'category': 'face_editing', 'in_taxonomy': False, 'reason': 'not visible'}], 'in_taxonomy': False})
        original = copy.deepcopy(row)
        migration.recover(row, old, 'not visible', thresholds)
        self.assertEqual(row, original)
        row['real_image_ref_portrait_info']['aesthetic_score'] = 1
        self.assertIsNone(migration.recover(row, old, None, thresholds))

    def test_04_resume_reuses_saved_record(self):
        path = Path(__file__).resolve().parents[1] / 'src/04_judge_and_fix_forward.py'
        tree = ast.parse(path.read_text())
        scope = {}
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef)
                                     and n.name in {'has_complete_field', 'split_has_complete_and_todo'}],
                                type_ignores=[]), str(path), 'exec'), scope)
        row = record('x')
        row["image_in_taxonomy"] = {'in_taxonomy': True, 'reason': 'visible'}
        old = copy.deepcopy(row)
        old['classify_info']['in_taxonomy'] = False
        old['forward_info'] = {'summary': {'forward_verdict': 'pass', 'instruction': ['edit']}}
        done, todo = scope['split_has_complete_and_todo']([row], {'x': old})
        self.assertFalse(todo)
        self.assertIs(done[0], old)
        done, todo = scope['split_has_complete_and_todo']([row], {})
        self.assertFalse(done)
        self.assertEqual(todo, [row])
        old['forward_info']['summary']['forward_verdict'] = 'fail'
        done, todo = scope['split_has_complete_and_todo']([row], {'x': old})
        self.assertEqual(len(done), 1)
        self.assertFalse(todo)
        old['forward_info']['summary']['forward_verdict'] = 'error'
        done, todo = scope['split_has_complete_and_todo']([row], {'x': old})
        self.assertFalse(done)
        self.assertEqual(todo, [row])
        old['forward_info']['summary']['forward_verdict'] = 'pass'
        row["image_in_taxonomy"]['in_taxonomy'] = False
        done, todo = scope['split_has_complete_and_todo']([row], {'x': old})
        self.assertEqual(len(done), 1)
        self.assertFalse(todo)
        self.assertIs(done[0], old)

    def test_04_end_to_end_only_calls_review_for_passed(self):
        from unittest.mock import patch
        module = importlib.import_module('src.04_judge_and_fix_forward')
        statuses = [True, False, None, 'true', 'false']
        rows = [record(str(i)) for i in range(len(statuses))]
        for row, status in zip(rows, statuses):
            row["image_in_taxonomy"] = {'in_taxonomy': status, 'reason': 'test'}
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / 'in.jsonl', Path(directory) / 'out.jsonl'
            source.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            argv = ['04', '--input_file', str(source), '--output_file', str(target),
                    '--input_image_dir', directory, '--min_short_side', '512',
                    '--min_aesthetic_clip', '5', '--min_aesthetic_portrait', '6']
            info = {'summary': {'forward_verdict': 'pass', 'instruction': ['edit'], 'fix_attempts': 0}}
            with patch('sys.argv', argv), patch.object(module, 'process_one_record', return_value=info) as call:
                module.main()
                self.assertEqual(call.call_count, 1)
                self.assertEqual(call.call_args.args[0], '0')
            saved = {r['uid']: r for r in common.load_jsonl_records(target)}
            self.assertEqual(len(saved), len(rows))
            for row in rows:
                self.assertEqual(saved[row['uid']]['classify_info'], row['classify_info'])
            with patch('sys.argv', argv), patch.object(module, 'process_one_record') as call:
                module.main()
                call.assert_not_called()

    def test_migration_end_to_end_restores_02_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            relative = Path('imgedit/imgedit/action/hc_labeled.jsonl')
            upstream = root / '02_judge_image_quality' / relative
            legacy_root = root / 'legacy_results'
            legacy = legacy_root / relative
            upstream.parent.mkdir(parents=True)
            legacy.parent.mkdir(parents=True)
            rows = [record(str(i)) for i in range(3)]
            upstream.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            old = copy.deepcopy(rows[:2])
            old[0]['classify_info'].update(in_taxonomy=False, pre_check_fail_reason='not visible')
            old[1]['forward_info'] = {'summary': {'forward_verdict': 'pass'}}
            legacy.write_text(''.join(json.dumps(r) + '\n' for r in old))
            migration.migrate(root, legacy_root, [512, 5, 6])
            out03 = list(common.load_jsonl_records(root / '03_classify_image_in_taxonomy' / relative))
            out04 = list(common.load_jsonl_records(root / '04_judge_and_fix_forward' / relative))
            self.assertEqual([r.get("image_in_taxonomy", {}).get('in_taxonomy') for r in out03], [False, True, None])
            self.assertEqual(out04[1]['forward_info'], old[1]['forward_info'])
            for row, saved in zip(rows, out03):
                saved.pop("image_in_taxonomy", None)
                self.assertEqual(saved, row)


if __name__ == '__main__':
    unittest.main()
