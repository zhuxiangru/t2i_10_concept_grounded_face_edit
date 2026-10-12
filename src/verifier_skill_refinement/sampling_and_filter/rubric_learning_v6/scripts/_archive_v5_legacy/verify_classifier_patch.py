"""验证 Classifier 补丁: 跑 10 个 FP case, 看 driver ROI 的 M/P/F 是否改善、verdict 是否翻正.
输出到独立文件, 不碰主结果.
Usage: python3 -m rubric_learning_v6.scripts.verify_classifier_patch
"""
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
import sys; sys.path.insert(0, str(ROOT))
from rubric_learning_v6.orchestrator.judge_uid import judge_uid
from rubric_learning_v6.scripts.test_roi_detect_smoke5b import resolve_paths

ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
OUT = Path("/tmp/fp10_patch_verify.jsonl")

FP10 = [l.strip() for l in open("/tmp/fp10_uids.txt") if l.strip()]

def main():
    meta = {}
    for l in BLINDED.open():
        if l.strip():
            r = json.loads(l); meta[r["uid"]] = r
    OUT.write_text("")
    for i, uid in enumerate(FP10, 1):
        c = meta.get(uid)
        if not c:
            print(f"[{i}/10] {uid} NOT IN train96 input"); continue
        src, tgt = resolve_paths(uid, c["op"], c.get("source_subset", ""))
        print(f"[{i}/10] {uid} op={c['op']} ...", flush=True)
        try:
            res = judge_uid(uid=uid, op=c["op"], instruction=c["instruction"],
                            src_path=src, tgt_path=tgt,
                            task_context=c.get("task_context", "precision_edit"),
                            verbose=False)
        except Exception as e:
            print(f"    ERROR: {type(e).__name__}: {e}"); continue
        agg = res.get("aggregated") or {}
        v = agg.get("verdict")
        print(f"    -> verdict={v} min={agg.get('min_score')} driver={agg.get('min_score_dp')}", flush=True)
        with OUT.open("a") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(f"\ndone -> {OUT}")

if __name__ == "__main__":
    main()
