"""Pinned original OmniEdit pairs: index, stratified pilot, resume and batch extraction."""
import argparse
import bisect
import concurrent.futures
import fcntl
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path
import requests
import pyarrow.parquet as pq
from original_pairs_lib import ROOT, atomic, sha, plan, requests_by_id, db, error, url, RangeFile, validate_bytes, valid_side, export, retry_wait

log=logging.getLogger('original_pairs')
CACHE=Path('/tmp/omniedit_original_pairs')

def index_one(p, shard, wanted):
    with RangeFile(url(p,shard['path']),shard['size']) as remote:
        pf=pq.ParquetFile(remote)
        found=[]
        ordered=sorted(wanted)
        id_column=next(i for i in range(pf.metadata.row_group(0).num_columns) if pf.metadata.row_group(0).column(i).path_in_schema=='omni_edit_id')
        task_column=next(i for i in range(pf.metadata.row_group(0).num_columns) if pf.metadata.row_group(0).column(i).path_in_schema=='task')
        for rg in range(pf.num_row_groups):
            meta=pf.metadata.row_group(rg)
            stats=meta.column(id_column).statistics
            if stats and stats.has_min_max:
                start=bisect.bisect_left(ordered,stats.min)
                if start==len(ordered) or ordered[start]>stats.max: continue
            task_stats=meta.column(task_column).statistics
            constant_task=task_stats.min if task_stats and task_stats.has_min_max and task_stats.min==task_stats.max and task_stats.null_count==0 else None
            table=pf.read_row_group(rg,columns=['omni_edit_id'] if constant_task else ['omni_edit_id','task'])
            for rownum,row in enumerate(table.to_pylist()):
                oid=row['omni_edit_id']
                if oid in wanted:
                    task=constant_task or row['task']
                    if task!=wanted[oid]['expected_task']: raise ValueError(f'Task conflict: {oid}: {task}')
                    found.append((oid,shard['path'],rg,rownum,task))
        return found,remote.transferred,pf.metadata.num_rows,pf.num_row_groups

def index(c,p,wanted,limit=None):
    pending=[s for s in p['shards'] if not c.execute('SELECT 1 FROM shards WHERE path=? AND indexed=1',(s['path'],)).fetchone()]
    # Spread initial probes across the release, which is ordered by task.
    priority={n:i for i,n in enumerate([570,200,350,450,100,300,500,550,250,400,50,150])}
    pending.sort(key=lambda s:(priority.get(int(Path(s['path']).name.split('-')[1]),1000),s['path']))
    if limit: pending=pending[:limit]
    # Lightweight index requests only; image extraction concurrency remains one.
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for shard, fut in zip(pending, bounded_map(pool,lambda s:index_one(p,s,wanted),pending,3)):
            try:
                found,nbytes,rows,rgs=fut.result()
                with c:
                    for loc in found:
                        prior=c.execute('SELECT shard,rg,rownum,task FROM locations WHERE id=?',(loc[0],)).fetchone()
                        if prior and tuple(prior)!=loc[1:]: raise ValueError(f'Duplicate official ID: {loc[0]}: {prior} vs {loc[1:]}')
                        c.execute('INSERT OR IGNORE INTO locations VALUES(?,?,?,?,?)',loc)
                    c.execute('INSERT INTO shards(path,indexed,range_bytes) VALUES(?,1,?) ON CONFLICT(path) DO UPDATE SET indexed=1,range_bytes=excluded.range_bytes',(shard['path'],nbytes))
                log.info('INDEX %s rows=%s row_groups=%s hits=%s transferred=%s full_size=%s',shard['path'],rows,rgs,len(found),nbytes,shard['size'])
                atomic(ROOT / 'outputs/state/omniedit_original/index_progress.json',{'time':time.time(),'indexed_shards':c.execute('SELECT count(*) FROM shards WHERE indexed=1').fetchone()[0],'total_shards':len(p['shards']),'located_ids':c.execute('SELECT count(*) FROM locations').fetchone()[0],'range_bytes':c.execute('SELECT sum(range_bytes) FROM shards').fetchone()[0]})
            except Exception as exc:
                error(c,'index',shard['path'],exc); log.exception('INDEX FAILED %s',shard['path'])
    indexed=c.execute('SELECT count(*) FROM shards WHERE indexed=1').fetchone()[0]
    if indexed==len(p['shards']):
        found={r[0] for r in c.execute('SELECT id FROM locations')}
        atomic(ROOT / 'outputs/manifests/omniedit_original/missing_ids.json', sorted(set(wanted)-found))
        if len(found)!=len(wanted): log.error('MISSING upstream IDs: %s',len(wanted)-len(found))
    return indexed

