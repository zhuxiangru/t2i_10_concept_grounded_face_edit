"""Integration test: real Parquet bytes, process death after SRC commit, resume/corruption."""
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image
import original_pairs_lib as lib
import download_original_pairs as dl

OID='task_obj_add_123'

def child(root, crash):
    lib.ROOT=dl.ROOT=root
    c=lib.db()
    c.execute('INSERT OR IGNORE INTO locations VALUES(?,?,?,?,?)',(OID,'fixture.parquet',0,0,'addition')); c.commit()
    class Connection:
        def execute(self,*a,**kw): return c.execute(*a,**kw)
        def commit(self):
            c.commit()
            if crash and c.execute("SELECT 1 FROM sides WHERE side='src' AND status='verified'").fetchone(): os._exit(75)
    assert dl.extract(Connection(),{'dataset':'fixture','revision':'fixed'}, {'path':'fixture.parquet'}, {OID:{'expected_task':'addition'}},None,root/'fixture.parquet',{})

def main():
    with tempfile.TemporaryDirectory(prefix='omniedit_recovery_test_') as tmp:
        root=Path(tmp); (root/'data/omniedit/plans').mkdir(parents=True)
        (root/'data/omniedit/plans/frozen_plan.json').write_text('{}')
        images=[]
        for fmt,color in [('PNG','red'),('JPEG','blue')]:
            b=io.BytesIO(); Image.new('RGB',(17,19),color).save(b,format=fmt); images.append(b.getvalue())
        pq.write_table(pa.Table.from_pylist([{'omni_edit_id':OID,'task':'addition','src_img':{'bytes':images[0],'path':None},'edited_img':{'bytes':images[1],'path':None},'edited_prompt_list':['unchanged instruction'],'sc_reasoning':'official text unchanged'}]),root/'fixture.parquet')
        class LocalRange(io.BytesIO):
            transferred=0
            def __init__(self,*args,**kwargs): super().__init__((root/'fixture.parquet').read_bytes())
        dl.RangeFile=LocalRange
        found,_,_,_=dl.index_one({'dataset':'fixture','revision':'fixed'},{'path':'fixture.parquet','size':1},{OID:{'expected_task':'addition'}})
        assert found==[(OID,'fixture.parquet',0,0,'addition')]
        found,_,_,_=dl.index_one({'dataset':'fixture','revision':'fixed'},{'path':'fixture.parquet','size':1},{'task_style_1':{'expected_task':'style'}})
        assert not found
        def run(crash=False):
            result=subprocess.run([sys.executable,__file__,'--child',str(root),'crash' if crash else 'resume'])
            assert result.returncode==(75 if crash else 0),result.returncode
        run(True)
        src=root/f'outputs/source_images/omniedit_original/addition/{OID}.png'
        tgt=root/f'outputs/target_images/omniedit_original/addition/{OID}.jpg'
        assert src.read_bytes()==images[0] and not tgt.exists()
        stamp=src.stat().st_mtime_ns
        run(); assert src.stat().st_mtime_ns==stamp and tgt.read_bytes()==images[1]
        stamps=(src.stat().st_mtime_ns,tgt.stat().st_mtime_ns)
        run(); assert stamps==(src.stat().st_mtime_ns,tgt.stat().st_mtime_ns)
        tgt.unlink(); run(); assert src.stat().st_mtime_ns==stamp and tgt.read_bytes()==images[1]
        tgt.write_bytes(b'corrupt'); run(); assert tgt.read_bytes()==images[1]
        c=sqlite3.connect(root/'outputs/state/omniedit_original/download.sqlite')
        c.execute("UPDATE sides SET status='writing' WHERE side='src'"); c.commit()
        run(); assert src.stat().st_mtime_ns==stamp
        assert c.execute('SELECT count(*) FROM pairs').fetchone()[0]==1
        assert c.execute("SELECT count(*) FROM sides WHERE status='verified'").fetchone()[0]==2
        assert json.loads(c.execute('SELECT metadata FROM pairs').fetchone()[0])['official_metadata']['sc_reasoning']=='official text unchanged'
        print('PASS: process interruption, resume, single-side repair, idempotence, corruption repair, exact bytes/formats, metadata preservation')

if __name__=='__main__':
    if len(sys.argv)>1: child(Path(sys.argv[2]),sys.argv[3]=='crash')
    else: main()
