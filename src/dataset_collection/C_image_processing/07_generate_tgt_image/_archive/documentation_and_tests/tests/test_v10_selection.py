"""离线验证 02 与真实 v10 调度；所有模型入口均替换，禁止网络请求。"""
import copy
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

MODULE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_DIR))
selector = importlib.import_module('src.candidate_pipeline')
generator_module = importlib.import_module('src.candidate_generator')
evaluator_module = importlib.import_module('src.candidate_evaluator')
run_sample = selector.load_judge(selector.DEFAULT_JUDGE_ROOT)
v10 = importlib.import_module(run_sample.__module__)
pair_module = importlib.import_module(v10.JudgeOnePair.__module__)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ('src.png', 'a.png', 'b.png'):
            (self.root / name).write_bytes(b'offline image placeholder')
        self.record = {
            'uid': 'same_uid', 'real_image_ref': str(self.root / 'src.png'),
            'label': {'is_human_centric': True},
            'real_image_ref_info': {'size': {'short_side': 1024}, 'aesthetic_score': 8},
            'classify_info': {'in_taxonomy': True},
            'image_info': {'is_portrait': True, 'aesthetic_score': 8},
            'forward_info': {'summary': {'forward_verdict': 'pass', 'instruction': 'select'}},
            'target_image_info': {'candidates': [
                {'image_id': 'original-a', 'image_path': str(self.root / 'a.png')},
                {'image_id': 'original-b', 'image_path': str(self.root / 'b.png')}]}}
        self.network = patch('requests.sessions.Session.request', side_effect=AssertionError('network forbidden'))
        self.network.start()
        self.calls, self.loggers = [], []
        self.active = self.peak = 0
        self.lock = threading.Lock()
        self.barrier = None
        owner = self

        class Questions:
            def __init__(self, **kwargs):
                self.logger = kwargs['interaction_logger']
                owner.loggers.append(self.logger)

            def determine_atomic_questions(self, instruction, src_path):
                self.logger.log_mllm_call(stage='offline', prompt=instruction, image_paths=[src_path])
                return [{'question_index': 1, 'description': 'offline question', 'question_subject': 'target',
                         'cep_usage': {'correctness': True, 'edit_visual_quality': True, 'preserve_quality': True}}], False, 'offline review limit'

        def judge_pair(judge, **kwargs):
            if kwargs['instruction'] == 'crash':
                raise RuntimeError('mock model request failed')
            score = {'Q': kwargs['instruction'] != 'none', 'C': True,
                     'E': 0.8, 'P': 0.9 if kwargs['tgt_path'].endswith('b.png') else 0.5}
            return {'score': score, 'results': [{'question_index': 1, 'reasoning': 'offline'}],
                    'image_paths': {'source': kwargs['src_path'], 'target': kwargs['tgt_path']}}

        def counted(**kwargs):
            with owner.lock:
                owner.calls.append(copy.deepcopy(kwargs))
                owner.active += 1
                owner.peak = max(owner.peak, owner.active)
            try:
                if owner.barrier:
                    owner.barrier.wait(timeout=5)
                time.sleep(0.01)
                return run_sample(**kwargs)
            finally:
                with owner.lock:
                    owner.active -= 1

        self.patches = [patch.object(v10, 'AtomicQuestionsDeterminer', Questions),
                        patch.object(v10.JudgeOnePair, 'judge_one_pair', judge_pair),
                        patch.object(selector, 'load_judge', return_value=counted)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.network.stop()
        self.tmp.cleanup()

    def run_records(self, records, *, output='subset/out.jsonl', workers=1, extra=()):
        inp = self.root / 'input.jsonl'
        selector.write_new_jsonl_file(inp, records)
        out = self.root / output
        args = ['--input_file', str(inp), '--output_file', str(out), '--workers', str(workers),
                '--min_short_side', '1024', '--min_aesthetic_clip', '5.5', '--min_aesthetic_portrait', '6',
                '--auxiliary_root', str(self.root / 'evidence'), *extra]
        code = selector.main(args, stage="select")
        return code, selector.load_jsonl_records(out)

    def test_selection_no_winner_error_and_missing_file(self):
        records = []
        for instruction in ('select', 'none', 'crash'):
            r = copy.deepcopy(self.record)
            r['forward_info']['summary']['instruction'] = instruction
            records.append(r)
        missing = copy.deepcopy(self.record)
        missing['target_image_info']['candidates'][0]['image_path'] = str(self.root / 'missing.png')
        records.append(missing)
        code, rows = self.run_records(records)
        self.assertEqual(code, 1)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.peak, 1)
        infos = [r['select_edited_image_info'] for r in rows]
        self.assertEqual([i['status'] for i in infos], ['accepted', 'exhausted', 'error', 'error'])
        self.assertEqual(infos[0]['selected']['image_id'], 'original-b')
        self.assertEqual([c['image_id'] for c in infos[0]['judged_candidates']], ['original-a', 'original-b'])
        self.assertEqual(self.calls[0]['sample']['tgt_paths'], [c['image_path'] for c in self.record['target_image_info']['candidates']])
        self.assertIsNone(infos[1]['selected'])
        self.assertIn('mock model request failed', infos[2]['error'])
        self.assertTrue(Path(infos[2]['interactions_path']).is_file())
        result = json.loads(Path(infos[0]['result_path']).read_text())
        self.assertEqual(result['question_review']['reason'], 'offline review limit')
        self.assertNotIn('min_score', infos[0]['selected'])
        self.assertEqual(rows[0]['target_image_info'], self.record['target_image_info'])
        # 失败结果必须重试；正常未选中可复用。
        self.calls.clear()
        self.run_records(records)
        self.assertEqual(len(self.calls), 2)

    def test_resume_configuration_input_and_cross_subset(self):
        _, rows = self.run_records([self.record])
        self.calls.clear()
        newer = {**copy.deepcopy(self.record), 'subset_note': 'keep current metadata'}
        _, rows = self.run_records([newer])
        self.assertEqual(len(self.calls), 0)
        self.assertEqual(rows[0]['subset_note'], 'keep current metadata')
        self.run_records([newer], output='second/out.jsonl', extra=['--output_scan_root', str(self.root)])
        self.assertEqual(len(self.calls), 0)
        self.run_records([newer], extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 1)
        self.calls.clear()
        newer['target_image_info']['candidates'].reverse()
        self.run_records([newer], extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 1)
        self.calls.clear()
        (self.root / 'a.png').write_bytes(b'changed file at same path')
        self.run_records([newer], extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 0)  # 按约定，同路径不检查内容变化。

    def test_old_results_and_failure_do_not_hide_valid_cross_subset(self):
        self.run_records([self.record], output='first/out.jsonl')
        old = {**self.record, 'select_edited_image_info': {'status': 'accepted', 'judged_candidates': []}}
        out = self.root / 'subset/out.jsonl'
        out.parent.mkdir()
        selector.write_new_jsonl_file(out, [old])
        self.calls.clear()
        self.run_records([self.record], extra=['--output_scan_root', str(self.root)])
        self.assertEqual(len(self.calls), 0)
        selector.write_new_jsonl_file(out, [old])
        self.run_records([self.record])
        self.assertEqual(len(self.calls), 1)

    def test_parallel_duplicate_uid_and_independent_logs(self):
        self.barrier = threading.Barrier(2)
        other = copy.deepcopy(self.record)
        other['forward_info']['summary']['instruction'] = 'none'
        code, rows = self.run_records([self.record, other], workers=2)
        self.assertEqual(code, 0)
        self.assertEqual(self.peak, 2)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len({id(logger) for logger in self.loggers}), 2)
        paths = [r['select_edited_image_info']['result_path'] for r in rows]
        self.assertEqual(len(set(paths)), 2)
        for row in rows:
            info = row['select_edited_image_info']
            payload = json.loads(Path(info['result_path']).read_text())
            self.assertEqual(payload['instruction'], row['forward_info']['summary']['instruction'])
            logs = json.loads(Path(info['interactions_path']).read_text())
            self.assertIn(payload['instruction'], json.dumps(logs))

    def test_duplicate_paths_keep_identity(self):
        record = copy.deepcopy(self.record)
        record['target_image_info']['candidates'][1]['image_path'] = record['target_image_info']['candidates'][0]['image_path']
        _, rows = self.run_records([record])
        self.assertEqual(rows[0]['select_edited_image_info']['selected']['image_id'], 'original-a')

    def test_filtered_records_and_missing_input(self):
        filtered = {**self.record, 'label': {'is_human_centric': False}}
        code, rows = self.run_records([filtered])
        self.assertEqual(code, 0)
        self.assertEqual(rows, [filtered])
        self.assertFalse(self.calls)
        with self.assertRaises(FileNotFoundError):
            selector.load_jsonl_records(self.root / 'nonexistent.jsonl')

    def test_help_and_real_import_both_launch_modes(self):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        for command in ([sys.executable, str(MODULE_DIR / 'src/candidate_pipeline.py'), '--help'],
                        [sys.executable, '-m', 'src.candidate_pipeline', '--help']):
            proc = subprocess.run(command, cwd=MODULE_DIR, env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn('--answer_review_engine', proc.stdout)
        # --help 在 argparse 处退出；另起进程验证真实 import，保留已经加载的 src。
        script = "import importlib, sys; importlib.import_module('src.candidate_pipeline'); m=importlib.import_module('src.candidate_pipeline'); old=sys.modules['src']; f=m.load_judge(m.DEFAULT_JUDGE_ROOT); assert sys.modules['src'] is old; assert f.__module__ == 'rubric_learning_v10.src.orchestrator.run_one_sample'"
        proc = subprocess.run([sys.executable, '-c', script], cwd=MODULE_DIR, env=env, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class LoopTests(unittest.TestCase):
    setUp = SelectionTests.setUp
    tearDown = SelectionTests.tearDown

    def run_loop(self, records=None, workers=1, output='loop/out.jsonl', extra=(), stage='loop'):
        records = records or [copy.deepcopy(self.record)]
        for rec in records:
            rec.setdefault('select_edited_image_info', {'status': 'exhausted'})
        inp = self.root / 'input.jsonl'
        selector.write_new_jsonl_file(inp, records)
        args = ['--input_file', str(inp), '--output_file', str(self.root / output),
                '--gen_pool_dir', str(self.root / 'generated'), '--workers', str(workers),
                '--min_short_side', '1024', '--min_aesthetic_clip', '5.5', '--min_aesthetic_portrait', '6',
                '--max_rounds', '2', '--num_gen_per_round', '2',
                '--auxiliary_root', str(self.root / 'evidence'), *extra]
        code = selector.main(args, stage=stage)
        return code, selector.load_jsonl_records(self.root / output)

    def test_rounds_evaluate_all_candidates_and_resume_exhausted(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline png') as generation:
            code, rows = self.run_loop()
            self.assertEqual(code, 0)
            self.assertEqual(generation.call_count, 4)
            self.assertEqual([len(call['sample']['tgt_paths']) for call in self.calls], [2, 4, 6])
            rec = rows[0]
            loop = rec['loop_edited_image_info']
            self.assertEqual(loop['final_status'], 'exhausted')
            self.assertEqual(loop['n_rounds_run'], 2)
            self.assertEqual(loop['initial_selection'], {'status': 'exhausted'})
            paths = [row['evaluation']['result_path'] for row in loop['rounds']]
            self.assertEqual(len(set(paths)), 2)
            self.assertEqual(rec['target_image_info']['candidates'][:2], self.record['target_image_info']['candidates'])
            self.calls.clear()
            generation.reset_mock()
            self.run_loop()
            self.assertFalse(self.calls)
            generation.assert_not_called()
            # 跨 subset 只复用输出字段，保留当前元数据。
            updated = {**self.record, 'subset_note': 'current'}
            _, again = self.run_loop([updated], output='other/out.jsonl',
                                     extra=['--output_scan_root', str(self.root)])
            self.assertEqual(again[0]['subset_note'], 'current')
            self.assertFalse(self.calls)
            generation.assert_not_called()

    def test_second_round_accepts_and_stops(self):
        def pair(judge, **kwargs):
            qualified = kwargs['tgt_path'].endswith('gen4.png')
            return {'score': {'Q': qualified, 'C': True, 'E': .8, 'P': .9},
                    'image_paths': {'target': kwargs['tgt_path']}, 'results': []}
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', pair), \
                patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline') as generation:
            code, rows = self.run_loop(extra=['--max_rounds', '5'])
        self.assertEqual(code, 0)
        self.assertEqual(generation.call_count, 4)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(rows[0]['select_edited_image_info']['selected']['image_id'], 'gen4')
        self.assertEqual(rows[0]['loop_edited_image_info']['n_rounds_run'], 2)

    def test_existing_acceptance_is_validated_before_skip(self):
        args = selector.build_parser('loop').parse_args([
            '--input_file', '/tmp/input', '--output_file', str(self.root / 'loop/out.jsonl'),
            '--gen_pool_dir', str(self.root / 'generated'), '--min_short_side', '0',
            '--min_aesthetic_clip', '0', '--min_aesthetic_portrait', '0'])
        pipeline = selector.CandidatePipeline(args, run_sample)
        self.record['select_edited_image_info'] = pipeline.evaluator.judge_and_select(self.record, pipeline.a.image_key, pipeline.a.input_image_dir)
        with patch.object(generator_module, 'call_image_edit_refine') as generation:
            code, rows = self.run_loop()
            self.assertEqual(code, 0)
            self.assertFalse(self.calls)
            self.assertEqual(rows[0]['loop_edited_image_info']['n_rounds_run'], 0)
            generation.assert_not_called()
            # 修改配置不能直接信任先前 accepted。
            self.run_loop(extra=['--Q_threshold', '8'])
            self.assertEqual(len(self.calls), 1)
            generation.assert_not_called()

    def test_partial_generation_failure_retries_same_round(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        with patch.object(generator_module, 'call_image_edit_refine', side_effect=[b'ok', RuntimeError('generator down')]):
            code, rows = self.run_loop()
        self.assertEqual(code, 1)
        self.assertEqual(rows[0]['loop_edited_image_info']['final_status'], 'error')
        first = rows[0]['target_image_info']['candidates'][2]
        self.calls.clear()
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'retry') as generation:
            code, rows = self.run_loop()
        self.assertEqual(code, 0)
        self.assertEqual(generation.call_count, 3)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(rows[0]['target_image_info']['candidates'][2], first)
        self.assertEqual(len(rows[0]['target_image_info']['candidates']), 6)

    def test_evaluation_failure_reuses_generated_images(self):
        normal = v10.JudgeOnePair.judge_one_pair
        def fail_new(judge, **kwargs):
            if 'gen1.png' in kwargs['tgt_path']:
                raise RuntimeError('judge down')
            return normal(judge, **kwargs)
        self.record['forward_info']['summary']['instruction'] = 'none'
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', fail_new), \
                patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline') as generation:
            code, rows = self.run_loop()
        self.assertEqual(code, 1)
        self.assertEqual(generation.call_count, 2)
        failure = rows[0]['loop_edited_image_info']['rounds'][0]['evaluation']
        self.assertEqual(failure['status'], 'error')
        self.assertTrue(Path(failure['interactions_path']).is_file())
        self.calls.clear()
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline') as generation:
            code, rows = self.run_loop()
        self.assertEqual(code, 1)  # 历史失败条目保留，不自动重评或继续生成。
        self.assertEqual(generation.call_count, 0)
        self.assertEqual([len(c['sample']['tgt_paths']) for c in self.calls], [4])

    def test_crash_checkpoint_survives_missing_jsonl_and_old_loop_is_not_reused(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline'):
            _, rows = self.run_loop()
        output = self.root / 'loop/out.jsonl'
        output.unlink()  # 模拟任务 checkpoint 已完成，但主线程尚未写最终 JSONL
        self.calls.clear()
        with patch.object(generator_module, 'call_image_edit_refine') as generation:
            self.run_loop()
            generation.assert_not_called()
            self.assertFalse(self.calls)
        # 旧版只有 final_status/rounds，不满足版本与输入识别。
        old = {**self.record, 'loop_edited_image_info': {'final_status': 'accepted', 'rounds': []}}
        selector.write_new_jsonl_file(output, [old])
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline') as generation:
            self.run_loop(extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(generation.call_count, 4)

    def test_parallel_duplicate_uid_isolates_images_checkpoints_and_logs(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        self.barrier = threading.Barrier(2)
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline'):
            code, rows = self.run_loop([copy.deepcopy(self.record), copy.deepcopy(self.record)], workers=2)
        self.assertEqual(code, 0)
        self.assertEqual(self.peak, 2)
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(len({id(logger) for logger in self.loggers}), 2)  # 每个样本只出题一次。
        generated = [[c['image_path'] for c in r['target_image_info']['candidates'][2:]] for r in rows]
        self.assertFalse(set(generated[0]) & set(generated[1]))
        self.assertEqual(len(list((self.root / 'generated').glob('*/checkpoint.json'))), 2)
        self.assertNotEqual(rows[0]['select_edited_image_info']['result_path'],
                            rows[1]['select_edited_image_info']['result_path'])

    def test_complete_pipeline_and_zero_rounds(self):
        self.record['forward_info']['summary']['instruction'] = 'select'
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline') as generation:
            code, rows = self.run_loop(stage='all', extra=['--output_image_dir', str(self.root / 'initial'),
                                                          '--num_gen', '2', '--max_rounds', '0'])
        self.assertEqual(code, 0)
        self.assertEqual(generation.call_count, 2)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(rows[0]['loop_edited_image_info']['final_status'], 'accepted')

    def test_missing_input_and_zero_rounds_do_not_generate(self):
        with patch.object(generator_module, 'call_image_edit_refine') as generation:
            bad = copy.deepcopy(self.record)
            bad['real_image_ref'] = str(self.root / 'missing.png')
            code, rows = self.run_loop([bad])
            self.assertEqual(code, 1)
            self.assertEqual(rows[0]['loop_edited_image_info']['final_status'], 'error')
            self.assertFalse(self.calls)
            generation.assert_not_called()
            self.record['forward_info']['summary']['instruction'] = 'none'
            code, rows = self.run_loop(extra=['--max_rounds', '0'])
            self.assertEqual(code, 0)
            self.assertEqual(rows[0]['loop_edited_image_info']['final_status'], 'exhausted')
            self.assertEqual(rows[0]['loop_edited_image_info']['n_rounds_run'], 0)
            self.assertEqual(len(self.calls), 1)
            generation.assert_not_called()

    def test_new_upstream_acceptance_wins_over_previous_loop_exhausted(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        with patch.object(generator_module, 'call_image_edit_refine', return_value=b'offline'):
            self.run_loop()
        # 同一输入、配置的一次新评估选中了原候选，应优先于历史 loop。
        args = selector.build_parser('loop').parse_args([
            '--input_file', '/tmp/input', '--output_file', str(self.root / 'output.jsonl'),
            '--min_short_side', '0', '--min_aesthetic_clip', '0', '--min_aesthetic_portrait', '0'])
        pipeline = selector.CandidatePipeline(args, run_sample)
        def qualified(judge, **kwargs):
            return {'score': {'Q': True, 'C': True, 'E': .8, 'P': .9}, 'results': [],
                    'image_paths': {'target': kwargs['tgt_path']}}
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', qualified):
            self.record['select_edited_image_info'] = pipeline.evaluator.judge_and_select(self.record, pipeline.a.image_key, pipeline.a.input_image_dir)
        self.calls.clear()
        with patch.object(generator_module, 'call_image_edit_refine') as generation:
            _, rows = self.run_loop()
        generation.assert_not_called()
        self.assertFalse(self.calls)
        self.assertEqual(rows[0]['loop_edited_image_info']['final_status'], 'accepted')
        self.assertEqual(rows[0]['loop_edited_image_info']['n_rounds_run'], 0)
        self.assertEqual(len(rows[0]['target_image_info']['candidates']), 2)

    def test_actual_empty_cli_loads_real_dependencies_without_model_requests(self):
        inp = self.root / 'empty.jsonl'
        inp.write_text('')
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        for index, name in enumerate(('candidate_pipeline',)):
            args = ['--input_file', str(inp), '--output_file', str(self.root / f'cli-{index}.jsonl'),
                    '--output_image_dir', str(self.root / 'initial'), '--gen_pool_dir', str(self.root / 'loop'),
                    '--min_short_side', '0', '--min_aesthetic_clip', '0', '--min_aesthetic_portrait', '0']
            for command in ([sys.executable, str(MODULE_DIR / 'src' / (name + '.py'))],
                            [sys.executable, '-m', 'src.' + name]):
                proc = subprocess.run(command + args, cwd=MODULE_DIR, env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual((self.root / f'cli-{index}.jsonl').read_text(), '')

    def test_full_flow_generates_then_evaluates_then_adds_candidates(self):
        generation_phases = []
        def generate(**kwargs):
            generation_phases.append(len(self.calls))
            return b'offline'
        def pair(judge, **kwargs):
            qualified = kwargs['tgt_path'].endswith('gen3.png')
            return {'score': {'Q': qualified, 'C': True, 'E': .8, 'P': .9},
                    'image_paths': {'target': kwargs['tgt_path']}, 'results': []}
        with patch.object(generator_module, 'call_image_edit_refine', side_effect=generate), \
                patch.object(v10.JudgeOnePair, 'judge_one_pair', pair):
            code, rows = self.run_loop(stage='all', extra=[
                '--output_image_dir', str(self.root / 'initial'), '--num_gen', '2'])
        self.assertEqual(code, 0)
        self.assertEqual(generation_phases, [0, 0, 1, 1])
        self.assertEqual([len(c['sample']['tgt_paths']) for c in self.calls], [2, 4])
        self.assertEqual(rows[0]['select_edited_image_info']['selected']['image_id'], 'gen3')
        self.assertEqual(rows[0]['loop_edited_image_info']['n_rounds_run'], 1)

    def test_evaluator_can_be_used_without_cli_or_generator(self):
        original = copy.deepcopy(self.record)
        from types import SimpleNamespace
        args = SimpleNamespace(
            auxiliary_root=self.root / 'standalone-evidence',
            image_key='real_image_ref', input_image_dir=None,
            judge_root=evaluator_module.DEFAULT_JUDGE_ROOT,
            question_engine='offline-question', judge_engine='offline-answer',
            question_review_engine='offline-question-review', answer_review_engine='offline-answer-review',
            Q_threshold=5, C_threshold=8, max_question_revisions=1, max_answer_revisions=2,
            photo_format='png', jpeg_quality=75)
        evaluator = evaluator_module.SelectJudge(args, run_sample)
        result = evaluator.judge_and_select(self.record, args.image_key, args.input_image_dir)
        self.assertEqual(result['status'], 'accepted')
        self.assertEqual(self.record, original)
        saved = json.loads(Path(result['result_path']).read_text())
        self.assertEqual(saved['question_engine'], 'offline-question')
        self.assertEqual(saved['answer_review_engine'], 'offline-answer-review')
        self.assertEqual(saved['Q_threshold'], 5)
        self.assertEqual(saved['C_threshold'], 8)
        self.assertEqual(saved['max_answer_revisions'], 2)
        self.assertEqual(saved['photo_format'], 'png')

    def test_components_import_independently(self):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        for module, other in [('candidate_generator', 'candidate_evaluator'),
                              ('candidate_evaluator', 'candidate_generator')]:
            script = (f"import importlib, sys; importlib.import_module('src.{module}'); "
                      f"assert 'src.{other}' not in sys.modules; "
                      "assert 'src.candidate_pipeline' not in sys.modules")
            proc = subprocess.run([sys.executable, '-c', script], cwd=MODULE_DIR,
                                  env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_all_entrypoint_help_and_import(self):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        for name in ('candidate_pipeline',):
            for command in ([sys.executable, str(MODULE_DIR / 'src' / (name + '.py')), '--help'],
                            [sys.executable, '-m', 'src.' + name, '--help']):
                proc = subprocess.run(command, cwd=MODULE_DIR, env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn('--question_review_engine', proc.stdout)



class V10ContractTests(unittest.TestCase):
    def test_q_c_ep_and_answer_review_limit(self):
        judge = pair_module.JudgeOnePair()
        answers = [
            {"quality_score": 8, "cep_usage": {"correctness": True, "edit_visual_quality": True, "preserve_quality": False}},
            {"quality_score": 5, "cep_usage": {"correctness": False, "edit_visual_quality": True, "preserve_quality": True}}]
        with patch.object(pair_module, 'AuxiliaryImageGenerator') as auxiliary, \
                patch.object(pair_module, 'AtomicAnswersGenerator') as generator, \
                patch('requests.sessions.Session.request', side_effect=AssertionError('network forbidden')):
            auxiliary.return_value.generate_six_auxiliary_images.return_value = {}
            generator.return_value.generate_answers.return_value = (answers, False, 'answer review limit')
            result = judge.judge_one_pair('edit', '/tmp/source.png', '/tmp/target.png',
                                          '/tmp/evidence', question_infos=[{'question_index': 1}])
        self.assertEqual(result['score'], {'Q': False, 'C': True, 'E': 0.65, 'P': 0.5})
        self.assertEqual(result['answer_review'], {'passed': False, 'reason': 'answer review limit'})

    def test_e_tolerance_then_p_and_duplicate_path_index(self):
        scores = [{'Q': True, 'C': True, 'E': 0.9, 'P': 0.5},
                  {'Q': True, 'C': True, 'E': 0.89, 'P': 0.9},
                  {'Q': True, 'C': True, 'E': 0.5, 'P': 1.0}]
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(v10, 'AtomicQuestionsDeterminer') as questions, \
                patch.object(v10.JudgeOnePair, 'judge_one_pair') as pair, \
                patch('requests.sessions.Session.request', side_effect=AssertionError('network forbidden')):
            questions.return_value.determine_atomic_questions.return_value = ([{'question_index': 1}], True, '')
            Path(tmp, 'source.png').touch()
            Path(tmp, 'shared.png').touch()
            pair.side_effect = [{'score': score, 'results': [], 'image_paths': {'target': str(Path(tmp, 'shared.png'))}}
                                for score in scores]
            result = run_sample({'uid': 'duplicate', 'instruction': 'edit', 'src_path': str(Path(tmp, 'source.png')),
                                 'tgt_paths': [str(Path(tmp, 'shared.png'))] * 3}, Path(tmp))
            self.assertEqual(questions.return_value.determine_atomic_questions.call_count, 1)
            self.assertEqual(pair.call_count, 3)
            self.assertEqual(result['best_tgt_index'], 1)




class Incremental02Tests(unittest.TestCase):
    """独立 02 的真实 v10 调度；模型层 mock，覆盖增量和原 01 前置流程。"""
    setUp = SelectionTests.setUp
    tearDown = SelectionTests.tearDown

    def run_records(self, records, *, output='subset/out.jsonl', workers=1, extra=()):
        module = importlib.import_module('src.02_judge_and_select_best')
        inp = self.root / 'input.jsonl'
        module.write_new_jsonl_file(inp, records)
        out = self.root / output
        args = ['--input_file', str(inp), '--output_file', str(out), '--workers', str(workers),
                '--min_short_side', '1024', '--min_aesthetic_clip', '5.5', '--min_aesthetic_portrait', '6',
                '--auxiliary_root', str(self.root / 'evidence'), *extra]
        args.extend(['--input_image_dir', str(self.root)])
        with patch.object(sys, 'argv', ['02_judge_and_select_best.py', *args]), \
                patch.object(module, 'load_judge', return_value=selector.load_judge(selector.DEFAULT_JUDGE_ROOT)):
            code = module.main()
        return code, module.load_jsonl_records(out)

    def test_ten_to_twenty_only_new_candidates_and_resume(self):
        self.record['forward_info']['summary']['instruction'] = 'none'
        candidates = []
        for i in range(20):
            path = self.root / f'candidate{i}.png'
            path.touch()
            candidates.append({'image_id': f'id{i}', 'image_path': str(path)})
        self.record['target_image_info']['candidates'] = candidates[:10]
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', autospec=True,
                          side_effect=v10.JudgeOnePair.judge_one_pair) as pair:
            code, first = self.run_records([self.record])
            self.assertEqual(code, 0)
            self.assertEqual(pair.call_count, 10)
            self.assertIsNone(first[0]['select_edited_image_info']['selected'])
            first_result = json.loads(Path(first[0]['select_edited_image_info']['result_path']).read_text())
            pair.reset_mock()
            self.record['target_image_info']['candidates'] = candidates
            code, rows = self.run_records([self.record])
            self.assertEqual(code, 0)
            self.assertEqual(pair.call_count, 10)
            self.assertEqual(len(self.loggers), 1)  # 共用第一次的题目，未再次出题。
            info = rows[0]['select_edited_image_info']
            self.assertEqual([r['image_id'] for r in info['judged_candidates']], [f'id{i}' for i in range(20)])
            result = json.loads(Path(info['result_path']).read_text())
            self.assertEqual(result['results'][:10], first_result['results'])
            self.assertEqual(len(self.calls), 2)  # 每条记录只调用一次 run_one_sample。
            pair.reset_mock()
            self.run_records([self.record])
            self.assertEqual(pair.call_count, 0)
            self.assertEqual(len(self.calls), 3)  # 没有 best 进入 3.3，但已有评分不重跑。

    def test_historical_failure_is_reused_and_new_candidate_still_evaluated(self):
        normal = v10.JudgeOnePair.judge_one_pair
        def fail_one(judge, **kwargs):
            if kwargs['tgt_path'].endswith('a.png'):
                raise RuntimeError('offline candidate failure')
            return normal(judge, **kwargs)
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', fail_one):
            code, rows = self.run_records([self.record])
        self.assertEqual(code, 1)
        info = rows[0]['select_edited_image_info']
        self.assertTrue(Path(info['result_path']).is_file())
        self.assertEqual(info['judged_candidates'][0]['error']['message'], 'offline candidate failure')
        path = self.root / 'new.png'
        path.touch()
        self.record['target_image_info']['candidates'].append({'image_id': 'new', 'image_path': str(path)})
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', autospec=True, side_effect=normal) as pair:
            code, rows = self.run_records([self.record])
            self.assertEqual(pair.call_count, 1)
            self.assertEqual(pair.call_args.kwargs['tgt_path'], str(path))
            self.assertEqual(code, 1)
            pair.reset_mock()
            self.run_records([self.record])
            self.assertEqual(pair.call_count, 0)
        self.assertEqual(len(self.loggers), 1)

    def test_empty_filtered_short_list_evaluated_malformed_and_missing_are_errors(self):
        empty = copy.deepcopy(self.record)
        empty['target_image_info']['candidates'] = []
        short = copy.deepcopy(self.record)
        short['target_image_info']['candidates'] = short['target_image_info']['candidates'][:1]
        bad = copy.deepcopy(self.record)
        bad['target_image_info']['candidates'] = [{'image_id': 'broken'}]
        missing = copy.deepcopy(self.record)
        missing['target_image_info']['candidates'][0]['image_path'] = str(self.root / 'missing.png')
        code, rows = self.run_records([empty, short, bad, missing])
        self.assertEqual(code, 1)
        self.assertEqual(rows[0], empty)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1]['select_edited_image_info']['status'], 'accepted')
        self.assertEqual([r['select_edited_image_info']['status'] for r in rows[2:]], ['error', 'error'])

    def test_cross_subset_merge_priority_and_current_metadata(self):
        _, first = self.run_records([self.record], output='first/out.jsonl')
        current = copy.deepcopy(self.record)
        current['new_metadata'] = 'keep'
        self.calls.clear()
        code, rows = self.run_records([current], extra=['--output_scan_root', str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 0)
        self.assertEqual(rows[0]['new_metadata'], 'keep')
        # 与 01 一致，本 subset 记录优先；旧 v6 记录不能按 status 误判为完成。
        out = self.root / 'subset/out.jsonl'
        legacy = {**current, 'select_edited_image_info': {'status': 'accepted', 'judged_candidates': []}}
        selector.write_new_jsonl_file(out, [legacy])
        self.run_records([current], extra=['--output_scan_root', str(self.root)])
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn('existing_results', self.calls[0])

    def test_removed_reordered_candidates_and_damaged_best_reselect_without_model(self):
        _, first = self.run_records([self.record])
        info = first[0]['select_edited_image_info']
        info['selected'] = None
        selector.write_new_jsonl_file(self.root / 'subset/out.jsonl', first)
        with patch.object(v10.JudgeOnePair, 'judge_one_pair', side_effect=AssertionError('no model')):
            _, rows = self.run_records([self.record])
            self.assertEqual(rows[0]['select_edited_image_info']['selected']['image_id'], 'original-b')
            self.record['target_image_info']['candidates'].reverse()
            _, rows = self.run_records([self.record])
            self.assertEqual(rows[0]['select_edited_image_info']['selected']['candidate_index'], 1)  # 直接复用已有证据中的序号。
            self.record['target_image_info']['candidates'] = self.record['target_image_info']['candidates'][1:]
            _, rows = self.run_records([self.record])
            self.assertEqual(rows[0]['select_edited_image_info']['selected']['image_id'], 'original-a')
            self.assertEqual(len(rows[0]['select_edited_image_info']['judged_candidates']), 1)
        self.assertEqual(len(self.loggers), 1)

    def test_config_change_restarts_but_same_path_file_change_does_not(self):
        self.run_records([self.record])
        (self.root / 'a.png').write_bytes(b'changed')
        self.calls.clear()
        self.run_records([self.record])
        self.assertEqual(len(self.calls), 0)
        self.run_records([self.record], extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 0)  # best 可直接复用时，前置检查不比较配置。
        path = self.root / 'new-config.png'
        path.touch()
        self.record['target_image_info']['candidates'].append({'image_id': 'new', 'image_path': str(path)})
        self.run_records([self.record], extra=['--Q_threshold', '8'])
        self.assertEqual(len(self.calls), 1)  # 新增候选进入 3.3 后才检查评分配置。
        self.assertNotIn('existing_results', self.calls[0])

    def test_corrupt_history_is_error_not_silent_re_evaluation(self):
        _, rows = self.run_records([self.record])
        info = rows[0]['select_edited_image_info']
        path = Path(info['result_path'])
        result = json.loads(path.read_text())
        result.pop('question_infos')
        path.write_text(json.dumps(result))
        info['selected'] = None  # 没有 best，进入 3.3 才读取历史证据。
        selector.write_new_jsonl_file(self.root / 'subset/out.jsonl', rows)
        self.calls.clear()
        code, rows = self.run_records([self.record])
        self.assertEqual(code, 1)
        self.assertFalse(self.calls)
        self.assertEqual(rows[0]['select_edited_image_info']['result_path'], str(path))

    def test_parallel_same_uid_outputs_are_isolated(self):
        self.barrier = threading.Barrier(2)
        other = copy.deepcopy(self.record)
        other['forward_info']['summary']['instruction'] = 'none'
        code, rows = self.run_records([self.record, other], workers=2)
        self.assertEqual(code, 0)
        self.assertEqual(self.peak, 2)
        self.assertEqual(len(set(r['select_edited_image_info']['result_path'] for r in rows)), 2)
        self.assertEqual(len(set(r['select_edited_image_info']['interactions_path'] for r in rows)), 2)
        for r in rows:
            payload = json.loads(Path(r['select_edited_image_info']['result_path']).read_text())
            self.assertEqual(payload['instruction'], r['forward_info']['summary']['instruction'])

    def test_completion_ignores_evaluator_version(self):
        module = importlib.import_module('src.02_judge_and_select_best')
        _, rows = self.run_records([self.record])
        info = rows[0]['select_edited_image_info']
        self.assertNotIn('evaluator', info)
        for marker in (None, 'rubric_learning_v10', 'rubric_learning_v11', 'other'):
            existing = copy.deepcopy(rows[0])
            existing['select_edited_image_info']['evaluator'] = marker
            existing['select_edited_image_info']['evaluator_version'] = marker
            self.assertTrue(module.has_complete_field(self.record, existing))
        incomplete = copy.deepcopy(rows[0])
        incomplete['select_edited_image_info']['judged_candidates'] = []
        self.assertFalse(module.has_complete_field(self.record, incomplete))
        changed = copy.deepcopy(self.record)
        changed['target_image_info']['candidates'].reverse()
        self.assertTrue(module.has_complete_field(changed, rows[0]))
        self.assertFalse(hasattr(evaluator_module, 'has_complete_field'))
        self.assertFalse(hasattr(evaluator_module.SelectJudge, 'is_complete'))

    def test_best_reuse_checks_only_best_and_candidate_coverage(self):
        module = importlib.import_module('src.02_judge_and_select_best')
        candidates = copy.deepcopy(self.record['target_image_info']['candidates'])
        existing = {'select_edited_image_info': {
            'selected': candidates[1],
            'judged_candidates': [dict(candidates[0], error='old failure'), candidates[1]],
        }}
        with patch.object(Path, 'read_text', side_effect=AssertionError('no evidence reads')):
            self.assertTrue(module.has_complete_field(self.record, existing))
            existing['select_edited_image_info']['selected'] = None
            self.assertFalse(module.has_complete_field(self.record, existing))
            existing['select_edited_image_info']['selected'] = {'image_id': 'removed', 'image_path': '/removed.png'}
            self.assertFalse(module.has_complete_field(self.record, existing))
            existing['select_edited_image_info']['selected'] = candidates[1]
            existing['select_edited_image_info']['judged_candidates'] = candidates[1:]
            self.assertFalse(module.has_complete_field(self.record, existing))

    def test_help_direct_and_module(self):
        for cmd in ([sys.executable, str(MODULE_DIR / 'src/02_judge_and_select_best.py'), '--help'],
                    [sys.executable, '-m', 'src.02_judge_and_select_best', '--help']):
            result = subprocess.run(cmd, cwd=MODULE_DIR, capture_output=True, text=True,
                                    env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('--answer_review_engine', result.stdout)


if __name__ == '__main__':
    unittest.main()
