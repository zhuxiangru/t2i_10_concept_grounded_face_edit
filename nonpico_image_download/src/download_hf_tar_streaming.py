"""Stream-download HuggingFace tar.gz parts, decompress + filter on the fly.

Why streaming
-------------
The dataset has 175 omniedit parts × 20GB = 3.5 TB; cat'ing them into a single
tar.gz would require ~7 TB peak disk. Featurize's free tier caps at 350 GB.
So we never write the tar to disk — we stream it through Python and only keep
files whose name matches our ID list.

Workflow per subset:
  1. Build a single byte stream by chaining all part URLs end-to-end via HTTP.
  2. Wrap that stream in tarfile (mode='r|gz' = stream mode).
  3. Iterate members: if name is in needed_refs → extract bytes → write to
     outputs/<uid>.jpg. Otherwise skip and move on.
  4. Done — peak disk is just the output directory + a few MB of buffers.

Resume model
------------
Streaming = no per-part resume on the network side. But on the filesystem
side, we skip uids whose output file already exists; if the script is killed
mid-stream, re-running it re-streams from part001, but only re-extracts the
missing ones.

Usage:
    python -m src.download_hf_tar_streaming \\
        --subset ultraedit \\
        --tsv data/output/04_need_ids/ultraedit.tsv \\
        --output_dir outputs/oi_nonpico/ultraedit
"""

import argparse
import io
import logging
import os
import json
import tarfile
import time
from pathlib import Path

import requests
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


class ChainedHTTPReader(io.RawIOBase):
    """Read sequentially from a list of HTTP URLs as if they were one file.

    Bytes flow: url1 contents | url2 contents | ... no in-memory buffering of
    the full stream. Each url is opened with stream=True; chunks are pulled
    on demand via read(n).
    """

    def __init__(self, urls, chunk_size=8 * 1024 * 1024, headers=None,
                 progress_bar=None):
        super().__init__()
        self.urls = list(urls)
        self.chunk_size = chunk_size
        self.headers = headers or {"User-Agent": "ogef-data-collector/0.1 (research)"}
        self._idx = 0
        self._iter = None
        self._buf = b""
        self._closed = False
        self._bytes_read = 0
        self._progress_bar = progress_bar

    def readable(self):
        return True

    def _open_next(self):
        """Move to the next URL. Returns True if successful, False if exhausted."""
        if self._idx >= len(self.urls):
            return False
        url = self.urls[self._idx]
        self._idx += 1
        log.info(f"  [{self._idx}/{len(self.urls)}] streaming {url.split('/')[-1]}")
        # Be lenient with retries — HF can hiccup
        for attempt in range(5):
            try:
                self._resp = requests.get(url, stream=True, timeout=120,
                                          headers=self.headers)
                self._resp.raise_for_status()
                self._iter = self._resp.iter_content(chunk_size=self.chunk_size)
                return True
            except (requests.RequestException, requests.Timeout) as e:
                wait = 2 ** attempt
                log.warning(f"    attempt {attempt+1} failed: {e}; retry in {wait}s")
                time.sleep(wait)
        raise RuntimeError(f"failed to open {url} after 5 retries")

    def read(self, size=-1):
        if self._closed:
            return b""
        if size == -1:
            # Read until exhausted (rare in tar streaming)
            chunks = []
            while True:
                c = self.read(self.chunk_size)
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks)

        # Pull from current iterator until we have `size` bytes (or stream ends)
        while len(self._buf) < size:
            if self._iter is None:
                if not self._open_next():
                    break  # all URLs exhausted
            try:
                chunk = next(self._iter)
            except StopIteration:
                self._iter = None
                continue
            if not chunk:
                self._iter = None
                continue
            self._buf += chunk

        out = self._buf[:size]
        self._buf = self._buf[size:]
        self._bytes_read += len(out)
        if self._progress_bar is not None:
            self._progress_bar.update(len(out))
        return out

    def close(self):
        self._closed = True
        try:
            if hasattr(self, "_resp"):
                self._resp.close()
        except Exception:
            pass
        super().close()


def load_needed_refs(tsv_path):
    """{ref -> [uid, ...]}"""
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
    """For a list of uids, return how many already have <uid>.jpg on disk."""
    return sum(1 for u in uids if (output_dir / f"{u}.jpg").exists())


