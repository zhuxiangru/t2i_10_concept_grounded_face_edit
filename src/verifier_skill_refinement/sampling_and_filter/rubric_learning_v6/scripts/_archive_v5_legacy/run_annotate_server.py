"""Label 2000 (or N) cases with gpt-5.4 verifier on the featurize server.

Scans outputs/{op}/attempts/generator/gpt-image-2/round0/png/ for generated
target images, matches metadata from outputs/{op}/all.jsonl, then calls
judge_uid with explicit src/tgt paths (bypasses resolve_paths entirely so
Mac-hardcoded path constants don't interfere).

Usage (on server):
    cd ~/work/t2i_10_concept_grounded_face_edit/sampling_and_filter
    nohup python3 -u /tmp/run_annotate_server.py \
        --n 2000 --case_workers 6 \
        --out rubric_learning_v6/rounds/round3/annotated_2000.jsonl \
        > /tmp/annotate_2000.log 2>&1 &
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit")
SF   = BASE / "src/verifier_skill_refinement/sampling_and_filter"

sys.path.insert(0, str(SF))
from rubric_learning_v6.orchestrator.judge_uid import judge_uid

PICO_SRC = BASE / "data/source_image_download/pico_image_download/outputs/oi_all/images"
GIE_SRC  = BASE / "data/source_image_download/gpt-image-1_5m_image_download/outputs/oi_nonpico"
TGT_BASE = SF / "outputs"

OPS = [
    "accessory_edit", "age_gender", "body_edit", "clothing_edit",
    "face_edit", "hair_edit", "identity_swap", "multi_person_edit",
    "other_human", "pose_action", "stylize_preserve_id", "stylize_symbolic",
]

_lock = threading.Lock()


def resolve_src(uid, source_subset):
    if uid.startswith("pico_"):
        p = PICO_SRC / f"{uid}.jpg"
        return str(p) if p.exists() else None
    # gie / nonpico
    cands = []
    if source_subset:
        cands.append(source_subset.replace("/", "_"))
        cands.append(source_subset)
    for c in cands:
        p = GIE_SRC / c / f"{uid}.jpg"
        if p.exists():
            return str(p)
    # fallback: scan
    hits = list(GIE_SRC.glob(f"*/{uid}.jpg"))
    return str(hits[0]) if hits else None


def build_manifest(n, seed=42):
    """Return a shuffled list of dicts with uid/op/instruction/src/tgt, length <= n."""
    pool = []
    for op in OPS:
        png_dir = TGT_BASE / op / "attempts/generator/gpt-image-2/round0/png"
        all_jsonl = TGT_BASE / op / "all.jsonl"
        if not png_dir.exists() or not all_jsonl.exists():
            continue
        pngs = {Path(p).stem for p in glob.glob(str(png_dir / "*.png"))}
        for line in open(all_jsonl):
            d = json.loads(line)
            uid = d["uid"]
            if uid not in pngs:
                continue
            src = resolve_src(uid, d.get("source_subset", ""))
            if not src:
                continue
            tgt = str(png_dir / f"{uid}.png")
            pool.append({"uid": uid, "op": op,
                         "instruction": d["instruction"],
                         "source_subset": d.get("source_subset", ""),
                         "src_path": src, "tgt_path": tgt})
    random.seed(seed)
    random.shuffle(pool)
    print(f"[manifest] pool={len(pool)}, sampling {min(n, len(pool))}", flush=True)
    return pool[:n]


def run_one(case, out_path, idx, total):
    uid  = case["uid"]
    op   = case["op"]
    t0   = time.time()
    try:
        res = judge_uid(
            uid=uid, op=op, instruction=case["instruction"],
            src_path=case["src_path"], tgt_path=case["tgt_path"],
            task_context="precision_edit",
            verbose=False,
        )
    except Exception as e:
        rec = {"uid": uid, "op": op, "status": "crash",
               "error": f"{type(e).__name__}: {e}",
               "elapsed_s": round(time.time() - t0, 1)}
        _write(out_path, rec)
        print(f"[{idx}/{total}] CRASH {uid}: {e}", flush=True)
        return rec

    dt = round(time.time() - t0, 1)
    if res.get("error"):
        rec = {"uid": uid, "op": op, "status": "verify_error",
               "error": res["error"], "elapsed_s": dt}
        _write(out_path, rec)
        print(f"[{idx}/{total}] ERROR {uid}: {res['error'][:70]} [{dt}s]", flush=True)
        return rec

    agg = res.get("aggregated") or {}
    # 2026-08-06 修复: 全程保留所有中间结果, 不再挑字段。
    # 把 judge_uid 返回的整个 res 原样存进 full_result (含 aggregated / per_roi_verdicts /
    # dp_evidence / Detector 输出 / 各阶段耗时等一切中间产物); 顶层再冗余几个常用字段方便读取。
    rec = {
        "uid": uid,
        "op": op,
        "status": "ok",
        "instruction": case["instruction"],
        "source_subset": case.get("source_subset", ""),
        "src_path": case["src_path"],
        "tgt_path": case["tgt_path"],
        "verdict": agg.get("verdict"),
        "min_score": agg.get("min_score"),
        "min_score_dp": agg.get("min_score_dp"),
        "dp_scores": agg.get("dp_scores"),  # 各维度分数（含 score、num_violations 等）
        "elapsed_s": dt,
        "elapsed": res.get("elapsed"),  # 各阶段耗时（修正字段名：phase_elapsed -> elapsed）
        "full_result": res  # 完整结果，包含 dp_evidence、per_roi 等所有字段
    }
    _write(out_path, rec)
    print(f"[{idx}/{total}] {uid} {op} -> {agg.get('verdict')} [{dt}s]", flush=True)
    return rec


def _write(path, rec):
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--case_workers", type=int, default=6)
    # --out 不传时自动生成带引擎+时间戳的文件名, 防止覆盖历史结果。
    # 要续跑上一批, 显式传 --out <旧文件名> 即可复用断点续传。
    ap.add_argument("--out", default="")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--probe", type=int, default=0, help="run only N cases for smoke test")
    args = ap.parse_args()

    if args.out:
        out_path = SF / args.out
    else:
        # 引擎名取自 config.ENGINE (定稿 gpt-5.4)
        try:
            from rubric_learning_v6.tools.llm_client.config import ENGINE as _ENG
        except Exception:
            _ENG = "engine"
        _n = args.probe if args.probe else args.n
        _ts = time.strftime("%Y%m%d_%H%M%S")
        out_path = SF / f"rubric_learning_v6/rounds/round3/annotated_{_n}_{_ENG}_{_ts}.jsonl"
    print(f"[main] output file: {out_path}", flush=True)

    # resume: skip already-done uids
    done = set()
    if out_path.exists():
        for line in open(out_path):
            line = line.strip()
            if line:
                d = json.loads(line)
                if d.get("status") == "ok":
                    done.add(d["uid"])
    print(f"[main] already done: {len(done)}", flush=True)

    n = args.probe if args.probe else args.n
    manifest = build_manifest(n + len(done), seed=args.seed)
    # max(0, ...): 已完成数 >= n 时切片长度会变负数, Python 会误解成"去掉末尾若干个"
    # 而不是"取 0 个", 导致明明已达标却又多跑一批。
    todo = [c for c in manifest if c["uid"] not in done][:max(0, n - len(done))]

    print(f"[main] to run: {len(todo)}, out: {out_path}", flush=True)
    print(f"[main] case_workers={args.case_workers}", flush=True)

    if not todo:
        print("[main] nothing to do", flush=True)
        return

    t0 = time.time()
    total = len(todo)
    with ThreadPoolExecutor(max_workers=args.case_workers) as ex:
        futs = [ex.submit(run_one, c, out_path, i, total)
                for i, c in enumerate(todo, 1)]
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:
                print(f"[main] case crash: {e}", flush=True)

    elapsed = time.time() - t0
    ok = sum(1 for l in open(out_path) if l.strip() and json.loads(l).get("status") == "ok")
    print(f"\n[main] done. wall={elapsed/60:.1f}min  ok={ok}/{total}", flush=True)


if __name__ == "__main__":
    main()