def bounded_map(pool,fn,items,n):
    it=iter(items); queue=[]
    for _ in range(n):
        try: queue.append(pool.submit(fn,next(it)))
        except StopIteration: break
    while queue:
        f=queue.pop(0)
        yield f
        try: queue.append(pool.submit(fn,next(it)))
        except StopIteration: pass

def pilot_selection(c,wanted):
    path=ROOT / 'data/omniedit/plans/pilot_ids.json'
    if path.exists(): return set(json.loads(path.read_text())['ids'])
    locations={r[0]:r[1:] for r in c.execute('SELECT id,shard,rg,rownum FROM locations')}
    located=set(locations)
    locality=lambda oid:locations[oid]
    # Pick across all five retained prefixes, three branches and shared UID pairs.
    selected=set()
    for prefix in sorted({r['prefix'] for r in wanted.values()}):
        options=sorted((i for i in located if wanted[i]['prefix']==prefix),key=locality)
        if not options: raise ValueError(f'Pilot needs indexed examples of {prefix}')
        selected.update(options[:18])
    for branch in ('original','rewrite','complex'):
        if any(branch in wanted[i]['branches'] for i in selected): continue
        options=sorted((i for i in located if branch in wanted[i]['branches']),key=locality)
        if not options: raise ValueError(f'Pilot needs {branch}')
        selected.add(options[0])
    shared=sorted(i for i in located if len(wanted[i]['gie_uids'])>1)
    if not shared: raise ValueError('Pilot needs shared image pair')
    if not any(len(wanted[i]['gie_uids'])>1 for i in selected): selected.add(shared[0])
    for oid in sorted(located,key=locality):
        if len(selected)>=100: break
        selected.add(oid)
    atomic(path,{'ids':sorted(selected),'prefixes':sorted({wanted[i]['prefix'] for i in selected}),'branches':sorted({b for i in selected for b in wanted[i]['branches']}),'shared_pairs':sum(len(wanted[i]['gie_uids'])>1 for i in selected)})
    return selected

def download_shard(p,s):
    CACHE.mkdir(parents=True,exist_ok=True)
    dst=CACHE/Path(s['path']).name
    if dst.exists() and dst.stat().st_size==s['size'] and sha(dst)==s['lfs']['oid']: return dst
    part=dst.with_suffix('.parquet.partial')
    if shutil.disk_usage(CACHE).free < 2*max(x['size'] for x in p['shards'])+(2<<30): raise OSError('Insufficient cache space')
    for attempt in range(6):
        try:
            offset=part.stat().st_size if part.exists() else 0
            if offset>s['size']: raise ValueError('Oversized partial shard')
            if offset<s['size']:
                headers={'Accept-Encoding':'identity'}
                if offset: headers['Range']=f'bytes={offset}-'
                address=url(p,s['path'])+f'?download=true&resume={offset}&attempt={attempt}&t={int(time.time())}'
                with requests.get(address,headers=headers,stream=True,timeout=(30,120)) as r:
                    if r.status_code==429:
                        retry_wait(r,30); continue
                    r.raise_for_status()
                    if offset and r.status_code==200: offset=0
                    if r.status_code==206 and r.headers.get('Content-Range')!=f"bytes {offset}-{s['size']-1}/{s['size']}": raise ValueError('Incorrect resume range')
                    with part.open('ab' if offset else 'wb') as f:
                        for b in r.iter_content(4<<20): f.write(b)
                        f.flush(); os.fsync(f.fileno())
            if part.stat().st_size!=s['size']: raise IOError('Shard length mismatch')
            if sha(part)!=s['lfs']['oid']:
                # Preserve failed bytes for diagnosis, start a fresh download next time.
                os.replace(part,part.with_name(part.name+f'.bad-{int(time.time())}'))
                raise IOError('Shard LFS SHA256 mismatch')
            os.replace(part,dst); log.info('SHARD downloaded/verified %s bytes=%s',s['path'],s['size']); return dst
        except (requests.RequestException,IOError) as exc:
            log.warning('SHARD retry %s attempt=%s %s',s['path'],attempt+1,exc)
            if attempt==5: raise
            time.sleep(min(2**attempt,30))
    raise IOError('Shard download retries exhausted')

def reviewed_decisions():
    decisions={}
    for path in (ROOT / 'outputs/review/omniedit_original').glob('*review*/*provenance_decisions.jsonl'):
        for line in path.open():
            row=json.loads(line); oid=row.get('omni_edit_id')
            if oid: decisions[oid]={'record':row,'source_file':str(path.relative_to(ROOT))}
    return decisions

