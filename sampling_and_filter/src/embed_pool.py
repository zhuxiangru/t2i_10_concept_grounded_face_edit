"""Embed instructions per operation_type using gte-Qwen2-7B-instruct.

Reads outputs/<op>/all.jsonl, embeds each record's `instruction`, writes
outputs/<op>/embeddings.npy + outputs/<op>/embeddings_uids.txt.

Per-op separation lets us:
  - run only the >10k ops (face_edit/body_edit/age_gender already small)
  - resume by op
  - feed FPS one op at a time

Usage:
  python -m src.embed_pool                              # all ops
  python -m src.embed_pool --ops multi_person_edit
  python -m src.embed_pool --skip_under 10000           # only ops >= 10k
"""

import argparse
import json
import logging
import os
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from tqdm import tqdm


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def load_op(op_dir):
    uids, texts = [], []
    with open(op_dir / "all.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            uids.append(r["uid"])
            texts.append(r["instruction"] or "")
    return uids, texts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="outputs")
    ap.add_argument("--model", default="Alibaba-NLP/gte-Qwen2-7B-instruct")
    ap.add_argument("--ops", default="",
                    help="optional comma-separated subset; default = all ops "
                         "with all.jsonl")
    ap.add_argument("--skip_under", type=int, default=0,
                    help="skip ops with fewer than this many records")
    ap.add_argument("--batch_size", type=int, default=8)
    ap.add_argument("--max_len", type=int, default=512)
    ap.add_argument("--dtype", default="float16",
                    choices=["float16", "bfloat16", "float32"])
    ap.add_argument("--prompt", default=None,
                    help="optional task prompt prepended to each text "
                         "(e.g. 'Represent the image-edit instruction:')")
    ap.add_argument("--force", action="store_true",
                    help="re-embed even if embeddings.npy already exists")
    args = ap.parse_args()

    root = Path(args.root)
    if args.ops:
        op_dirs = [root / op for op in args.ops.split(",") if op]
    else:
        op_dirs = sorted([d for d in root.iterdir() if d.is_dir()])
    op_dirs = [d for d in op_dirs if (d / "all.jsonl").exists()]

    log.info("=" * 60)
    log.info("model:      %s", args.model)
    log.info("dtype:      %s", args.dtype)
    log.info("batch_size: %d", args.batch_size)
    log.info("max_len:    %d", args.max_len)
    log.info("ops:        %d", len(op_dirs))
    log.info("=" * 60)

    dtype_map = {
        "float16": torch.float16,
        "bfloat16": torch.bfloat16,
        "float32": torch.float32,
    }
    log.info("loading model %s ...", args.model)
    model = SentenceTransformer(
        args.model,
        device="cuda" if torch.cuda.is_available() else "cpu",
        model_kwargs={"torch_dtype": dtype_map[args.dtype]},
        trust_remote_code=True,
    )
    if args.max_len:
        model.max_seq_length = args.max_len

    for d in op_dirs:
        op = d.name
        out_emb = d / "embeddings.npy"
        out_uid = d / "embeddings_uids.txt"
        uids, texts = load_op(d)
        n = len(uids)
        if args.skip_under and n < args.skip_under:
            log.info("[%s] skipped (n=%d < %d)", op, n, args.skip_under)
            continue
        if out_emb.exists() and not args.force:
            log.info("[%s] embeddings.npy already exists, skipping", op)
            continue

        log.info("[%s] n=%d ...", op, n)
        if args.prompt:
            texts_in = [args.prompt + " " + t for t in texts]
        else:
            texts_in = texts

        embs = model.encode(
            texts_in,
            batch_size=args.batch_size,
            show_progress_bar=True,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

        np.save(out_emb, embs)
        with open(out_uid, "w", encoding="utf-8") as f:
            for u in uids:
                f.write(u + "\n")
        log.info("[%s] saved %s shape=%s", op, out_emb, embs.shape)

    log.info("DONE")


if __name__ == "__main__":
    main()
