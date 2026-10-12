"""FastAPI wrapper for EditScore (VectorSpaceLab, arXiv 2509.23909).

Runs the vLLM backbone (Qwen2.5-VL-7B or Qwen3-VL-8B + LoRA) and exposes the same
/score interface as the EditReward wrapper so the go/no-go script hits both the
same way. EditScore returns a calibrated 0-`score_range` overall score.

Two dell-box-specific safeguards baked in:
  1. vllm.LLM defaults to gpu_memory_utilization=0.9 -> OOM on a shared card. We
     monkeypatch it to ES_GPU_UTIL (default 0.38 ~= 30GB of an 80GB A800) so it
     fits in the free headroom of a busy card.
  2. LoRA merge defaults to torch.hub dir (~/.cache -> small home partition). We
     pass cache_dir under /data2 so the ~17GB merged model lands on the big disk.

Launch (Qwen3-VL-8B on card 3):
    CUDA_VISIBLE_DEVICES=3 \
    ES_BACKBONE=qwen3vl_vllm \
    ES_BASE=/data2/zxr/huggingface_models/Qwen_Qwen3-VL-8B-Instruct \
    ES_LORA=/data2/zxr/huggingface_models/EditScore_EditScore-Qwen3-VL-8B-Instruct \
    ES_CACHE=/data2/zxr/rubric_baselines/editscore_merged/qwen3vl8b \
    ES_GPU_UTIL=0.38 ES_PORT=8102 \
    python /data2/zxr/rubric_baselines/serve_editscore.py
"""
import base64
import os
import sys
import tempfile
from typing import List, Optional

# Drop the script's own dir from sys.path (a sibling EditScore/ repo folder would
# otherwise shadow the installed editscore package -- same trap as EditReward).
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# --- safeguard 1: cap vLLM GPU memory before EditScore builds the LLM ---------
import vllm

_GPU_UTIL = float(os.environ.get("ES_GPU_UTIL", "0.38"))
_orig_llm_init = vllm.LLM.__init__


def _capped_llm_init(self, *args, **kwargs):
    kwargs.setdefault("gpu_memory_utilization", _GPU_UTIL)
    return _orig_llm_init(self, *args, **kwargs)


vllm.LLM.__init__ = _capped_llm_init
# ------------------------------------------------------------------------------

from editscore import EditScore

BACKBONE = os.environ.get("ES_BACKBONE", "qwen3vl_vllm")
BASE = os.environ.get("ES_BASE", "/data2/zxr/huggingface_models/Qwen_Qwen3-VL-8B-Instruct")
LORA = os.environ.get("ES_LORA", "/data2/zxr/huggingface_models/EditScore_EditScore-Qwen3-VL-8B-Instruct")
CACHE = os.environ.get("ES_CACHE", "/data2/zxr/rubric_baselines/editscore_merged/qwen3vl8b")
SCORE_RANGE = int(os.environ.get("ES_SCORE_RANGE", "25"))
MAX_LEN = int(os.environ.get("ES_MAXLEN", "4096"))
MAX_BATCHED = int(os.environ.get("ES_MAX_BATCHED", str(MAX_LEN)))
NUM_PASS = int(os.environ.get("ES_NUM_PASS", "1"))
PORT = int(os.environ.get("ES_PORT", "8102"))

app = FastAPI(title="EditScore scorer")
_scorer = None


def get_scorer():
    global _scorer
    if _scorer is None:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        _scorer = EditScore(
            backbone=BACKBONE,
            model_name_or_path=BASE,
            lora_path=LORA,
            cache_dir=CACHE,
            score_range=SCORE_RANGE,
            max_model_len=MAX_LEN,
            max_num_batched_tokens=MAX_BATCHED,
            num_pass=NUM_PASS,
            tensor_parallel_size=1,
        )
    return _scorer


def _resolve(img: str) -> str:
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


def _score_one(instruction: str, src: str, edited: str) -> dict:
    scorer = get_scorer()
    sp, ep = _resolve(src), _resolve(edited)
    tmp = [p for p, o in ((sp, src), (ep, edited)) if p != o]
    try:
        result = scorer.evaluate([sp, ep], instruction)
    finally:
        for p in tmp:
            try:
                os.remove(p)
            except OSError:
                pass
    # result is a dict with per-dimension scores + 'overall'; be defensive.
    if isinstance(result, dict):
        overall = result.get("overall")
        return {"score": float(overall) if overall is not None else None, "detail": result}
    return {"score": float(result), "detail": None}


@app.get("/health")
def health():
    return {"status": "ok", "model": "EditScore", "backbone": BACKBONE, "base": BASE,
            "lora": LORA, "score_range": SCORE_RANGE, "loaded": _scorer is not None}


@app.post("/score")
def score(req: ScoreReq):
    r = _score_one(req.instruction, req.source_image, req.edited_image)
    return {"score": r["score"], "model": "EditScore", "scale": f"0-{SCORE_RANGE}_calibrated", "detail": r["detail"]}


@app.post("/score_batch")
def score_batch(req: BatchReq):
    scores, details = [], []
    for it in req.items:
        try:
            r = _score_one(it.instruction, it.source_image, it.edited_image)
            scores.append(r["score"])
            details.append(r["detail"])
        except Exception as e:  # keep one bad item from killing the whole batch
            scores.append(None)
            details.append({"error": f"{type(e).__name__}: {e}"})
    return {"scores": scores, "model": "EditScore", "scale": f"0-{SCORE_RANGE}_calibrated", "details": details}


if __name__ == "__main__":
    get_scorer()
    print(f">>> EditScore ready on :{PORT} (gpu_util={_GPU_UTIL})")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
