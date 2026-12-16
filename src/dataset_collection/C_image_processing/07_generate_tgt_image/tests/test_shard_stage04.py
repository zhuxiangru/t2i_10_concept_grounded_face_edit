import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import shard_stage04 as s


def row(uid):
    return dict(uid=uid,image_in_taxonomy={'in_taxonomy':True},label={'is_human_centric':True},
                real_image_ref_info={'size':{'short_side':1024},'aesthetic_clipscore':8},
                classify_info={'in_taxonomy':True},real_image_ref_portrait_info={'is_portrait':True,'aesthetic_score':8},
                forward_info={'summary':{'forward_verdict':'pass'}},target_image_info={'candidates':[]})


def write(p, rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(''.join(json.dumps(r)+'\n' for r in rows))


class Stage04ShardsTest(unittest.TestCase):
    def test_run_config_allows_only_image_limit_change(self):
        script = (s.MODULE/'scripts/run.sh').read_text()
        blocks = [part.split('\nPYSHARDCONFIG', 1)[0]
                  for part in script.split("<<'PYSHARDCONFIG'\n")[1:]]
        self.assertEqual(len(blocks), 4)
        for block in blocks:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/'run_config.json'
                def run(limit, q='5'):
                    args = ['-', str(path), str(limit), '512', '5.5', '7', q, '6', '6', '6']
                    with patch.object(sys, 'argv', args):
                        exec(compile(block, 'shard_config', 'exec'), {})
                run(10)
                run(20)
                self.assertEqual(json.loads(path.read_text())['max_images'], 20)
                run(5)
                with self.assertRaises(SystemExit):
                    run(20, q='6')
                self.assertEqual(json.loads(path.read_text())['max_images'], 5)

    def test_prepare_resume_checkpoint_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,'MODULE',Path(tmp)):
            module=Path(tmp); source=module/'outputs/03_judge_and_select_best/omniedit_original/original/hc_labeled.jsonl'
            out=module/'outputs/04_loop_generate_until_pass/omniedit_original/original/hc_labeled.jsonl'
            rows=[row('a'),row('b')];write(source,rows);write(out,[row('a'),row('outside')])
            write(Path(str(out)+'.resume.jsonl'),[row('b')])
            write(Path(str(out)+'.candidate_checkpoint.jsonl'),[{'uid':'b','result':{'saved':True}}])
            root=module/'shards';s.prepare(root,'omniedit_original','original',2)
            b=root/f'shard_{s.bucket("b",2):04d}'
            self.assertIn('saved',(b/'results.jsonl.candidate_checkpoint.jsonl').read_text())
            self.assertIn('"b"',(b/'results.jsonl.resume.jsonl').read_text())
            cfg=dict(s.DEFAULT_THRESHOLDS,max_images=10,min_short_side=512,min_aesthetic_clip=5.5,min_aesthetic_portrait=7)
            for i in range(2):
                d=root/f'shard_{i:04d}';(d/'run_config.json').write_text(json.dumps(cfg))
                records=[json.loads(l) for l in (d/'input.jsonl').read_text().splitlines()]
                for r in records:
                    r['loop_edited_image_info']={'final_status':'accepted'}
                    r['select_edited_image_info']={'selection_version':s.SELECTION_VERSION,'evaluation_config':s.DEFAULT_THRESHOLDS,'judged_candidates':[]}
                write(d/'results.jsonl',records)
                s.verify_shard(root,i)
            with patch.object(s.common,'verify_shard',s.verify_shard):s.common.merge(SimpleNamespace(work_root=root))
            merged=[json.loads(l) for l in out.read_text().splitlines()]
            self.assertEqual({r['uid'] for r in merged},{'a','b','outside'})
            self.assertEqual(len(list(out.parent.glob('*.bak'))),1)
            self.assertTrue((root/'merged.json').exists())

    def test_error_cannot_be_marked_complete_and_source_change_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,'MODULE',Path(tmp)):
            module=Path(tmp);source=module/'outputs/03_judge_and_select_best/omniedit_original/original/hc_labeled.jsonl'
            write(source,[row('a')]);root=module/'shards';s.prepare(root,'omniedit_original','original',1)
            d=root/'shard_0000'
            cfg=dict(s.DEFAULT_THRESHOLDS,max_images=10,min_short_side=512,min_aesthetic_clip=5.5,min_aesthetic_portrait=7)
            (d/'run_config.json').write_text(json.dumps(cfg));write(d/'results.jsonl',[row('a')])
            with self.assertRaises(SystemExit):s.verify_shard(root,0)
            m=s.common.load_manifest(root);source.write_text(source.read_text()+'\n')
            with self.assertRaises(SystemExit):s.check_sources(m)

if __name__=='__main__':unittest.main()
