"""Download src images from OmniEdit-Filtered-1.2M parquet files,
serving MULTIPLE subsets in a single pass.

Why this version
----------------
The single-subset version (download_omniedit_parquet.py) needs to download
all 572 parquet files (~2.86 TB) once per subset. With 3 subsets
(original/complex/rewrite), that triples to 8.6 TB.

This merged version downloads each parquet ONCE and writes hits to all
applicable subset output dirs. So 2.86 TB total, ~50% saving vs running
2 single-subset processes in parallel.

Workflow:
  Load 3 TSVs -> { omni_edit_id: [(uid, subset), ...] }
  For each parquet 0..571:
    wget -c, read omni_edit_id + src_img
    For each row whose oid is in our dict:
      For each (uid, subset) tuple:
        write outputs/oi_nonpico/<subset>/<uid>.jpg if missing
    delete parquet
"""

import argparse
import json
import logging
import os
import subprocess
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

HF_BASE = "https://huggingface.co/datasets/TIGER-Lab/OmniEdit-Filtered-1.2M/resolve/main/data"
NUM_PARQUETS = 572


def load_merged_ids(tsv_paths):
    """Build {omni_edit_id: [(uid, subset_name), ...]} from multiple TSVs.

    tsv_paths: dict {subset_name: tsv_path}
    """
    id_to_targets = {}
    for subset, tsv_path in tsv_paths.items():
        n = 0
        with open(tsv_path) as f:
            for line in f:
                line = line.rstrip()
                if not line:
                    continue
                uid, ref = line.split("\t", 1)
                fname = ref.rsplit("/", 1)[-1]
                oid = fname.rsplit(".", 1)[0]
                id_to_targets.setdefault(oid, []).append((uid, subset))
                n += 1
        log.info(f"  {subset}: loaded {n} uids from {tsv_path}")
    n_total_targets = sum(len(v) for v in id_to_targets.values())
    log.info(f"merged: {n_total_targets} (uid, subset) pairs across "
             f"{len(id_to_targets)} unique omni_edit_ids")
    return id_to_targets


