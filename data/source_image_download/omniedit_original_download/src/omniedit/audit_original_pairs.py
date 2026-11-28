"""Export deterministic manifests and reconcile against the unchanged frozen denominator."""
import argparse
import json
import sqlite3
from original_pairs_lib import ROOT, plan, export, valid_side, sha

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--verify-files',action='store_true'); parser.add_argument('--export',action='store_true',help='Explicitly replace derived manifests; default is read-only'); args=parser.parse_args()
    c=sqlite3.connect(f'file:{ROOT / "outputs/state/omniedit_original/download.sqlite"}?mode=ro',uri=True)
    p=plan()
    assert c.execute("SELECT value FROM binding WHERE key='plan_sha256'").fetchone()[0]==sha(ROOT / 'data/omniedit/plans/frozen_plan.json')
    if args.export:
        summary=export(c,p,args.verify_files)
    else:
        complete=set(); invalid=[]; image_bytes=0
        for (oid,) in c.execute('SELECT id FROM pairs'):
            sides=c.execute("SELECT side,metadata FROM sides WHERE id=? AND status='verified'",(oid,)).fetchall()
            good={}
            for side,raw in sides:
                meta=json.loads(raw)
                try:
                    if args.verify_files and not valid_side(meta,True): raise ValueError('File size/hash mismatch')
                    good[side]=meta
                except Exception as exc: invalid.append({'id':oid,'side':side,'error':str(exc)})
            if set(good)=={'src','tgt'}:
                complete.add(oid); image_bytes+=sum(m['bytes'] for m in good.values())
        linked=sum(r['omni_edit_id'] in complete for r in map(json.loads,(ROOT / 'data/omniedit/manifests/gie_cases.jsonl').open()))
        indexed=c.execute('SELECT count(*) FROM shards WHERE indexed=1').fetchone()[0]
        located=c.execute('SELECT count(*) FROM locations').fetchone()[0]
        summary={'revision':p['revision'],'expected_pairs':p['counts']['pairs'],'complete_pairs':len(complete),'complete_images':2*len(complete),'linked_cases':linked,'complete_pair_bytes':image_bytes,'indexed_shards':indexed,'total_shards':len(p['shards']),'located_ids':located,'unlocated_ids':p['counts']['pairs']-located,'missing_ids_confirmed':p['counts']['pairs']-located if indexed==len(p['shards']) else None,'invalid_files':invalid,'historical_errors':c.execute('SELECT count(*) FROM errors').fetchone()[0],'complete':len(complete)==p['counts']['pairs'] and indexed==len(p['shards'])}
    print(json.dumps(summary,indent=2))
    raise SystemExit(0 if summary['complete'] else 2)