def append_jsonl(path, obj):
    """Append a single JSON record to path (one line per call)."""
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def stream_extract(subset, num_parts, ref_to_uids, output_dir):
    """Stream HF tar parts and extract files whose name is in `ref_to_uids`.

    Auto-reconnect: HuggingFace's HTTP streaming connection drops every few
    hours mid-tar (ChunkedEncodingError / ProtocolError). When that happens
    we close the chained reader, reopen from part001, skip already-extracted
    uids, and continue. tar / gzip state can't resume mid-stream so this
    means re-streaming the bytes leading up to where we crashed -- but we
    only re-write missing files, so disk and CPU are wasted, not bandwidth-
    quality.

    Side outputs:
      <output_dir>/manifest.jsonl  one row per extracted/skipped/failed uid
      <output_dir>/errors.jsonl    only the failed rows (subset of manifest)
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"
    errors_path = output_dir / "errors.jsonl"

    urls = [f"{HF_BASE}/{subset}.tar.gz.part{i:03d}"
            for i in range(1, num_parts + 1)]

    # Pre-compute target counts (constant across reconnects)
    n_target = sum(len(uids) for uids in ref_to_uids.values())
    n_already = sum(already_extracted(output_dir, uids)
                    for uids in ref_to_uids.values())
    log.info(f"target uids: {n_target:,}  already on disk: {n_already:,}  "
             f"to extract: {n_target - n_already:,}")

    # Cumulative counters across all attempts
    n_ok_total = 0
    n_existing_total = 0
    n_err_total = 0
    attempt = 0

    # Single img-progress bar (matches pico_image_download style)
    bar = tqdm(total=n_target, initial=n_already,
               desc=f"{subset}", unit="img",
               dynamic_ncols=True, smoothing=0.05)

    try:
        # Outer reconnect loop. Continues as long as new files were extracted
        # in the previous attempt (= we're making progress).
        while True:
            attempt += 1

            # Re-check disk state (may have changed since previous attempt)
            n_already_now = sum(already_extracted(output_dir, uids)
                                for uids in ref_to_uids.values())
            if n_already_now >= n_target:
                log.info(f"all {n_target:,} files already extracted, done")
                break

            log.info(f"=== attempt {attempt}: streaming from part001 "
                     f"({n_already_now:,}/{n_target:,} already on disk) ===")
            n_ok = 0
            n_existing = 0
            n_err = 0
            n_members = 0
            n_hits = 0
            chained = ChainedHTTPReader(urls, progress_bar=None)
            stream_died = False

            try:
                with tarfile.open(fileobj=chained, mode="r|gz") as tar:
                    while True:
                        try:
                            member = tar.next()
                        except (requests.exceptions.ChunkedEncodingError,
                                requests.exceptions.ConnectionError,
                                requests.exceptions.ReadTimeout,
                                requests.exceptions.RequestException,
                                tarfile.ReadError,
                                EOFError) as e:
                            log.warning(f"stream broke at member #{n_members:,}: "
                                        f"{type(e).__name__}: {e}")
                            stream_died = True
                            break
                        if member is None:
                            log.info(f"reached end of tar (clean EOF)")
                            break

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
                        try:
                            f = tar.extractfile(member)
                            if f is None:
                                continue
                            data = f.read()
                        except (requests.exceptions.ChunkedEncodingError,
                                requests.exceptions.ConnectionError,
                                requests.exceptions.ReadTimeout,
                                requests.exceptions.RequestException,
                                tarfile.ReadError,
                                EOFError) as e:
                            log.warning(f"stream broke reading {ref}: "
                                        f"{type(e).__name__}: {e}")
                            stream_died = True
                            break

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
                                bar.set_postfix(
                                    ok=n_ok_total + n_ok,
                                    exist=n_existing_total + n_existing,
                                    err=n_err_total + n_err,
                                    attempt=attempt,
                                )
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
                chained.close()

            n_ok_total += n_ok
            n_existing_total += n_existing
            n_err_total += n_err
            log.info(f"--- attempt {attempt} done: "
                     f"members={n_members:,} hits={n_hits:,} "
                     f"new_ok={n_ok:,} existing={n_existing:,} "
                     f"err={n_err:,} stream_died={stream_died} ---")

            if not stream_died:
                # Clean EOF — finished
                break
            if n_ok == 0:
                # No progress in this attempt → stuck. Don't loop forever.
                log.error(f"attempt {attempt} made no progress, aborting "
                          f"(rerun the command to retry)")
                break
            # Else: stream broke but we did extract files this attempt → reconnect.
            log.info(f"reconnecting in 10s ...")
            time.sleep(10)
    finally:
        bar.close()

    log.info("=" * 60)
    log.info(f"DONE: subset={subset}")
    log.info(f"  attempts:               {attempt}")
    log.info(f"  newly extracted (ok):   {n_ok_total:,}")
    log.info(f"  skipped (existing):     {n_existing_total:,}")
    log.info(f"  write errors:           {n_err_total:,}")
    log.info(f"  output dir:             {output_dir}")
    log.info(f"  manifest:               {manifest_path}")
    if n_err_total > 0:
        log.info(f"  errors:                {errors_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", required=True, choices=list(SUBSET_PARTS.keys()))
    ap.add_argument("--tsv", required=True)
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--num_parts", type=int, default=0,
                    help="0 = use the default for this subset")
    args = ap.parse_args()

    num_parts = args.num_parts or SUBSET_PARTS[args.subset]
    log.info("=" * 60)
    log.info(f"subset:     {args.subset}")
    log.info(f"num parts:  {num_parts}")
    log.info(f"tsv:        {args.tsv}")
    log.info(f"output dir: {args.output_dir}")
    log.info("=" * 60)

    ref_to_uids = load_needed_refs(args.tsv)
    stream_extract(args.subset, num_parts, ref_to_uids, Path(args.output_dir))


if __name__ == "__main__":
    main()