def already_extracted(subset_dirs):
    """Count uid.jpg files in each subset dir."""
    counts = {}
    for subset, d in subset_dirs.items():
        if d.exists():
            counts[subset] = sum(1 for f in d.iterdir()
                                 if f.is_file() and f.suffix == ".jpg")
        else:
            counts[subset] = 0
    return counts


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def wget_part(url, dst_path, max_retries=10):
    """Download via wget -c with byte resume."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, max_retries + 1):
        cmd = ["wget", "-c", "--quiet", "--tries=3",
               "--read-timeout=120", "--connect-timeout=60",
               url, "-O", str(dst_path)]
        rc = subprocess.call(cmd)
        if rc == 0 and dst_path.exists() and dst_path.stat().st_size > 1000:
            return dst_path
        log.warning(f"  wget attempt {attempt}/{max_retries} failed (rc={rc}) "
                    f"for {dst_path.name}; retrying ...")
        time.sleep(min(2 ** attempt, 60))
    raise RuntimeError(f"wget gave up after {max_retries}: {url}")


def process_parquet(parquet_path, id_to_targets, subset_dirs,
                    manifest_paths, errors_paths,
                    progress_bars, counters):
    """Read one parquet, write hits to per-subset output dirs.

    Returns dict of newly-extracted counts per subset.
    """
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(parquet_path)
    n_rows = pf.metadata.num_rows
    log.info(f"  reading {parquet_path.name} ({n_rows} rows)")

    work_by_rg = {}
    n_hits = 0
    n_work_oids = 0
    n_already = 0
    for rg_i in range(pf.num_row_groups):
        table_ids = pf.read_row_group(rg_i, columns=['omni_edit_id'])
        ids_arr = table_ids.column('omni_edit_id').to_pylist()
        for row_i, oid in enumerate(ids_arr):
            if oid not in id_to_targets:
                continue
            n_hits += 1
            targets = id_to_targets[oid]
            # 新布局：所有 omniedit 子集共用一个目录，文件名是原始 id。
            # 同一个 oid 无论被几个 (uid,subset) 引用，磁盘上只存一份。
            out_dir = subset_dirs[targets[0][1]]
            if (out_dir / f"{oid}.jpg").exists():
                n_already += len(targets)
            else:
                work_by_rg.setdefault(rg_i, []).append((row_i, oid, targets))
                n_work_oids += 1

    if not n_hits:
        log.info(f"  hits: 0 / {n_rows}")
        return {s: 0 for s in subset_dirs}

    log.info(f"  hits: {n_hits} / {n_rows}  -> "
             f"{n_work_oids} oids need work, {n_already} (uid,sub) already on disk")
    if not work_by_rg:
        return {s: 0 for s in subset_dirs}

    new_per_subset = {s: 0 for s in subset_dirs}
    for rg_i, rows in work_by_rg.items():
        table = pf.read_row_group(rg_i, columns=['src_img'])
        src_imgs = table.column('src_img')
        for row_i, oid, missing in rows:
            img_struct = src_imgs[row_i].as_py()
            img_bytes = img_struct.get('bytes') if isinstance(img_struct, dict) else None
            if not img_bytes:
                sub = missing[0][1]
                counters[sub]['err'] += 1
                append_jsonl(errors_paths[sub], {
                    "id": oid,
                    "uids": [{"uid": u, "subset": s2} for u, s2 in missing],
                    "parquet": parquet_path.name,
                    "status": "error", "error": "no image bytes",
                })
                continue

            sub = missing[0][1]
            out_path = subset_dirs[sub] / f"{oid}.jpg"
            uids_row = [{"uid": u, "subset": s2} for u, s2 in missing]
            tmp = out_path.with_suffix(out_path.suffix + ".tmp")
            try:
                with open(tmp, "wb") as f:
                    f.write(img_bytes)
                os.replace(tmp, out_path)
                counters[sub]['ok'] += 1
                new_per_subset[sub] += 1
                append_jsonl(manifest_paths[sub], {
                    "id": oid, "uids": uids_row,
                    "parquet": parquet_path.name,
                    "path": str(out_path), "bytes": len(img_bytes),
                    "status": "ok",
                })
                progress_bars[sub].update(1)
                progress_bars[sub].set_postfix(
                    ok=counters[sub]['ok'],
                    err=counters[sub]['err'],
                )
            except OSError as e:
                counters[sub]['err'] += 1
                err_row = {
                    "id": oid, "uids": uids_row,
                    "parquet": parquet_path.name,
                    "path": str(out_path), "bytes": 0,
                    "status": "error", "error": f"{type(e).__name__}: {e}",
                }
                append_jsonl(manifest_paths[sub], err_row)
                append_jsonl(errors_paths[sub], err_row)

    return new_per_subset


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tsv_dir", default="../filter_user_text_experiments/data/output/04_need_ids")
    ap.add_argument("--output_root", default="outputs/oi_nonpico")
    ap.add_argument("--tmp_dir", default="",
                    help="default: <output_root>/_parquet_tmp_omniedit_merged")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=NUM_PARQUETS)
    ap.add_argument("--subsets", default="omniedit_original,omniedit_complex,omniedit_rewrite",
                    help="comma-separated subset names (each must have a TSV)")
    ap.add_argument("--prefetch", type=int, default=1,
                    help="how many parquets to keep downloading ahead of the reader (1 = double-buffer)")
    args = ap.parse_args()

    subsets = args.subsets.split(",")
    output_root = Path(args.output_root)
    tsv_dir = Path(args.tsv_dir)
    tmp_dir = Path(args.tmp_dir) if args.tmp_dir else (output_root / "_parquet_tmp_omniedit_merged")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    log.info("=" * 60)
    log.info(f"subsets:      {subsets}")
    log.info(f"tsv dir:      {tsv_dir}")
    log.info(f"output root:  {output_root}")
    log.info(f"tmp dir:      {tmp_dir}")
    log.info(f"parquet range: [{args.start}, {args.end})")
    log.info("=" * 60)

    # Build subset dirs and per-subset paths
    subset_dirs = {}
    manifest_paths = {}
    errors_paths = {}
    tsv_paths = {}
    for sub in subsets:
        d = output_root / sub
        d.mkdir(parents=True, exist_ok=True)
        subset_dirs[sub] = d
        manifest_paths[sub] = d / "manifest.jsonl"
        errors_paths[sub] = d / "errors.jsonl"
        tsv_paths[sub] = tsv_dir / f"{sub}.tsv"

    id_to_targets = load_merged_ids(tsv_paths)

    # Initial state per subset
    counters = {s: {'ok': 0, 'err': 0, 'skipped': 0} for s in subsets}
    progress_bars = {}
    for sub in subsets:
        # n_target: count uids in this subset (one omni_edit_id can contribute
        # multiple uids to the same subset rarely; usually 1)
        n_target = sum(1 for v in id_to_targets.values()
                       for _, s in v if s == sub)
        n_already = already_extracted({sub: subset_dirs[sub]})[sub]
        log.info(f"{sub}: target={n_target:,}  already={n_already:,}  "
                 f"to extract={n_target - n_already:,}")
        progress_bars[sub] = tqdm(total=n_target, initial=n_already,
                                  desc=sub, unit="img",
                                  dynamic_ncols=True, smoothing=0.05,
                                  position=list(subsets).index(sub))

    download_pool = ThreadPoolExecutor(max_workers=max(args.prefetch + 1, 1),
                                       thread_name_prefix="dl")
    pending = deque()
    next_to_submit = args.start
    prefetch_depth = args.prefetch + 1

    def submit_next():
        nonlocal next_to_submit
        if next_to_submit >= args.end:
            return
        fname = f"train-{next_to_submit:05d}-of-00571.parquet"
        url = f"{HF_BASE}/{fname}"
        local = tmp_dir / fname
        fut = download_pool.submit(wget_part, url, local)
        pending.append((next_to_submit, fname, local, fut))
        next_to_submit += 1

    try:
        while len(pending) < prefetch_depth and next_to_submit < args.end:
            submit_next()

        while pending:
            i, fname, local, fut = pending.popleft()
            log.info(f"\n[{i+1}/{args.end - args.start}] downloading {fname}")
            try:
                fut.result()
            except Exception as e:
                log.error(f"  failed to download {fname}: {e}")
                submit_next()
                continue

            try:
                process_parquet(local, id_to_targets, subset_dirs,
                                manifest_paths, errors_paths,
                                progress_bars, counters)
            except Exception as e:
                log.error(f"  failed to process {fname}: {e}")
            finally:
                try:
                    local.unlink()
                except FileNotFoundError:
                    pass

            submit_next()

            done_subsets = []
            for sub in subsets:
                target = sum(1 for v in id_to_targets.values()
                             for _, s in v if s == sub)
                done = already_extracted({sub: subset_dirs[sub]})[sub]
                if done >= target:
                    done_subsets.append(sub)
            if len(done_subsets) == len(subsets):
                log.info(f"all {len(subsets)} subsets complete, exiting early")
                for _, _, _, f in pending:
                    f.cancel()
                break
    finally:
        download_pool.shutdown(wait=False)
        for bar in progress_bars.values():
            bar.close()

    log.info("=" * 60)
    log.info("DONE")
    for sub in subsets:
        log.info(f"  {sub}: ok={counters[sub]['ok']:,}  "
                 f"err={counters[sub]['err']:,}")


if __name__ == "__main__":
    main()
