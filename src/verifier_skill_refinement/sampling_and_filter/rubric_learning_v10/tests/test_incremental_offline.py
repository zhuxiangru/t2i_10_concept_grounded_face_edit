"""离线验证增量编排；禁止网络，mock 出题及逐候选模型评估。"""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
m = importlib.import_module('src.orchestrator.run_one_sample')
from src.reporting.generate_html_report import generate_html_report

QUESTIONS = [{"question_index": 1, "question_subject": "smile", "description": "Smiling?",
              "cep_usage": {"correctness": True, "edit_visual_quality": True, "preserve_quality": True}}]


class IncrementalOfflineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.png'
        self.source.touch()
        self.paths = [str(self.root / f'target{i}.png') for i in range(20)]
        for path in self.paths:
            Path(path).touch()
        self.sample = dict(uid='sample', instruction='smile', src_path=str(self.source), tgt_paths=self.paths[:10])
        self.network = patch('socket.socket.connect', side_effect=AssertionError('Network forbidden'))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.calls = []
        self.determine = patch.object(m.FullJudgeOnePair, 'generate_questions', side_effect=self.determine_questions).start()
        self.judge = patch.object(m.FullJudgeOnePair, 'judge_one_pair', side_effect=self.evaluate).start()
        self.addCleanup(patch.stopall)

    def determine_questions(self, *args, **kwargs):
        self.calls.append('questions')
        return deepcopy(QUESTIONS), True, ''

    def evaluate(self, **kwargs):
        self.calls.append('answers')
        self.assertEqual(kwargs['question_infos'], QUESTIONS)
        directory = Path(kwargs['auxiliary_image_dir'])
        directory.mkdir(parents=True)
        (directory / 'evidence.txt').write_text(kwargs['tgt_path'])
        answer = {**deepcopy(QUESTIONS[0]), 'quality_score': 9, 'src_bbox': [[1, 2, 3, 4]],
                  'tgt_bbox': [], 'reasoning': 'reason', 'visual_observation': 'evidence', 'confidence': 'high'}
        return (dict(results=[answer], score=dict(Q=False, C=True, E=.9, P=.8),
                     image_paths=dict(source=kwargs['src_path'], target=kwargs['tgt_path'],
                                      diff_heatmap=str(directory / 'evidence.txt'))),
                True, '')

    def run_sample(self, old=None, **kwargs):
        if old is not None:
            kwargs.update(existing_question_infos=old['question_infos'], existing_results=old['results'])
        return m.run_one_sample(self.sample, self.root / 'out', **kwargs)

    def test_question_generation_precedes_candidate_judging(self):
        result, passed, reason = self.run_sample()
        self.assertTrue(passed, reason)
        self.assertEqual(self.calls, ['questions'] + ['answers'] * 10)
        self.assertEqual(result['question_infos'], QUESTIONS)

    def test_new_then_ten_to_twenty_and_evidence_reporting(self):
        old = self.run_sample()
        self.assertEqual(self.determine.call_count, 1)
        self.assertEqual(self.judge.call_count, 10)
        self.assertEqual(self.calls, ['questions'] + ['answers'] * 10)
        self.assertIsNone(old['best_tgt_path'])
        historical = deepcopy(old)
        artifacts = {p: Path(p).read_bytes() for p in [old['interactions_path']] +
                     [r['image_paths']['diff_heatmap'] for r in old['results']]}
        self.determine.reset_mock()
        self.judge.reset_mock()
        self.calls.clear()
        self.sample['tgt_paths'] = self.paths
        new = self.run_sample(old)
        self.determine.assert_not_called()
        self.assertEqual(self.calls, ['answers'] * 10)
        self.assertEqual(self.judge.call_count, 10)
        self.assertEqual(len(new['results']), 20)
        self.assertEqual(new['results'][:10], old['results'])
        self.assertEqual(old, historical)
        self.assertEqual([r['image_paths']['target'] for r in new['results']], self.paths)
        self.assertNotEqual(new['interactions_path'], old['interactions_path'])
        for path, content in artifacts.items():
            self.assertEqual(Path(path).read_bytes(), content)
        self.assertTrue(Path(new['auxiliary_image_dirs'][10]).name.startswith('10_'))
        saved = json.loads((self.root / 'out/sample/result.json').read_text())
        self.assertEqual(saved, new)
        for index in (0, 19):
            generate_html_report(saved, self.root / f'report{index}.html', index)

    def test_low_and_failed_reused_all_covered_zero_calls(self):
        old = self.run_sample()
        old['results'][1] = dict(results=[], score=None, error={'type': 'RuntimeError', 'message': 'offline failure'},
                                 image_paths={'source': str(self.source), 'target': self.paths[1]})
        self.determine.reset_mock(); self.judge.reset_mock()
        result = self.run_sample(old)
        self.determine.assert_not_called(); self.judge.assert_not_called()
        self.assertEqual(result['results'], old['results'])
        self.assertIsNone(result['best_tgt_path'])
        generate_html_report(result, self.root / 'failed.html', 1, annotate=True)
        html = (self.root / 'failed.html').read_text()
        self.assertIn('RUNTIME ERROR', html)
        self.assertNotIn('NOT QUALIFIED', html)
        # 删除失败条目即重试，其他候选仍复用。
        old['results'].pop(1)
        self.run_sample(old)
        self.assertEqual(self.judge.call_count, 1)

    def test_reorder_remove_and_selection_rules(self):
        old = self.run_sample()
        for index, entry in enumerate(old['results']):
            entry['score'] = dict(Q=True, C=True, E=.9, P=index / 10)
        self.sample['tgt_paths'] = [self.paths[2], self.paths[7], self.paths[0]]
        self.determine.reset_mock(); self.judge.reset_mock()
        new = self.run_sample(old)
        self.assertEqual([r['image_paths']['target'] for r in new['results']], self.sample['tgt_paths'])
        self.assertEqual(new['best_tgt_index'], 1)
        self.assertEqual(new['best_tgt_path'], self.paths[7])
        self.judge.assert_not_called(); self.determine.assert_not_called()
        old['results'][7]['score']['E'] = .1
        self.assertEqual(self.run_sample(old)['best_tgt_index'], 0)
        for entry in old['results']:
            entry['score']['E'] = None
            entry['score']['P'] = None
        self.assertEqual(self.run_sample(old)['best_tgt_index'], 0)

    def test_mixed_history_new_winner_and_reporting(self):
        self.sample['tgt_paths'] = self.paths[:2]
        old = self.run_sample()
        old['results'][1].update(score=None, error={'type': 'RuntimeError', 'message': 'failed'})
        self.sample['tgt_paths'] = [self.paths[1], self.paths[2], self.paths[0]]
        self.determine.reset_mock(); self.judge.reset_mock()
        def successful(**kwargs):
            entry, success, reason = self.evaluate(**kwargs)
            entry['score']['Q'] = True
            return entry, success, reason
        self.judge.side_effect = successful
        new = self.run_sample(old)
        self.assertEqual(new['best_tgt_index'], 1)
        self.assertEqual(new['best_tgt_path'], self.paths[2])
        self.assertEqual(self.judge.call_count, 1)
        self.determine.assert_not_called()
        saved = json.loads((self.root / 'out/sample/result.json').read_text())
        for index in range(3):
            generate_html_report(saved, self.root / f'mixed{index}.html', index)

    def test_cached_missing_file_still_raises_without_requests(self):
        old = self.run_sample()
        Path(self.paths[0]).unlink()
        self.determine.reset_mock(); self.judge.reset_mock()
        with self.assertRaises(FileNotFoundError):
            self.run_sample(old)
        self.determine.assert_not_called(); self.judge.assert_not_called()

    def test_history_without_questions_and_invalid_questions(self):
        old = self.run_sample()
        self.determine.reset_mock(); self.judge.reset_mock()
        with self.assertRaisesRegex(ValueError, '缺少可复用题目'):
            self.run_sample(existing_results=old['results'])
        with self.assertRaises(ValueError):
            self.run_sample(existing_question_infos=[{}], existing_results=old['results'])
        self.determine.assert_not_called(); self.judge.assert_not_called()

    def test_runtime_error_saved_raised_then_reused(self):
        self.sample['tgt_paths'] = self.paths[:2]
        Path(self.paths[0]).unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_sample(existing_question_infos=QUESTIONS)
        saved = json.loads((self.root / 'out/sample/result.json').read_text())
        self.assertEqual(len(saved['results']), 2)
        self.assertEqual(saved['results'][0]['error']['type'], 'FileNotFoundError')
        self.assertIsNone(saved['results'][0]['score'])
        self.assertEqual(self.judge.call_count, 1)
        self.judge.reset_mock()
        self.run_sample(saved)
        self.judge.assert_not_called()
        generate_html_report(saved, self.root / 'missing.html', 0)

    def test_model_error_keeps_exception_and_logs(self):
        self.sample['tgt_paths'] = self.paths[:1]
        self.judge.side_effect = RuntimeError('model unavailable')
        with self.assertRaisesRegex(RuntimeError, 'model unavailable'):
            self.run_sample(existing_question_infos=QUESTIONS)
        saved = json.loads((self.root / 'out/sample/result.json').read_text())
        self.assertEqual(saved['results'][0]['error']['message'], 'model unavailable')
        self.assertTrue(Path(saved['results'][0]['interactions_path']).is_file())

    def test_missing_source_no_generation(self):
        self.source.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_sample()
        self.determine.assert_not_called(); self.judge.assert_not_called()

    def test_empty_parameters_and_legacy_log_reference(self):
        old = self.run_sample(existing_question_infos=[], existing_results=[])
        legacy = deepcopy(old['results'])
        for entry in legacy:
            entry.pop('interactions_path')
        new = self.run_sample(existing_question_infos=QUESTIONS, existing_results=legacy,
                              existing_interactions_path=old['interactions_path'])
        self.assertEqual(new['results'][0]['interactions_path'], old['interactions_path'])
        self.assertNotIn('interactions_path', legacy[0])

    def test_manual_incremental_example_offline(self):
        old = self.run_sample()
        self.determine.reset_mock(); self.judge.reset_mock()
        original = m.run_one_sample
        captured = []
        def run_locally(**kwargs):
            # 手动示例路径只用于演示；离线替换为临时图片及输出根目录。
            kwargs['sample']['src_path'] = str(self.source)
            kwargs['sample']['tgt_paths'] = self.paths
            kwargs['auxiliary_root'] = self.root / 'incremental'
            captured.append(original(**kwargs))
        with patch.object(m.Path, 'read_text', return_value=json.dumps(old)), patch.object(m, 'run_one_sample', side_effect=run_locally):
            m.test_incremental()
        self.determine.assert_not_called()
        self.assertEqual(self.judge.call_count, 10)
        self.assertEqual(len(captured[0]['results']), 20)

    def test_help_direct_and_module(self):
        for command, cwd in [([sys.executable, str(ROOT / 'src/orchestrator/run_one_sample.py'), '--help'], ROOT),
                             ([sys.executable, '-m', 'src.orchestrator.run_one_sample', '--help'], ROOT),
                             ([sys.executable, '-m', 'rubric_learning_v10.src.orchestrator.run_one_sample', '--help'], ROOT.parent)]:
            run = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('--auxiliary-root', run.stdout)


if __name__ == '__main__':
    unittest.main()
