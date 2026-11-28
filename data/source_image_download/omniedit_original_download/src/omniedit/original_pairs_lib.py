"""Shared immutable-plan, exact-range, image validation and durable-state helpers."""
import io
import json
import os
import sqlite3
import time
import hashlib
from email.utils import parsedate_to_datetime
import requests
from pathlib import Path
from PIL import Image
from build_original_pair_plan import ROOT, atomic, sha

def plan():
    return json.loads((ROOT / 'data/omniedit/plans/frozen_plan.json').read_text())

def requests_by_id():
    return {r['omni_edit_id']:r for r in map(json.loads, (ROOT / 'data/omniedit/manifests/image_requests.jsonl').open())}

def db():
    p = ROOT / 'outputs/state/omniedit_original/download.sqlite'; p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p, timeout=60)
    c.execute('PRAGMA journal_mode=DELETE')
    c.execute('PRAGMA synchronous=FULL')
    c.executescript('''
      CREATE TABLE IF NOT EXISTS locations(id TEXT PRIMARY KEY, shard TEXT, rg INTEGER, rownum INTEGER, task TEXT);
      CREATE TABLE IF NOT EXISTS shards(path TEXT PRIMARY KEY, indexed INTEGER DEFAULT 0, range_bytes INTEGER DEFAULT 0, complete INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS pairs(id TEXT PRIMARY KEY, metadata TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS sides(id TEXT, side TEXT, status TEXT, metadata TEXT, PRIMARY KEY(id,side));
      CREATE TABLE IF NOT EXISTS errors(time REAL, stage TEXT, id TEXT, error TEXT);
      CREATE TABLE IF NOT EXISTS binding(key TEXT PRIMARY KEY, value TEXT);
    ''')
    digest = sha(ROOT / 'data/omniedit/plans/frozen_plan.json')
    old = c.execute("SELECT value FROM binding WHERE key='plan_sha256'").fetchone()
    if old: assert old[0] == digest, 'State belongs to a different frozen plan'
    else: c.execute("INSERT INTO binding VALUES('plan_sha256',?)", (digest,)); c.commit()
    return c

def error(c, stage, oid, exc):
    record = {'time':time.time(), 'stage':stage, 'id':oid, 'error':str(exc)}
    c.execute('INSERT INTO errors VALUES(?,?,?,?)', tuple(record.values())); c.commit()
    p = ROOT / 'outputs/manifests/omniedit_original/download_errors.jsonl'; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('a') as f: f.write(json.dumps(record)+'\n'); f.flush(); os.fsync(f.fileno())

def url(p, shard):
    return f"https://huggingface.co/datasets/{p['dataset']}/resolve/{p['revision']}/{shard}"

def retry_wait(response, default):
    value=response.headers.get('Retry-After')
    try: delay=float(value) if value is not None else default
    except ValueError: delay=max(0,parsedate_to_datetime(value).timestamp()-time.time())
    deadline=time.monotonic()+max(0,delay)
    while time.monotonic()<deadline: time.sleep(min(60,deadline-time.monotonic()))

class RangeFile(io.RawIOBase):
    """No speculative readahead: refuse 200 or an incorrect Content-Range."""
    def __init__(self, address, size, budget=16<<20):
        self.address, self.size, self.budget = address, size, budget
        self.pos = self.transferred = 0
        self.session = requests.Session()
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self, offset, whence=0):
        self.pos = offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
        if not 0 <= self.pos <= self.size: raise ValueError('seek outside file')
        return self.pos
    def read(self, n=-1):
        n = min(self.size-self.pos, n if n>=0 else self.size-self.pos)
        if not n: return b''
        if self.transferred+n > self.budget: raise RuntimeError('Range byte budget exceeded')
        start, end = self.pos, self.pos+n-1
        for attempt in range(5):
            try:
                # Unique query prevents proxy caches reusing a different Range response.
                address = self.address + f'?download=true&range={start}-{end}&attempt={attempt}'
                with self.session.get(address, headers={'Range':f'bytes={start}-{end}', 'Accept-Encoding':'identity'}, stream=True, timeout=(30,120)) as r:
                    if r.status_code in (429,500,502,503,504):
                        retry_wait(r,2**attempt); continue
                    r.raise_for_status()
                    if r.status_code != 206 or r.headers.get('Content-Range') != f'bytes {start}-{end}/{self.size}':
                        raise RuntimeError(f'Unsafe Range response: {r.status_code} {r.headers.get("Content-Range")}')
                    b = r.raw.read(n+1)
                    self.transferred += len(b)
                    if len(b)!=n: raise IOError('Short/oversized range response')
                    self.pos += n
                    return b
            except (requests.RequestException, IOError):
                if attempt==4: raise
                time.sleep(min(2**attempt,30))
        raise IOError('Range retries exhausted')
    def close(self): self.session.close(); super().close()

