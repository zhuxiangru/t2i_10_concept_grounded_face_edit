"""Cosine farthest-point sampling rank for one or more operation_type pools.

Reads:
  outputs/<op>/embeddings.npy
  outputs/<op>/embeddings_uids.txt
  outputs/<op>/all.jsonl

Writes:
  outputs/<op>/fps_rank.txt           one uid per line in FPS pick order
  outputs/<op>/fps_<start>_<end>.jsonl   slice [start, end) for batch picking

FPS picks records to maximise minimum cosine distance to already-picked set.
First pick = record nearest to the centroid (most representative).
"""

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import torch
from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def stream_jsonl_index(path):
    """Return dict uid -> raw json line."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            uid = r.get("uid")
            if uid:
                out[uid] = line
    return out


def fps_rank_torch(embs_np, device="cuda"):
    """Return permutation of [0..n) in FPS pick order. embs_np already
    L2-normalised so cosine sim = dot product."""
    n = embs_np.shape[0]
    embs = torch.from_numpy(embs_np).to(device)
    centroid = embs.mean(dim=0)
    centroid = centroid / centroid.norm().clamp_min(1e-8)
    sims = embs @ centroid                          # cosine to centroid
    first = int(sims.argmax().item())

    order = [first]
    min_dist = 1.0 - (embs @ embs[first])           # cosine distance
    for _ in tqdm(range(n - 1), desc="fps", unit="pt", smoothing=0.05):
        nxt = int(min_dist.argmax().item())
        order.append(nxt)
        new_dist = 1.0 - (embs @ embs[nxt])
        min_dist = torch.minimum(min_dist, new_dist)
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs")
    ap.add_argument("--ops", default="",
                    help="comma-separated; default = all ops with embeddings.npy")
    ap.add_argument("--per_op_start", type=int, default=0)
    ap.add_argument("--per_op_end",   type=int, default=0,
                    help="exclusive; 0 = no slice (only write fps_rank.txt)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--force", action="store_true",
                    help="re-rank even if fps_rank.txt exists")
    ap.add_argument("--skip_under", type=int, default=0,
                    help="skip ops with fewer than this many records")
    args = ap.parse_args()

    root = Path(args.root)
    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])
    op_dirs = [d for d in op_dirs if (d / "embeddings.npy").exists()]
    if args.skip_under:
        kept = []
        for d in op_dirs:
            n = np.load(d / "embeddings.npy", mmap_mode="r").shape[0]
            if n < args.skip_under:
                log.info("[%s] skipped (n=%d < %d)", d.name, n, args.skip_under)
            else:
                kept.append(d)
        op_dirs = kept

    log.info("=" * 60)
    log.info("device:       %s", args.device)
    log.info("ops:          %d", len(op_dirs))
    log.info("per_op range: [%d, %d)", args.per_op_start, args.per_op_end)
    log.info("=" * 60)

    for d in op_dirs:
        op = d.name
        rank_path = d / "fps_rank.txt"

        if rank_path.exists() and not args.force:
            log.info("[%s] fps_rank.txt exists, skipping rank", op)
            with open(rank_path) as f:
                ranked_uids = [ln.strip() for ln in f if ln.strip()]
        else:
            embs = np.load(d / "embeddings.npy")
            with open(d / "embeddings_uids.txt") as f:
                uids = [ln.strip() for ln in f if ln.strip()]
            assert len(uids) == embs.shape[0], (len(uids), embs.shape)
            log.info("[%s] FPS over n=%d, dim=%d ...", op, *embs.shape)

            order = fps_rank_torch(embs, device=args.device)
            ranked_uids = [uids[i] for i in order]
            with open(rank_path, "w", encoding="utf-8") as f:
                for u in ranked_uids:
                    f.write(u + "\n")
            log.info("[%s] wrote %s", op, rank_path)

        if args.per_op_end > args.per_op_start:
            start = min(args.per_op_start, len(ranked_uids))
            end   = min(args.per_op_end,   len(ranked_uids))
            slice_uids = ranked_uids[start:end]
            uid2line = stream_jsonl_index(d / "all.jsonl")
            slice_path = d / f"fps_{args.per_op_start}_{args.per_op_end}.jsonl"
            n_written = 0
            with open(slice_path, "w", encoding="utf-8") as f:
                for u in slice_uids:
                    if u in uid2line:
                        f.write(uid2line[u] + "\n")
                        n_written += 1
            log.info("[%s] sliced [%d, %d) -> %s (n=%d)",
                     op, start, end, slice_path, n_written)

    log.info("DONE")


if __name__ == "__main__":
    main()
