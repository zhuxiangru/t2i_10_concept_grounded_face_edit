"""Synthetic-only checks: no pipeline modules/models or formal outputs are used."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'src/check_record_fields_consistency.py'
spec = importlib.util.spec_from_file_location('audit_pipeline', SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class IntegrityTests(unittest.TestCase):
    def pair(self, a, b, edge='07/03', **kwargs):
        with tempfile.TemporaryDirectory() as d:
            source, target = Path(d)/'a.jsonl', Path(d)/'b.jsonl'
            source.write_text(''.join(json.dumps(r)+'\n' for r in a))
            target.write_text(''.join(json.dumps(r)+'\n' for r in b))
            before = source.read_bytes(), target.read_bytes()
            details=io.StringIO()
            result=audit.compare_pair(edge,source,target,details,**kwargs)
            self.assertEqual(before,(source.read_bytes(),target.read_bytes()))
            return result,details.getvalue()

    def test_allowed_addition_and_order_independent_uid_join(self):
        result,_=self.pair([{'uid':'a','x':1},{'uid':'b','x':2}],
                           [{'uid':'b','x':2,'select_edited_image_info':{'status':'accepted'}},
                            {'uid':'a','x':1}])
        self.assertEqual(result['status'],'pass')
        self.assertEqual(result['counts']['matched_records'],2)

    def test_null_records_do_not_pass_equal_line_counts(self):
        result,text=self.pair([{'uid':'a'},{'uid':'b'}],[None,None])
        self.assertEqual(result['counts']['non_object_record'],2)
        self.assertEqual(result['counts']['input_uid_missing_from_output'],2)
        self.assertEqual(result['status'],'differences')

    def test_nested_addition_does_not_hide_existing_fields(self):
        result,text=self.pair([{'uid':'a','real_image_ref_info':{'size':{'width':10}}}],
            [{'uid':'a','real_image_ref_info':{'size':{'width':20},'aesthetic_clipscore':8}}],'05/02')
        self.assertIn('/real_image_ref_info/size/width',text)
        self.assertEqual(result['counts']['inherited_field_changed'],1)
        self.assertEqual(result['counts']['allowed_addition'],1)

    def test_existing_owned_field_not_silently_ignored(self):
        result,_=self.pair([{'uid':'a','forward_info':{'instruction':'old'}}],
                          [{'uid':'a','forward_info':{'instruction':'new'}}],'06/04')
        self.assertEqual(result['counts']['existing_stage_field_changed'],1)

    def test_candidates_append_allowed_old_change_detected(self):
        old={'uid':'a','target_image_info':{'candidates':[{'image_path':'a','metadata':1}]}}
        new={'uid':'a','target_image_info':{'candidates':[{'image_path':'a','metadata':1},{'image_path':'b'}]},
             'select_edited_image_info':{'selected':None},'loop_edited_image_info':{'rounds':[]}}
        result,_=self.pair([old],[new],'07/04')
        self.assertEqual(result['status'],'pass')
        new['target_image_info']['candidates'][0]['metadata']=2
        result,_=self.pair([old],[new],'07/04')
        self.assertEqual(result['counts']['candidate_removed_changed_or_reordered'],1)

    def test_missing_null_and_types_differ(self):
        result,_=self.pair([{'uid':'a','x':None,'y':True}], [{'uid':'a','y':1}])
        self.assertEqual(result['counts']['inherited_field_removed'],1)
        self.assertEqual(result['counts']['inherited_field_changed'],1)

    def test_duplicates_and_uid_loss(self):
        result,_=self.pair([{'uid':'a'},{'uid':'a'},{'uid':'b'}],[{'uid':'a'},{'uid':'a'},{'uid':'c'}])
        for key in ['duplicate_input_uid','duplicate_output_uid','input_uid_missing_from_output','output_uid_not_in_input']:
            self.assertEqual(result['counts'][key],1)
        self.assertEqual(result['counts']['ambiguous_input_uid'],2)

    def test_question_side_edge_and_cleanup(self):
        result,_=self.pair([{'uid':'a','question_generation_info':{'q':'one'}}],
                          [{'uid':'a','question_generation_info':{'q':'two'}}],'07/03-questions')
        self.assertEqual(result['counts']['question_source_mismatch'],1)
        result,_=self.pair([{'uid':'a','question_generation_info':None}],[{'uid':'a'}])
        self.assertEqual(result['status'],'pass')

    def test_sampling_never_reports_pass(self):
        result,_=self.pair([{'uid':'a'}],[{'uid':'a'}],limit=1)
        self.assertEqual(result['status'],'sampled_not_conclusive')

    def test_stage04_update_does_not_hide_upstream_question_change(self):
        result,_=self.pair([{'uid':'a','question_generation_info':{'q':'old'},
                            'select_edited_image_info':{'best':[0]}}],
                          [{'uid':'a','question_generation_info':{'q':'new'},
                            'select_edited_image_info':{'best':[1]}}],'07/04')
        self.assertEqual(result['counts']['inherited_field_changed'],1)
        self.assertEqual(result['counts']['declared_stage04_update'],1)

    def test_concurrent_input_change_is_not_a_pass(self):
        original=audit.scan
        def changing_scan(path,side,counts,emit,limit):
            yield from original(path,side,counts,emit,limit)
            if side=='input':
                with path.open('ab') as f:
                    f.write(b'{"uid":"late"}\n')
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a',Path(d)/'b'
            a.write_text('{"uid":"a"}\n'); b.write_text(a.read_text())
            with mock.patch.object(audit,'scan',changing_scan):
                result=audit.compare_pair('07/03',a,b,io.StringIO())
            self.assertEqual(result['status'],'unstable')
            self.assertEqual(result['counts']['file_changed_during_audit'],1)

    def test_prunes_history_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ['current','_archive','backup','2026-10-29','some_shards','pending']:
                p=root/name/'hc_labeled.jsonl'; p.parent.mkdir(); p.write_text('{}\n')
            (root/'linked').symlink_to(root/'current',target_is_directory=True)
            self.assertEqual(set(audit.files(root,'')),{'current/hc_labeled.jsonl'})

    def test_invalid_json_and_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a',Path(d)/'b';a.write_text('{bad}\n\n');b.write_text('{}\n')
            result=audit.compare_pair('07/03',a,b,io.StringIO())
            self.assertEqual(result['counts']['invalid_json'],1)
            self.assertEqual(result['counts']['missing_or_invalid_uid'],1)
            result=audit.compare_pair('07/03',a,None,io.StringIO())
            self.assertEqual(result['status'],'incomplete')


if __name__ == '__main__':
    unittest.main()