def extract(c,p,shard,wanted,selected,source,decisions):
    pf=pq.ParquetFile(source)
    work={}
    for oid,rg,rownum,task in c.execute('SELECT id,rg,rownum,task FROM locations WHERE shard=?',(shard['path'],)):
        if selected is not None and oid not in selected: continue
        sides=c.execute("SELECT side,metadata FROM sides WHERE id=? AND status='verified'",(oid,)).fetchall()
        if len(sides)==2 and all(valid_side(json.loads(m)) for _,m in sides) and c.execute('SELECT 1 FROM pairs WHERE id=?',(oid,)).fetchone(): continue
        work.setdefault(rg,[]).append((oid,rownum,task))
    ok=True
    for rg, rows in work.items():
        required_fields=set()
        for oid,_,_ in rows:
            for side,field in (('src','src_img'),('tgt','edited_img')):
                saved=c.execute("SELECT metadata FROM sides WHERE id=? AND side=? AND status='verified'",(oid,side)).fetchone()
                if not saved or not valid_side(json.loads(saved[0])): required_fields.add(field)
        columns=[name for name in pf.schema_arrow.names if name not in ('src_img','edited_img') or name in required_fields]
        # Arrow batches bound decoded image bytes in memory even for large row groups.
        needed={rownum:(oid,task) for oid,rownum,task in rows}
        start=0
        for batch in pf.iter_batches(batch_size=8,row_groups=[rg],columns=columns):
            relevant=[(i,needed[start+i]) for i in range(batch.num_rows) if start+i in needed]
            for i,(oid,task) in relevant:
                try:
                    row={name:batch.column(j)[i].as_py() for j,name in enumerate(batch.schema.names)}
                    assert row['omni_edit_id']==oid and row['task']==task==wanted[oid]['expected_task'], 'Indexed row mismatch'
                    assert re.fullmatch(r'[A-Za-z0-9_-]+',oid) and task in ('addition','removal','swap','style')
                    metadata={k:v for k,v in row.items() if k not in ('src_img','edited_img')}
                    record={'omni_edit_id':oid,'dataset':p['dataset'],'dataset_revision':p['revision'],'split':'train','shard':shard['path'],'row_group':rg,'row_in_group':start+i,'official_metadata':metadata,'instruction_pair_status':'unverified','project_preferred_original_side':'src' if task in ('removal','style') else 'tgt','provenance_basis':decisions.get(oid,{'type':'project_category_inference','caveat':'not individually verified; swap is not proof of independent Background Swap workflow'})}
                    old=c.execute('SELECT metadata FROM pairs WHERE id=?',(oid,)).fetchone()
                    encoded=json.dumps(record,ensure_ascii=False,sort_keys=True)
                    if old and old[0]!=encoded: raise ValueError('Official metadata conflict')
                    for side,field in (('src','src_img'),('tgt','edited_img')):
                        prior=c.execute('SELECT metadata FROM sides WHERE id=? AND side=?',(oid,side)).fetchone()
                        if prior and valid_side(json.loads(prior[0])):
                            c.execute("UPDATE sides SET status='verified' WHERE id=? AND side=?",(oid,side)); c.commit()
                            continue
                        obj=row[field]; b=obj.get('bytes') if isinstance(obj,dict) else None
                        meta,ext=validate_bytes(b)
                        output_root = ROOT / 'outputs/source_images/omniedit_original' if side == 'src' else ROOT / 'outputs/target_images/omniedit_original'
                        path=output_root/task/(oid+'.'+ext)
                        meta['path']=str(path.relative_to(ROOT)); meta['original_field']=field
                        if prior:
                            prev=json.loads(prior[0])
                            if prev['sha256']!=meta['sha256']: raise ValueError('Conflicting original bytes')
                            if valid_side(prev): continue
                        path.parent.mkdir(parents=True,exist_ok=True)
                        c.execute('INSERT OR REPLACE INTO sides VALUES(?,?,?,?)',(oid,side,'writing',json.dumps(meta))); c.commit()
                        tmp=path.with_name(path.name+'.partial')
                        with tmp.open('wb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
                        assert sha(tmp)==meta['sha256']
                        os.replace(tmp,path)
                        c.execute('UPDATE sides SET status=? WHERE id=? AND side=?',('verified',oid,side)); c.commit()
                    c.execute('INSERT OR REPLACE INTO pairs VALUES(?,?)',(oid,encoded)); c.commit()
                except Exception as exc:
                    c.execute("UPDATE sides SET status='retryable_error' WHERE id=? AND status!='verified'",(oid,)); c.commit()
                    ok=False; error(c,'extract',oid,exc); log.exception('PAIR FAILED %s',oid)
            start+=batch.num_rows
    return ok

def run(c,p,wanted,selected=None,range_mode=False,keep_cache=False):
    decisions=reviewed_decisions()
    ids=selected if selected is not None else set(wanted)
    shardnames={s for oid,s in c.execute('SELECT id,shard FROM locations') if oid in ids}
    shards=[s for s in p['shards'] if s['path'] in shardnames]
    if selected is None:
        # A completed shard is skipped only after validating its recorded output hashes.
        pending=[]
        for s in shards:
            rows=c.execute('SELECT id FROM locations WHERE shard=?',(s['path'],)).fetchall()
            done=True
            for (oid,) in rows:
                metas=c.execute("SELECT metadata FROM sides WHERE id=? AND status='verified'",(oid,)).fetchall()
                if len(metas)!=2 or not all(valid_side(json.loads(m)) for (m,) in metas) or not c.execute('SELECT 1 FROM pairs WHERE id=?',(oid,)).fetchone(): done=False; break
            if not done: pending.append(s)
        shards=pending
    # One whole-shard prefetch while the previous shard is extracted.
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future=pool.submit(download_shard,p,shards[0]) if shards and not range_mode else None
    failures=0
    try:
        for n,s in enumerate(shards):
            if (ROOT / 'outputs/state/omniedit_original/STOP').exists():
                log.warning('STOP requested; no further shard extraction'); break
            try:
                if shutil.disk_usage(ROOT).free < (20<<30): raise OSError('Output free space below 20 GiB')
                if range_mode:
                    source=RangeFile(url(p,s['path']),s['size'],budget=s['size']*2)
                else:
                    current=future
                    source=current.result()
                    future=pool.submit(download_shard,p,shards[n+1]) if n+1<len(shards) else None
                try: ok=extract(c,p,s,wanted,selected,source,decisions)
                finally:
                    if range_mode:
                        log.info('PILOT range transferred=%s shard=%s',source.transferred,s['path']); source.close()
                if ok and selected is None:
                    c.execute('UPDATE shards SET complete=1 WHERE path=?',(s['path'],)); c.commit()
                    if not keep_cache: source.unlink()
                if not ok: failures+=1
                count=c.execute('SELECT count(*) FROM pairs').fetchone()[0]
                log.info('PROGRESS shards=%s/%s pair_metadata=%s/%s failures=%s',n+1,len(shards),count,len(wanted),failures)
                atomic(ROOT / 'outputs/state/omniedit_original/live_progress.json',{'time':time.time(),'shards_processed_this_run':n+1,'shards_this_run':len(shards),'pair_metadata':count,'expected_pairs':len(wanted),'failed_shards_this_run':failures})
            except Exception as exc:
                failures+=1; error(c,'shard',s['path'],exc); log.exception('SHARD FAILED %s',s['path'])
                if not range_mode:
                    # Keep at most two cached shards even if extraction failed.
                    break
    finally: pool.shutdown(wait=True)
    return failures

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('mode',choices=['index','pilot','batch']); ap.add_argument('--limit',type=int); ap.add_argument('--range-pilot',action='store_true'); ap.add_argument('--keep-cache',action='store_true')
    args=ap.parse_args()
    (ROOT / 'logs/omniedit').mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(ROOT / 'logs/omniedit/original_pairs_download.log')])
    lockpath=ROOT / 'outputs/state/omniedit_original/download.lock'; lockpath.parent.mkdir(parents=True,exist_ok=True)
    with lockpath.open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=plan()
        for entry in p['artifacts']: assert sha(entry['path'])==entry['sha256'], 'Frozen manifest changed'
        if p['differences'] or p['counts'].get('unresolved'): raise ValueError('Resolve frozen scope differences before downloading')
        wanted=requests_by_id(); c=db()
        if args.mode=='index': index(c,p,wanted,args.limit)
        else:
            selected=pilot_selection(c,wanted) if args.mode=='pilot' else None
            if args.mode=='batch':
                assert c.execute('SELECT count(*) FROM shards WHERE indexed=1').fetchone()[0]==len(p['shards']), 'Finish lightweight index first'
                assert (ROOT / 'data/omniedit/plans/pilot_acceptance.json').exists(), 'Pilot acceptance required'
                acceptance=json.loads((ROOT / 'data/omniedit/plans/pilot_acceptance.json').read_text())
                assert acceptance['plan_sha256']==sha(ROOT / 'data/omniedit/plans/frozen_plan.json') and acceptance['passed'] is True
                required=acceptance['estimated_final_bytes_with_20pct_margin']
                stored=c.execute("SELECT metadata FROM sides WHERE status='verified'").fetchall()
                required-=sum(json.loads(m)['bytes'] for (m,) in stored)
                assert shutil.disk_usage(ROOT).free>required, 'Insufficient output capacity against pilot estimate'
            run(c,p,wanted,selected,args.range_pilot,args.keep_cache)
        summary=export(c,p); print(json.dumps(summary,indent=2))
        if args.mode=='batch' and not summary['complete']: raise SystemExit(2)

if __name__=='__main__': main()
