"""Sliding-window download: pre-fetch HF tar.gz parts to disk, stream-decode
through a queue, delete each part as soon as gzip has consumed it.

Why
---
The pure-streaming approach (chained HTTP) hits HuggingFace's
ChunkedEncodingError every few hours and has to restart from part001 (gzip
state can't resume mid-stream). For omniedit's 175 parts, this can mean
re-streaming TBs of data many times.

This version downloads each part to disk independently with `wget -c`
(byte-level resume), then feeds them sequentially to a single `tarfile`
session via a Queue. Disk peak = window_size * 20 GB ≈ 60 GB.

Key advantages over pure streaming:
  - Per-part download is an independent transaction; one failure doesn't
    poison the others.
  - wget -c resumes from the byte where the previous attempt died. No
    bandwidth wasted re-downloading already-stable bytes.
  - tarfile only sees a single concatenated file-like object, so it never
    knows the parts are coming from disk in chunks.

Workflow:
  Background thread:  for each part i in 1..N:
                          wget -c part{i:03d} to tmp_dir/
                          enqueue(part_path)
                      enqueue(None)  // sentinel

  Main thread:        QueuedFileReader.read() pulls bytes from the head
                      part. When EOF on a part, deletes it and pulls the
                      next from the queue.

  tarfile.open(fileobj=QueuedFileReader, mode='r|gz')
  for member in tar:  # filter by ID list, write hits
"""

import argparse
import json
import io
import logging
import os
import shutil
import subprocess
import tarfile
import threading
import time
from pathlib import Path
from queue import Queue

from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

HF_BASE = "https://huggingface.co/datasets/UCSC-VLAA/GPT-Image-Edit-1.5M/resolve/main/gpt-edit"

SUBSET_PARTS = {
    "ultraedit": 4,
    "hqedit":    33,
    "omniedit":  175,
}

# Sentinel object placed on the queue when the downloader is done
_END = object()


class QueuedFileReader(io.RawIOBase):
    """File-like that reads sequentially from a Queue of part-paths.

    For each part:
      1. Open the file
      2. Read in 8 MB chunks
      3. On EOF, close + delete the file, pull next from queue
      4. When sentinel _END is dequeued, return b"" forever (EOF)
    """

    def __init__(self, queue, chunk_size=8 * 1024 * 1024):
        super().__init__()
        self.queue = queue
        self.chunk_size = chunk_size
        self._current_path = None
        self._current_fh = None
        self._buf = b""
        self._eof = False
        self._delete_after = True   # delete each part after consuming

    def readable(self):
        return True

    def _next_part(self):
        """Close+delete current part, pull next from queue."""
        if self._current_fh is not None:
            try:
                self._current_fh.close()
            except Exception:
                pass
            self._current_fh = None
        if self._delete_after and self._current_path is not None:
            try:
                self._current_path.unlink()
                log.info(f"  consumed and deleted {self._current_path.name}")
            except Exception as e:
                log.warning(f"  failed to delete {self._current_path}: {e}")
            self._current_path = None

        item = self.queue.get()
        if item is _END:
            self._eof = True
            return False
        self._current_path = Path(item)
        self._current_fh = open(self._current_path, "rb")
        log.info(f"  consuming {self._current_path.name} "
                 f"({self._current_path.stat().st_size / 1e9:.1f} GB)")
        return True

    def read(self, size=-1):
        if self._eof:
            return b""
        if size == -1:
            chunks = []
            while True:
                c = self.read(self.chunk_size)
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks)

        while len(self._buf) < size:
            if self._current_fh is None:
                if not self._next_part():
                    break
            chunk = self._current_fh.read(self.chunk_size)
            if not chunk:
                # EOF on this part → advance
                if not self._next_part():
                    break
            else:
                self._buf += chunk

        out = self._buf[:size]
        self._buf = self._buf[size:]
        return out

    def close(self):
        self._eof = True
        if self._current_fh is not None:
            try:
                self._current_fh.close()
            except Exception:
                pass
        super().close()


