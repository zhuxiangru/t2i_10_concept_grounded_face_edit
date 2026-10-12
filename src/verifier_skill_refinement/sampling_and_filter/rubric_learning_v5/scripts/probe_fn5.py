"""探路: 用 style-vs-identity 补丁跑 5 个 FN, 看是否修好. 独立输出, 不碰主结果.
Usage: python3 -m rubric_learning_v5.scripts.probe_fn5
"""
import json, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).parent.parent.parent
sys.path.insert(0,str(ROOT))
from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths

BLINDED=ROOT/"rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl"
OUT=Path("/tmp/fn5_patched.jsonl")
FN5=[l.strip() for l in open("/tmp/fn5_uids.txt") if l.strip()]

def run_one(c):
    u=c["uid"]
    try:
        src,tgt=resolve_paths(u,c["op"],c.get("source_subset",""))
        r=judge_uid(uid=u,op=c["op"],instruction=c["instruction"],
                    src_path=src,tgt_path=tgt,
                    task_context=c.get("task_context","precision_edit"),verbose=False)
        return u,r,None
    except Exception as e:
        return u,None,f"{type(e).__name__}: {e}"

def main():
    meta={json.loads(l)["uid"]:json.loads(l) for l in BLINDED.open() if l.strip()}
    cases=[meta[u] for u in FN5 if u in meta]
    OUT.write_text("")
    with ThreadPoolExecutor(max_workers=3) as ex:
        for u,r,err in ex.map(run_one,cases):
            if err: print(f"{u[:20]} ERROR {err}",flush=True); continue
            agg=r.get("aggregated") or {}
            print(f"{u[:20]} -> {agg.get('verdict')} min={agg.get('min_score')} driver={agg.get('min_score_dp')}",flush=True)
            with OUT.open("a") as f: f.write(json.dumps(r,ensure_ascii=False)+"\n")
    print("done ->",OUT)

if __name__=="__main__": main()
