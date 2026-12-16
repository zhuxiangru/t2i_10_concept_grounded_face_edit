#!/usr/bin/env python3
"""Apply only selection changes from a completed, stable audit; backup each input."""
import argparse
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone
from audit_selection import signature, audit_record, MODULE
sys.path.insert(0, str(MODULE))
from scripts.selection_refresh import refresh_record

def sync_manifests(path, backup, report, stamp):
    """Selection-only replacement preserves shard membership; refresh matching signatures."""
    old = {'size': backup.stat().st_size, 'mtime_ns': backup.stat().st_mtime_ns}
    new = {'size': path.stat().st_size, 'mtime_ns': path.stat().st_mtime_ns}
    roots = {Path(f['file']).parent.parent for f in report['files'] if f['kind']=='shard'}
    for root in roots:
        manifest = root/'manifest.json'
        if not manifest.exists(): continue
        data=json.loads(manifest.read_text()); changed=False
        for field in ('input','output','questions'):
            if data.get(field+'_file')==str(path) and data.get(field+'_signature')==old:
                data[field+'_signature']=new;changed=True
        signatures=data.get('source_signatures',{})
        if signatures.get(str(path))==old:
            signatures[str(path)]=new;changed=True
        if changed:
            os.link(manifest,manifest.with_name('manifest.json.audit_backup_'+stamp))
            temp=manifest.with_name('manifest.json.audit_tmp_'+stamp)
            temp.write_text(json.dumps(data,ensure_ascii=False,indent=2))
            os.replace(temp,manifest)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report', type=Path)
    args=ap.parse_args()
    report=json.loads(args.report.read_text())
    if not report.get('completed') or not report.get('stable'):
        raise SystemExit('Audit is incomplete or inputs changed; finish audit first')
    if report['totals'].get('audit_errors',0):
        raise SystemExit('Resolve audit errors before applying')
    plans=[]
    for item in report['files']:
        if not item['counts'].get('changed_records'): continue
        path=Path(item['file'])
        if signature(path)!=item['signature']:
            raise SystemExit(f'Input changed since audit: {path}')
        changes={}
        for raw in Path(item['details']).read_text().splitlines():
            row=json.loads(raw)
            if row['issue']=='selection_changed':changes[row['line']]=row
        plans.append((path,item,changes))
    journal=args.report.with_name('applied.jsonl')
    if journal.exists():raise SystemExit('Apply journal already exists; inspect before retrying')
    with ExitStack() as stack:
        # Keep all audited shards idle during formal and shard result updates.
        for item in report['files']:
            if item['kind'] != 'shard': continue
            lock=stack.enter_context(Path(item['file']).with_name('run.lock').open('a'))
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        log=stack.enter_context(journal.open('x'))
        for path,item,changes in plans:
            if signature(path)!=item['signature']:
                raise RuntimeError(f'Input changed before update: {path}')
            stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            backup=path.with_name(path.name+'.audit_backup_'+stamp)
            tmp=None
            try:
                with tempfile.NamedTemporaryFile('wb',dir=path.parent,prefix=path.name+'.audit_tmp_',delete=False) as out:
                    tmp=Path(out.name)
                    with path.open('rb') as inp:
                        for number,raw in enumerate(inp,1):
                            if number in changes:
                                r=json.loads(raw);expected=changes[number]
                                _,actual=audit_record(r)
                                if r.get('uid')!=expected['uid'] or actual is None or actual.get('new')!=expected['new']:
                                    raise RuntimeError(f'Audit mismatch at {path}:{number}')
                                refresh_record(r)
                                raw=(json.dumps(r,ensure_ascii=False)+'\n').encode()
                            out.write(raw)
                    out.flush();os.fsync(out.fileno())
                if signature(path)!=item['signature']:raise RuntimeError(f'Input changed: {path}')
                os.chmod(tmp,path.stat().st_mode & 0o7777)
                os.link(path,backup);os.replace(tmp,path);tmp=None
                row=dict(file=str(path),backup=str(backup),changed=len(changes),signature=signature(path))
                log.write(json.dumps(row)+'\n');log.flush();os.fsync(log.fileno())
                print(json.dumps(row),flush=True)
                sync_manifests(path, backup, report, stamp)
            finally:
                if tmp is not None:tmp.unlink(missing_ok=True)
if __name__=='__main__':main()
