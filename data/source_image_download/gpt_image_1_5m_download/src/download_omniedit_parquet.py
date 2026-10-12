"""Download src images from OmniEdit-Filtered-1.2M parquet files.

Why parquet path
----------------
The GPT-Image-Edit-1.5M tar.gz path is:
  - 3.5 TB to stream (must scan output/ before input/)
  - Frequent ChunkedEncodingError mid-stream
  - 14+ days estimated for 175 parts

The OmniEdit-Filtered-1.2M parquet path:
  - 2.86 TB total, but each ~5 GB file is independent
  - omni_edit_id column directly matches our `task_obj_*` filenames
  - Per-file failure isolation
  - No need to scan output/ — just read src_img column

Verified (paper §3.2 + Appendix A.2): GPT-Image-Edit-1.5M uses OmniEdit's
ORIGINAL src images. Only `instruction` and `output` are regenerated. So
OmniEdit parquet's `src_img` IS the same image as we want.

Workflow per parquet:
  1. wget -c train-XXXXX-of-00571.parquet to tmp_dir
  2. read columns ['omni_edit_id', 'src_img']
  3. for each row: if omni_edit_id in needed_ids → save src_img bytes
  4. delete the parquet file
  5. next file

Disk peak: ~5 GB per process (one parquet at a time).

Usage:
    python -m src.download_omniedit_parquet \\
        --tsv ../filter_user_text_experiments/data/output/04_need_ids/omniedit_complex.tsv \\
        --output_dir outputs/oi_nonpico/omniedit_complex \\
        --task_filter complex_edit
"""

import argparse
import io
import json
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

HF_BASE = "https://huggingface.co/datasets/TIGER-Lab/OmniEdit-Filtered-1.2M/resolve/main/data"
NUM_PARQUETS = 572  # train-00000 through train-00570 (plus dev)


def load_needed_ids(tsv_path):
    """{omni_edit_id: [uid, ...]} from a tsv with `uid<TAB>ref`.

    ref looks like: "omniedit/addition/input/task_obj_add_205558.png" or
                    "omniedit/complex-edit/input/task_obj_swap_*.png"
    omni_edit_id = filename without .png extension

    Note: one omni_edit_id can map to multiple uids (same image, different
    instructions). We keep all uids so each gets its own copy of the image.
    """
    id_to_uids = {}
    n_lines = 0
    with open(tsv_path) as f:
        for line in f:
            line = line.rstrip()
            if not line:
                continue
            n_lines += 1
            uid, ref = line.split("\t", 1)
            fname = ref.rsplit("/", 1)[-1]
            oid = fname.rsplit(".", 1)[0]
            id_to_uids.setdefault(oid, []).append(uid)
    total_uids = sum(len(v) for v in id_to_uids.values())
    log.info(f"loaded {total_uids} uids -> {len(id_to_uids)} unique omni_edit_ids "
             f"from {tsv_path} ({n_lines} lines)")
    return id_to_uids


def already_extracted(output_dir, uids):
    return sum(1 for u in uids if (output_dir / f"{u}.jpg").exists())


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def wget_part(url, dst_path, max_retries=10):
    """Download via wget -c with byte resume. Same as window mode."""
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