def validate_bytes(b):
    if not b: raise ValueError('Missing original image bytes')
    with Image.open(io.BytesIO(b)) as im:
        im.load(); fmt=im.format; width,height=im.size
    ext = {'JPEG':'jpg','MPO':'mpo','PNG':'png','WEBP':'webp','GIF':'gif','TIFF':'tiff','BMP':'bmp'}.get(fmt)
    if not ext: raise ValueError(f'Unsupported actual format {fmt}')
    return {'sha256':hashlib.sha256(b).hexdigest(), 'bytes':len(b), 'format':fmt, 'width':width, 'height':height}, ext

def valid_side(meta, decode=False):
    path = ROOT/meta['path']
    if not path.is_file() or path.stat().st_size != meta['bytes'] or sha(path)!=meta['sha256']: return False
    if decode:
        with Image.open(path) as im: im.load()
    return True

def export(c, p, verify=False):
    out=ROOT / 'outputs/manifests/omniedit_original'; out.mkdir(parents=True,exist_ok=True)
    complete={}; total_bytes=0
    with (out/'omniedit_pairs.jsonl.partial').open('w') as f:
        for oid, raw in c.execute('SELECT id,metadata FROM pairs ORDER BY id'):
            sides={side:json.loads(m) for side,m in c.execute("SELECT side,metadata FROM sides WHERE id=? AND status='verified'",(oid,))}
            if verify: sides={k:v for k,v in sides.items() if valid_side(v,True)}
            record=json.loads(raw); record['sides']=sides
            record['status']='complete' if set(sides)=={'src','tgt'} else 'incomplete'
            f.write(json.dumps(record,ensure_ascii=False)+'\n')
            if record['status']=='complete': complete[oid]=sides
            total_bytes += sum(s['bytes'] for s in sides.values())
        f.flush(); os.fsync(f.fileno())
    os.replace(out/'omniedit_pairs.jsonl.partial',out/'omniedit_pairs.jsonl')
    linked=0
    with (out/'case_image_links.jsonl.partial').open('w') as f:
        for row in map(json.loads,(ROOT / 'data/omniedit/manifests/gie_cases.jsonl').open()):
            sides=complete.get(row['omni_edit_id'],{})
            linked+=bool(sides)
            f.write(json.dumps({'gie_uid':row['gie_uid'],'omni_edit_id':row['omni_edit_id'],'src_path':sides.get('src',{}).get('path'),'tgt_path':sides.get('tgt',{}).get('path'),'association_status':'complete' if sides else 'pending','instruction_pair_status':'unverified'})+'\n')
        f.flush(); os.fsync(f.fileno())
    os.replace(out/'case_image_links.jsonl.partial',out/'case_image_links.jsonl')
    indexed=c.execute('SELECT count(*) FROM shards WHERE indexed=1').fetchone()[0]
    summary={'revision':p['revision'],'plan_sha256':sha(ROOT / 'data/omniedit/plans/frozen_plan.json'),'expected_pairs':p['counts']['pairs'],'expected_cases':sum(p['counts'][k] for k in ('original','rewrite','complex')),'located_ids':c.execute('SELECT count(*) FROM locations').fetchone()[0],'indexed_shards':indexed,'total_shards':len(p['shards']),'complete_pairs':len(complete),'linked_cases':linked,'verified_bytes':total_bytes,'historical_errors':c.execute('SELECT count(*) FROM errors').fetchone()[0],'range_bytes':c.execute('SELECT coalesce(sum(range_bytes),0) FROM shards').fetchone()[0], 'updated_at':time.time()}
    summary['remaining_pairs']=summary['expected_pairs']-len(complete)
    summary['complete']=summary['remaining_pairs']==0 and indexed==len(p['shards'])
    atomic(out/'run_summary.json',summary)
    return summary