def wget_part(url, dst_path, max_retries=10):
    """Download one URL to dst_path with `wget -c` (byte-level resume).

    Re-runs wget on transient failures (network blip, HF hiccup) until
    the file is the right size.
    """
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, max_retries + 1):
        cmd = ["wget", "-c", "--quiet", "--tries=3",
               "--read-timeout=120", "--connect-timeout=60",
               url, "-O", str(dst_path)]
        rc = subprocess.call(cmd)
        if rc == 0 and dst_path.exists() and dst_path.stat().st_size > 0:
            return dst_path
        log.warning(f"  wget attempt {attempt}/{max_retries} failed (rc={rc}) "
                    f"for {dst_path.name}; retrying ...")
        time.sleep(min(2 ** attempt, 60))
    raise RuntimeError(f"wget gave up after {max_retries} retries: {url}")


def downloader_thread(subset, num_parts, tmp_dir, queue, window_size):
    """Background thread: download parts sequentially, push to queue.

    Backpressure: queue.put() blocks when full, so downloader sleeps until
    main thread consumes a part. window_size = max parts on disk at once.
    """
    try:
        for i in range(1, num_parts + 1):
            part_name = f"{subset}.tar.gz.part{i:03d}"
            url = f"{HF_BASE}/{part_name}"
            dst = tmp_dir / part_name
            log.info(f"[downloader] start  [{i}/{num_parts}] {part_name}")
            wget_part(url, dst)
            log.info(f"[downloader] queued [{i}/{num_parts}] {part_name} "
                     f"({dst.stat().st_size / 1e9:.1f} GB)")
            queue.put(dst)  # blocks if queue full
        queue.put(_END)
        log.info("[downloader] all parts queued")
    except Exception as e:
        log.error(f"[downloader] fatal: {type(e).__name__}: {e}")
        queue.put(_END)


def load_needed_refs(tsv_path):
    ref_to_uids = {}
    with open(tsv_path) as f:
        for line in f:
            line = line.rstrip()
            if not line:
                continue
            uid, ref = line.split("\t", 1)
            ref_to_uids.setdefault(ref, []).append(uid)
    log.info(f"loaded {sum(len(v) for v in ref_to_uids.values())} uids -> "
             f"{len(ref_to_uids)} unique refs")
    return ref_to_uids