def process_parquet(parquet_path, id_to_uids, output_dir, manifest_path, errors_path,
                    progress_bar, counters):
    """Read one parquet, extract images for IDs in id_to_uids.

    id_to_uids: {oid: [uid, ...]}  one image may map to multiple uids
                (same image, different instructions).

    Returns number of newly-extracted images from this parquet.
    """
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(parquet_path)
    n_rows = pf.metadata.num_rows
    log.info(f"  reading {parquet_path.name} ({n_rows} rows)")

    # First pass: peek omni_edit_id column to see hits
    table_ids = pf.read(columns=['omni_edit_id'])
    ids_arr = table_ids.column('omni_edit_id').to_pylist()
    hits = [(i, oid) for i, oid in enumerate(ids_arr) if oid in id_to_uids]
    log.info(f"  hits in this file: {len(hits)} / {n_rows}")

    if not hits:
        return 0

    # Filter to NEW hits: drop oids whose ALL uids are already on disk.
    new_hits = []
    for i, oid in hits:
        missing = [u for u in id_to_uids[oid]
                   if not (output_dir / f"{u}.jpg").exists()]
        if missing:
            new_hits.append((i, oid, missing))
        else:
            counters['skipped'] += len(id_to_uids[oid])
    if not new_hits:
        log.info(f"  all {len(hits)} hits already extracted, skipping")
        return 0

    # Second pass: read full src_img column for the rows we need
    table = pf.read(columns=['omni_edit_id', 'src_img'])
    src_imgs = table.column('src_img')

    n_new = 0
    for row_i, oid, missing_uids in new_hits:
        # parquet image dict: {'bytes': b'...', 'path': None}
        img_struct = src_imgs[row_i].as_py()
        img_bytes = img_struct.get('bytes') if isinstance(img_struct, dict) else None
        if not img_bytes:
            for uid in missing_uids:
                counters['err'] += 1
                append_jsonl(errors_path, {
                    "uid": uid, "omni_edit_id": oid,
                    "parquet": parquet_path.name,
                    "status": "error", "error": "no image bytes",
                })
            continue

        # Write a copy for each uid that maps to this oid
        for uid in missing_uids:
            out_path = output_dir / f"{uid}.jpg"
            tmp = out_path.with_suffix(out_path.suffix + ".tmp")
            try:
                with open(tmp, "wb") as f:
                    f.write(img_bytes)
                os.replace(tmp, out_path)
                n_new += 1
                counters['ok'] += 1
                append_jsonl(manifest_path, {
                    "uid": uid, "omni_edit_id": oid,
                    "parquet": parquet_path.name,
                    "path": str(out_path), "bytes": len(img_bytes),
                    "status": "ok",
                })
                progress_bar.update(1)
                progress_bar.set_postfix(ok=counters['ok'], err=counters['err'],
                                         skipped=counters['skipped'])
            except OSError as e:
                counters['err'] += 1
                err_row = {
                    "uid": uid, "omni_edit_id": oid,
                    "parquet": parquet_path.name,
                    "path": str(out_path), "bytes": 0,
                    "status": "error", "error": f"{type(e).__name__}: {e}",
                }
                append_jsonl(manifest_path, err_row)
                append_jsonl(errors_path, err_row)
    return n_new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tsv", required=True,
                    help="TSV with uid<TAB>ref for omniedit subset")
    ap.add_argument("--output_dir", required=True,
                    help="where to save <uid>.jpg files")
    ap.add_argument("--tmp_dir", default="",
                    help="where to stage parquet downloads (default: <output_dir>/_parquet_tmp)")
    ap.add_argument("--start", type=int, default=0,
                    help="first parquet index (0..571)")
    ap.add_argument("--end", type=int, default=NUM_PARQUETS,
                    help="exclusive upper bound (default: 572)")
    args = ap.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if args.tmp_dir:
        tmp_dir = Path(args.tmp_dir)
    else:
        tmp_dir = output_dir.parent / f"_parquet_tmp_{output_dir.name}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    log.info("=" * 60)
    log.info(f"tsv:          {args.tsv}")
    log.info(f"output dir:   {output_dir}")
    log.info(f"tmp dir:      {tmp_dir}")
    log.info(f"parquet range: [{args.start}, {args.end})")
    log.info("=" * 60)

    id_to_uids = load_needed_ids(args.tsv)
    # n_target = total uids (one image may map to multiple uids).
    all_uids = [u for uids in id_to_uids.values() for u in uids]
    n_target = len(all_uids)
    n_already = already_extracted(output_dir, all_uids)
    log.info(f"target uids: {n_target:,}  already on disk: {n_already:,}  "
             f"to extract: {n_target - n_already:,}")

    if n_already >= n_target:
        log.info("already complete")
        return

    counters = {'ok': 0, 'err': 0, 'skipped': 0}
    bar = tqdm(total=n_target, initial=n_already,
               desc=output_dir.name, unit="img",
               dynamic_ncols=True, smoothing=0.05)

    try:
        for i in range(args.start, args.end):
            fname = f"train-{i:05d}-of-00571.parquet"
            url = f"{HF_BASE}/{fname}"
            local = tmp_dir / fname

            log.info(f"\n[{i+1}/{args.end - args.start}] downloading {fname}")
            try:
                wget_part(url, local)
            except Exception as e:
                log.error(f"  failed to download {fname}: {e}")
                counters['err'] += 1
                continue

            try:
                process_parquet(local, id_to_uids, output_dir, manifest_path,
                                errors_path, bar, counters)
            except Exception as e:
                log.error(f"  failed to process {fname}: {e}")
                counters['err'] += 1
            finally:
                # Always delete the parquet to free disk
                try:
                    local.unlink()
                except FileNotFoundError:
                    pass

            # Early exit if we got everything
            if counters['ok'] + n_already >= n_target:
                log.info("collected all target uids, exiting early")
                break
    finally:
        bar.close()

    log.info("=" * 60)
    log.info(f"DONE: {output_dir.name}")
    log.info(f"  newly extracted (ok): {counters['ok']:,}")
    log.info(f"  errors:                {counters['err']:,}")
    log.info(f"  pre-existing skipped:  {counters['skipped']:,}")
    log.info(f"  output dir:            {output_dir}")


if __name__ == "__main__":
    main()
