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
        # bytearray + 读游标：tarfile 每次只取 512B~16KB，而我们一次从盘上读 8MB。
        # 原来用 bytes 做 `self._buf = self._buf[size:]`，每次都要完整复制剩余
        # 的 8MB —— 读一个 512B 的 tar 头就触发一次 8MB memcpy，退化成 O(n²)。
        # 实测 21.5GB/卷 要 11.5 分钟（36 MB/s），而 zlib 本身能跑几百 MB/s。
        self._buf = bytearray()
        self._pos = 0          # _buf 中已消费到的偏移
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
        if self._eof and self._pos >= len(self._buf):
            return b""
        if size == -1:
            chunks = []
            while True:
                c = self.read(self.chunk_size)
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks)

        # 攒够 size 字节。只在缓冲快耗尽时才压实，避免每次读都 memcpy。
        while len(self._buf) - self._pos < size:
            if self._current_fh is None:
                if not self._next_part():
                    break
            chunk = self._current_fh.read(self.chunk_size)
            if not chunk:
                # EOF on this part → advance
                if not self._next_part():
                    break
            else:
                # 先丢掉已消费部分，再追加，保证 _buf 不会无界增长
                if self._pos:
                    del self._buf[:self._pos]
                    self._pos = 0
                self._buf += chunk

        out = bytes(self._buf[self._pos:self._pos + size])
        self._pos += len(out)
        # 缓冲已全部消费完，直接清空（O(1)），不做切片拷贝
        if self._pos >= len(self._buf):
            self._buf.clear()
            self._pos = 0
        return out

    def close(self):
        self._eof = True
        if self._current_fh is not None:
            try:
                self._current_fh.close()
            except Exception:
                pass
        super().close()


HF_REPO = "UCSC-VLAA/GPT-Image-Edit-1.5M"
HF_SUBDIR = "gpt-edit"


def fetch_part(part_name, dst_path, max_retries=10):
    """把一个分卷下到 dst_path。优先用 `hf download`，回退到 `wget -c`。

    实测（走代理 172.16.0.13:5848）：
        wget -c        单连接   ~9 MB/s
        hf download    分块并行 ~24 MB/s        <- 快 2.7 倍
    HF 现在是 Xet 存储后端，hf CLI 走分块并行传输，wget 只有一条 HTTP 连接。
    对 omniedit 的 3.76 TB 来说是 4.8 天 vs 1.8 天的差别。

    hf download 用 --local-dir 时，.incomplete 落在 <local-dir>/.cache/ 下，
    完成后同盘 rename，不会在全局 HF 缓存里留第二份（实测全局缓存仅 28K）。
    中断重跑靠 .incomplete 续传。
    """
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    rel = f"{HF_SUBDIR}/{part_name}"
    # hf download 会落到 <local-dir>/<rel>，即 tmp_dir/gpt-edit/<part_name>
    staged = dst_path.parent / HF_SUBDIR / part_name

    for attempt in range(1, max_retries + 1):
        if shutil.which("hf"):
            cmd = ["hf", "download", HF_REPO, rel,
                   "--repo-type", "dataset",
                   "--local-dir", str(dst_path.parent)]
            rc = subprocess.call(cmd, stdout=subprocess.DEVNULL)
            if rc == 0 and staged.exists() and staged.stat().st_size > 0:
                if staged != dst_path:
                    os.replace(staged, dst_path)   # 同盘，改元数据
                return dst_path
            log.warning(f"  hf download attempt {attempt}/{max_retries} "
                        f"failed (rc={rc}) for {part_name}; retrying ...")
        else:
            url = f"{HF_BASE}/{part_name}"
            cmd = ["wget", "-c", "--quiet", "--tries=3",
                   "--read-timeout=120", "--connect-timeout=60",
                   url, "-O", str(dst_path)]
            rc = subprocess.call(cmd)
            if rc == 0 and dst_path.exists() and dst_path.stat().st_size > 0:
                return dst_path
            log.warning(f"  wget attempt {attempt}/{max_retries} failed "
                        f"(rc={rc}) for {part_name}; retrying ...")
        time.sleep(min(2 ** attempt, 60))
    raise RuntimeError(f"gave up after {max_retries} retries: {part_name}")


def downloader_thread(subset, num_parts, tmp_dir, queue, window_size):
    """Background thread: download parts sequentially, push to queue.

    Backpressure: queue.put() blocks when full, so downloader sleeps until
    main thread consumes a part. window_size = max parts on disk at once.
    """
    try:
        for i in range(1, num_parts + 1):
            part_name = f"{subset}.tar.gz.part{i:03d}"
            dst = tmp_dir / part_name
            log.info(f"[downloader] start  [{i}/{num_parts}] {part_name}")
            t0 = time.time()
            fetch_part(part_name, dst)
            dt = max(time.time() - t0, 1e-6)
            sz = dst.stat().st_size
            log.info(f"[downloader] queued [{i}/{num_parts}] {part_name} "
                     f"({sz / 1e9:.1f} GB, {sz / dt / 1e6:.1f} MB/s)")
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