def already_extracted(output_dir, uids):
    return sum(1 for u in uids if (output_dir / f"{u}.jpg").exists())


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def stream_extract(subset, num_parts, ref_to_uids, output_dir, tmp_dir,
                   window_size=3):
    """Sliding-window extract: parts pre-fetched to disk, consumed by tarfile.

    Disk peak: window_size * 20 GB ≈ 60 GB at window_size=3.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    n_target = sum(len(uids) for uids in ref_to_uids.values())
    n_already = sum(already_extracted(output_dir, uids)
                    for uids in ref_to_uids.values())
    log.info(f"target uids: {n_target:,}  already on disk: {n_already:,}  "
             f"to extract: {n_target - n_already:,}")

    if n_already >= n_target:
        log.info("nothing to extract")
        return

    # Counters
    n_ok = 0
    n_existing = 0
    n_err = 0
    n_members = 0
    n_hits = 0

    bar = tqdm(total=n_target, initial=n_already,
               desc=f"{subset}", unit="img",
               dynamic_ncols=True, smoothing=0.05)

    # Spin up downloader thread; window_size = max parts on disk at once.
    # queue.maxsize = window_size - 1 because the consumer always holds one
    # extra part open. So with window_size=3, peak is 1 (consuming) + 2 (queued).
    queue = Queue(maxsize=max(1, window_size - 1))
    dl_thread = threading.Thread(
        target=downloader_thread,
        args=(subset, num_parts, tmp_dir, queue, window_size),
        daemon=True,
    )
    dl_thread.start()

    reader = QueuedFileReader(queue)

    try:
        with tarfile.open(fileobj=reader, mode="r|gz") as tar:
            for member in tar:
                n_members += 1
                if not member.isfile():
                    continue
                ref = member.name
                uids = ref_to_uids.get(ref)
                if not uids:
                    continue

                n_hits += 1
                missing = [u for u in uids
                           if not (output_dir / f"{u}.jpg").exists()]

                # Always drain to keep stream in sync
                f = tar.extractfile(member)
                if f is None:
                    continue
                data = f.read()

                if not missing:
                    n_existing += len(uids)
                    continue

                for uid in missing:
                    out_path = output_dir / f"{uid}.jpg"
                    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
                    try:
                        with open(tmp, "wb") as out:
                            out.write(data)
                        os.replace(tmp, out_path)
                        n_ok += 1
                        append_jsonl(manifest_path, {
                            "uid": uid, "ref": ref,
                            "path": str(out_path), "bytes": len(data),
                            "status": "ok",
                        })
                        bar.update(1)
                        bar.set_postfix(ok=n_ok, exist=n_existing, err=n_err)
                    except OSError as e:
                        n_err += 1
                        err_row = {
                            "uid": uid, "ref": ref,
                            "path": str(out_path), "bytes": 0,
                            "status": "error",
                            "error": f"{type(e).__name__}: {e}",
                        }
                        append_jsonl(manifest_path, err_row)
                        append_jsonl(errors_path, err_row)
                        try:
                            tmp.unlink(missing_ok=True)
                        except Exception:
                            pass
    finally:
        bar.close()
        reader.close()
        # Wait briefly for downloader to wind down
        dl_thread.join(timeout=5)

    log.info("=" * 60)
    log.info(f"DONE: subset={subset}")
    log.info(f"  members scanned:      {n_members:,}")
    log.info(f"  refs hit:             {n_hits:,}")
    log.info(f"  newly extracted (ok): {n_ok:,}")
    log.info(f"  skipped (existing):   {n_existing:,}")
    log.info(f"  write errors:         {n_err:,}")
    log.info(f"  output dir:           {output_dir}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", required=True, choices=list(SUBSET_PARTS.keys()))
    ap.add_argument("--tsv", required=True)
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--num_parts", type=int, default=0,
                    help="0 = use the default for this subset")
    ap.add_argument("--tmp_dir", default="",
                    help="where to stage downloaded parts (default: <output_dir>/_tmp_parts)")
    ap.add_argument("--window_size", type=int, default=3,
                    help="max parts on disk at once (peak ~ window*20GB)")
    args = ap.parse_args()

    num_parts = args.num_parts or SUBSET_PARTS[args.subset]
    output_dir = Path(args.output_dir)
    # tmp_dir must be per output (not per subset), because multiple processes
    # may share the same subset (e.g., hqedit_edit + hqedit_generate both use
    # subset=hqedit). Sharing a tmp_dir caused two wgets to overwrite the same
    # part file, producing "invalid compressed data" zlib errors.
    tmp_dir = Path(args.tmp_dir) if args.tmp_dir else (output_dir.parent / f"_tmp_{output_dir.name}")

    log.info("=" * 60)
    log.info(f"subset:       {args.subset}")
    log.info(f"num parts:    {num_parts}")
    log.info(f"tsv:          {args.tsv}")
    log.info(f"output dir:   {output_dir}")
    log.info(f"tmp dir:      {tmp_dir}")
    log.info(f"window size:  {args.window_size} parts (~{args.window_size*20} GB peak)")
    log.info("=" * 60)

    ref_to_uids = load_needed_refs(args.tsv)
    stream_extract(args.subset, num_parts, ref_to_uids,
                   output_dir, tmp_dir,
                   window_size=args.window_size)


if __name__ == "__main__":
    main()
