"""A2 抗噪评测 runner: 复用固定 Detector ROI 池, 跳过 Detector 重采样.

消除 N=3 采样噪声(altypo实测35% ROI单次不稳→跑间±10分波动), 用于干净隔离
下游改动(Classifier/Judge/聚合/authorized_here等)的真实效果。

固定池: rounds/round3/fixed_roi_pool_altypo.json (从altypo抽的Detector ROI)
输出: 用环境变量 OUT_TAG 命名, 默认 fixedroi。
Usage:
  cd sampling_and_filter
  OUT_TAG=authonly_fixed CASE_WORKERS=3 python3 -m rubric_learning_v5.scripts.run_train96_fixedroi
"""
from __future__ import annotations
import json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v5.orchestrator.judge_uid import judge_uid
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths

V5 = Path(__file__).parent.parent
ARCHIVE = ROOT / "rubric_learning_archive"
BLINDED = ARCHIVE / "rounds/round2/blinded_input_v4_10_train96.jsonl"
POOL = Path(os.environ.get("POOL_FILE", str(V5 / "rounds/round3/fixed_roi_pool_altypo.json")))
TAG = os.environ.get("OUT_TAG", "fixedroi")
OUTPUT = V5 / f"rounds/round3/v5_train96_{TAG}.jsonl"
CASE_WORKERS = int(os.environ.get("CASE_WORKERS", "3"))
_lock = threading.Lock()


def _process(case, pool, idx, total):
    uid = case["uid"]
    fixed = pool.get(uid)
    if fixed is None:
        print(f"[{idx}/{total}] SKIP {uid}: 不在固定池", flush=True)
        return None
    print(f"[{idx}/{total}] START {uid} op={case['op']} (fixed {len(fixed)} ROI)", flush=True)
    try:
        src, tgt = resolve_paths(uid, case["op"], case.get("source_subset", ""))
    except FileNotFoundError as e:
        print(f"[{idx}/{total}] SKIP {uid}: {e}", flush=True)
        return None
    t0 = time.time()
    try:
        result = judge_uid(
            uid=uid, op=case["op"], instruction=case["instruction"],
            src_path=src, tgt_path=tgt,
            task_context=case.get("task_context", "precision_edit"),
            fixed_rois=fixed, verbose=False,
        )
    except Exception as e:
        print(f"[{idx}/{total}] ERROR {uid} after {time.time()-t0:.1f}s: {type(e).__name__}: {e}", flush=True)
        return None
    with _lock:
        with OUTPUT.open("a") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
    agg = result.get("aggregated", {})
    print(f"[{idx}/{total}] DONE {uid} -> {agg.get('verdict','?')} min={agg.get('min_score','?')} "
          f"[{time.time()-t0:.1f}s]", flush=True)
    return result


def main():
    pool = json.load(open(POOL))
    cases = [json.loads(l) for l in BLINDED.open() if l.strip()]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # 智能续跑(2026-08-03): 只跳过"成功判分"的case, 重跑 unscored/errored/缺失的。
    # 撞403波时补跑只做失败的, 不浪费好结果, 也绝不删整文件。
    # 保留已有好结果: 读现有输出, 只留成功判分的行, 重写文件(去掉坏行), 其uid标done。
    scored = {}  # uid -> good record line
    if OUTPUT.exists():
        # 先备份(绝不无痕覆盖)
        import shutil
        bak = OUTPUT.with_suffix(OUTPUT.suffix + f".bak_{int(time.time())}")
        shutil.copy(OUTPUT, bak)
        for l in OUTPUT.open():
            if not l.strip():
                continue
            try:
                r = json.loads(l); u = r["uid"]
            except Exception:
                continue
            agg = r.get("aggregated") or {}
            v = agg.get("verdict")
            good = v not in (None, "errored") and agg.get("severity") != "unscored"
            if good:
                scored[u] = l  # 成功判分, 保留(后写者覆盖前写者=取最新好结果)
        # 重写输出, 只留成功判分的行(丢弃 unscored/errored, 它们会被重跑)
        with OUTPUT.open("w") as f:
            for l in scored.values():
                f.write(l if l.endswith("\n") else l + "\n")
        print(f"智能续跑: 保留{len(scored)}个成功判分(备份{bak.name}), 重跑其余")
    done = set(scored.keys())
    if done:
        cases = [c for c in cases if c["uid"] not in done]
        print(f"Resume: {len(done)} scored-done, {len(cases)} to (re)run")
    total = len(cases)
    print(f"A2固定ROI跑: {total} case, 池={len(pool)}, OUT={OUTPUT.name}, workers={CASE_WORKERS}", flush=True)
    t = time.time()
    with ThreadPoolExecutor(max_workers=CASE_WORKERS) as ex:
        futs = [ex.submit(_process, c, pool, i, total) for i, c in enumerate(cases, 1)]
        for fu in as_completed(futs):
            try: fu.result()
            except Exception as e: print(f"UNCAUGHT {type(e).__name__}: {e}", flush=True)
    print(f"\ndone -> {OUTPUT} (wall={time.time()-t:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