def already_extracted(output_dir, refs):
    """已在磁盘上的唯一图数。文件名是原始 id（ref 的 basename），不是 uid。"""
    return sum(1 for r in refs if (output_dir / f"{Path(r).stem}.jpg").exists())


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def route_dir(ref, output_dir, target_dir):
    """按 ref 决定落哪个目录。

    tar 里 input/ 是自然原图，output/ 是 GPT-Image-1 重渲的编辑图。
    两者 basename 相同（实测 61,360 条零例外），所以能一一对应：
        source_images/<数据集>/<id>.jpg
        target_images/<数据集>/<id>.jpg
    """
    if target_dir is not None and "/output/" in ref:
        return target_dir
    return output_dir


def stream_extract(subset, num_parts, ref_to_uids, output_dir, tmp_dir,
                   target_dir=None, window_size=3):
    """Sliding-window extract: parts pre-fetched to disk, consumed by tarfile.

    Disk peak: window_size * 20 GB ≈ 60 GB at window_size=3.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    if target_dir is not None:
        target_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    # 统计口径是「唯一图」：一个 ref 一张图，多个 uid 共用同一张。
    # 而且不同 ref 可能同名（同一 id 落在不同类目路径下），落盘后合并成一份。
    uniq_ids = {(route_dir(r, output_dir, target_dir), Path(r).stem)
                for r in ref_to_uids}
    n_target = len(uniq_ids)
    n_already = sum(1 for d, i in uniq_ids if (d / f"{i}.jpg").exists())
    log.info(f"unique refs: {len(ref_to_uids):,}  unique images: {n_target:,}  "
             f"already on disk: {n_already:,}  to extract: {n_target - n_already:,}")

    if n_already >= n_target:
        log.info("nothing to extract")
        return

    # Counters
    n_ok = 0
    n_existing = 0
    n_err = 0
    n_members = 0
    n_hits = 0

    # 不用 tqdm：进度条用 \r 原地刷新，和 logging 抢同一个 stderr，
    # 会把 INFO 行覆盖掉，nohup 的日志里就看不到任何进度记录。
    # 改成每 PROGRESS_EVERY 张图打一行普通日志，可 grep、可回溯。
    PROGRESS_EVERY = 2000
    PROGRESS_SECS = 120          # 整卷图都已存在时 n_ok 不涨，靠时间兜底
    t_start = time.time()
    _last_log = [t_start]

    def log_progress(force=False):
        done = n_already + n_ok
        now = time.time()
        if not force:
            hit_count = n_ok > 0 and n_ok % PROGRESS_EVERY == 0
            hit_time = (now - _last_log[0]) >= PROGRESS_SECS
            if not (hit_count or hit_time):
                return
        _last_log[0] = now
        el = max(time.time() - t_start, 1e-6)
        rate = n_ok / el
        left = max(n_target - done, 0)
        eta_h = (left / rate / 3600) if rate > 0 else float("inf")
        log.info(
            f"[progress] {done:,}/{n_target:,} ({100*done/n_target:.1f}%)  "
            f"new={n_ok:,} exist={n_existing:,} err={n_err:,}  "
            f"{rate:.1f} img/s  ETA {eta_h:.1f}h"
        )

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
                if n_members % 20000 == 0:
                    log_progress()
                if not member.isfile():
                    continue
                ref = member.name
                uids = ref_to_uids.get(ref)
                if not uids:
                    continue

                n_hits += 1
                # 文件名用原始 id（ref 的 basename），不用 uid —— 一个 ref 常被
                # 多个 uid 引用，按 uid 命名会存成多份。uid 全部记进 manifest。
                out_path = route_dir(ref, output_dir, target_dir) / f"{Path(ref).stem}.jpg"
                already = out_path.exists()

                # Always drain to keep stream in sync
                f = tar.extractfile(member)
                if f is None:
                    continue
                data = f.read()

                if already:
                    n_existing += 1
                    continue

                tmp = out_path.with_suffix(out_path.suffix + ".tmp")
                try:
                    with open(tmp, "wb") as out:
                        out.write(data)
                    os.replace(tmp, out_path)
                    n_ok += 1
                    append_jsonl(manifest_path, {
                        "id": Path(ref).stem, "uids": list(uids), "ref": ref,
                        "path": str(out_path), "bytes": len(data),
                        "status": "ok",
                    })
                    log_progress()
                except OSError as e:
                    n_err += 1
                    err_row = {
                        "id": Path(ref).stem, "uids": list(uids), "ref": ref,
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
        log_progress(force=True)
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
    ap.add_argument("--output_dir", required=True,
                    help="input 侧落盘目录（自然原图）")
    ap.add_argument("--target_dir", default="",
                    help="output 侧落盘目录（GPT-Image-1 编辑图）。"
                         "不给则 output 侧的 ref 也落进 --output_dir")
    ap.add_argument("--num_parts", type=int, default=0,
                    help="0 = use the default for this subset")
    ap.add_argument("--tmp_dir", default="",
                    help="where to stage downloaded parts (default: <output_dir>/_tmp_parts)")
    ap.add_argument("--window_size", type=int, default=3,
                    help="max parts on disk at once (peak ~ window*20GB)")
    args = ap.parse_args()

    num_parts = args.num_parts or SUBSET_PARTS[args.subset]
    output_dir = Path(args.output_dir)
    target_dir = Path(args.target_dir) if args.target_dir else None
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
                   output_dir, tmp_dir, target_dir,
                   window_size=args.window_size)


if __name__ == "__main__":
    main()
