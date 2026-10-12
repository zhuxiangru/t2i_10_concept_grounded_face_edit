"""FastAPI wrapper for EditReward (TIGER-Lab, arXiv 2509.26346).

Loads EditRewardInferencer once and exposes a unified /score interface shared
with the EditScore wrapper, so the go/no-go script can hit both baselines the
same way.

EditReward outputs an UNCALIBRATED relative scalar (RankNet head), so the raw
value is returned as-is; thresholding / pairwise comparison is done downstream.

Launch (pin to one card, EditReward is ~8B and fits on a single A800):
    cd /data2/zxr/rubric_baselines/EditReward/EditReward   # repo root (config/ is here)
    CUDA_VISIBLE_DEVICES=0 \
    ER_CONFIG=/data2/zxr/rubric_baselines/EditReward/EditReward/config/EditReward-Qwen2.5-7B-VL.yaml \
    ER_CKPT=/data2/zxr/huggingface_models/TIGER-Lab_EditReward-Qwen2.5-VL-7B \
    ER_PORT=8101 \
    python /data2/zxr/rubric_baselines/serve_editreward.py

Score one triple:
    curl -s localhost:8101/score -H 'Content-Type: application/json' -d '{
      "instruction": "add a green bowl",
      "source_image": "/abs/path/src.jpg",
      "edited_image":  "/abs/path/edit.jpg"}'
"""
import base64
import os
import sys
import tempfile
from typing import List, Optional

# This script lives next to a sibling `EditReward/` repo folder (no __init__.py),
# which would shadow the pip-installed EditReward package because Python puts the
# script's own dir on sys.path[0]. Drop the script dir so the editable install wins.
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from EditReward import EditRewardInferencer

CONFIG_PATH = os.environ.get("ER_CONFIG", "config/EditReward-Qwen2.5-7B-VL.yaml")
CKPT_PATH = os.environ.get("ER_CKPT", "/data2/zxr/huggingface_models/TIGER-Lab_EditReward-Qwen2.5-VL-7B")
REWARD_DIM = os.environ.get("ER_REWARD_DIM", "overall_detail")
HEAD_TYPE = os.environ.get("ER_HEAD_TYPE", "ranknet_multi_head")
PORT = int(os.environ.get("ER_PORT", "8101"))

app = FastAPI(title="EditReward scorer")
_inf = None  # lazy-loaded singleton


def get_inferencer():
    global _inf
    if _inf is None:
        _inf = EditRewardInferencer(
            config_path=CONFIG_PATH,
            checkpoint_path=CKPT_PATH,
            device="cuda",
            reward_dim=REWARD_DIM,
            rm_head_type=HEAD_TYPE,
        )
    return _inf


def _resolve(img: str) -> str:
    """Return a local file path. Accepts an existing path, or base64/data-URI
    (decoded to a temp file the inferencer can read)."""
    if os.path.exists(img):
        return img
    data = img.split(",", 1)[1] if img.startswith("data:") else img
    try:
        raw = base64.b64decode(data, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail=f"image not a path and not valid base64: {img[:80]}...")
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
    return path


class ScoreReq(BaseModel):
    instruction: str
    source_image: str
    edited_image: str


class BatchItem(BaseModel):
    instruction: str
    source_image: str
    edited_image: str


class BatchReq(BaseModel):
    items: List[BatchItem]


def _score_lists(instructions: List[str], srcs: List[str], edits: List[str]) -> List[float]:
    inf = get_inferencer()
    src_paths = [_resolve(s) for s in srcs]
    edit_paths = [_resolve(e) for e in edits]
    tmp = set(p for p, o in zip(src_paths + edit_paths, srcs + edits) if p != o)
    try:
        with torch.no_grad():
            rewards = inf.reward(prompts=list(instructions), image_src=src_paths, image_paths=edit_paths)
        return [float(r[0].item()) for r in rewards]
    finally:
        for p in tmp:
            try:
                os.remove(p)
            except OSError:
                pass


@app.get("/health")
def health():
    return {"status": "ok", "model": "EditReward", "checkpoint": CKPT_PATH, "loaded": _inf is not None}


@app.post("/score")
def score(req: ScoreReq):
    s = _score_lists([req.instruction], [req.source_image], [req.edited_image])[0]
    return {"score": s, "model": "EditReward", "scale": "relative_uncalibrated"}


@app.post("/score_batch")
def score_batch(req: BatchReq):
    if not req.items:
        return {"scores": [], "model": "EditReward", "scale": "relative_uncalibrated"}
    scores = _score_lists(
        [i.instruction for i in req.items],
        [i.source_image for i in req.items],
        [i.edited_image for i in req.items],
    )
    return {"scores": scores, "model": "EditReward", "scale": "relative_uncalibrated"}


if __name__ == "__main__":
    get_inferencer()  # load before serving so /health reflects readiness
    print(f">>> EditReward ready on :{PORT}")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
