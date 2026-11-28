"""Durable pilot acceptance -> remaining lightweight index -> whole-shard batch pipeline."""
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from original_pairs_lib import ROOT, atomic, sha, db, plan, valid_side, export

SRC=Path(__file__).resolve().parent

def command(*args):
    result=subprocess.run([sys.executable,str(SRC/args[0]),*args[1:]])
    if result.returncode: raise RuntimeError(f'{args[0]} exited {result.returncode}')

def pilot_snapshot(c,ids):
    result={}
    for oid in ids:
        pair=c.execute('SELECT metadata FROM pairs WHERE id=?',(oid,)).fetchone()
        assert pair, f'Missing pair {oid}'
        assert json.loads(pair[0])['instruction_pair_status']=='unverified'
        sides=c.execute("SELECT side,metadata FROM sides WHERE id=? AND status='verified'",(oid,)).fetchall()
        assert {s for s,m in sides}=={'src','tgt'},oid
        for side,raw in sides:
            m=json.loads(raw); assert valid_side(m,True),oid
            result[(oid,side)]={**m,'mtime_ns':(ROOT/m['path']).stat().st_mtime_ns}
    return result

def stage(name,**kwargs):
    atomic(ROOT / 'outputs/state/omniedit_original/pipeline_status.json',{'stage':name,'time':time.time(),'pid':os.getpid(),**kwargs})
    print(f'PIPELINE {name}',flush=True)

def main():
    lockpath=ROOT / 'outputs/state/omniedit_original/pipeline.lock'; lockpath.parent.mkdir(parents=True,exist_ok=True)
    with lockpath.open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        stage('waiting_for_current_download')
        # Let an already-running manual pilot finish before taking over.
        with (ROOT / 'outputs/state/omniedit_original/download.lock').open('a') as download_lock:
            fcntl.flock(download_lock,fcntl.LOCK_EX)
            fcntl.flock(download_lock,fcntl.LOCK_UN)
        p=plan(); c=db()
        acceptance_path=ROOT / 'data/omniedit/plans/pilot_acceptance.json'
        if not acceptance_path.exists():
            stage('pilot_download')
            command('download_original_pairs.py','pilot','--range-pilot')
            selection=json.loads((ROOT / 'data/omniedit/plans/pilot_ids.json').read_text()); ids=selection['ids']
            before=pilot_snapshot(c,ids)
            stage('pilot_recovery_tests')
            command('test_original_pairs_recovery.py')
            command('download_original_pairs.py','pilot','--range-pilot')
            assert pilot_snapshot(c,ids)==before,'Rerun changed verified files'
            # Real upstream-image single-side repair, preserving the removed side as a backup.
            oid=ids[0]; m=before[(oid,'tgt')]; target=ROOT/m['path']; held=target.with_name(target.name+'.pilot-held')
            if not held.exists(): os.replace(target,held)
            try:
                command('download_original_pairs.py','pilot','--range-pilot')
                after=pilot_snapshot(c,ids)
                for key,old in before.items():
                    assert after[key]['sha256']==old['sha256']
                    if key!=(oid,'tgt'): assert after[key]['mtime_ns']==old['mtime_ns']
                held.unlink()
            except BaseException:
                if not target.exists() and held.exists(): os.replace(held,target)
                raise
            size=sum(m['bytes'] for m in after.values())
            atomic(acceptance_path,{'passed':True,'time':time.time(),'plan_sha256':sha(ROOT / 'data/omniedit/plans/frozen_plan.json'),'pairs':len(ids),'images':len(after),'bytes':size,'coverage':selection,'checks':['full decode','original-byte hash equality','idempotent real-data rerun','real-data single-side repair','process interruption and corruption fixture tests'],'estimated_final_bytes_with_20pct_margin':int(size/len(ids)*p['counts']['pairs']*1.2)})
        stage('full_lightweight_index')
        command('download_original_pairs.py','index')
        if (ROOT / 'outputs/state/omniedit_original/STOP').exists(): stage('stopped'); return
        stage('batch_download')
        result=subprocess.run([sys.executable,str(SRC/'download_original_pairs.py'),'batch'])
        summary=export(c,p)
        stage('complete' if summary['complete'] else 'partial',returncode=result.returncode,summary=summary)
        if not summary['complete']: raise SystemExit(2)

if __name__=='__main__':
    if '--detach' in sys.argv:
        (ROOT / 'logs/omniedit').mkdir(parents=True,exist_ok=True)
        with (ROOT / 'logs/omniedit/original_pairs_pipeline.log').open('ab',buffering=0) as output:
            process=subprocess.Popen([sys.executable,'-u',__file__],stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        print(json.dumps({'pid':process.pid,'log':str(ROOT / 'logs/omniedit/original_pairs_pipeline.log')}))
        raise SystemExit(0)
    try: main()
    except Exception as exc:
        stage('failed',error=str(exc)); raise
