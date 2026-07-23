# encoding=utf-8
"""Image-edit API client.

Wraps the OpenAI-compatible `/v1/images/edits` endpoint. Default model is
`gpt-image-1` (the public version of GPT image tool); switch via --model
when `gpt-image-2` becomes available.

This is an HTTP-level wrapper (multipart/form-data), not the python-openai
SDK, to stay consistent with src/client/llm_client.py and use the same
proxy in src/config.py.

## Why multipart/form-data, not base64-in-JSON?

The OpenAI /images/edits endpoint requires multipart/form-data — the image
must be sent as a file field, not a base64 string inside JSON. Some other
vision APIs accept `"image": "data:image/png;base64,..."` inside a JSON body,
but that pattern does NOT work here.

If you switch to an API that accepts base64-in-JSON, the pattern is:
    import base64
    b64 = base64.b64encode(open(path,"rb").read()).decode()
    json={"model":..., "prompt":..., "image": f"data:image/png;base64,{b64}"}
    requests.post(url, headers=headers, json=json)

Trade-offs:
  multipart  — raw binary, smaller payload, HTTP-standard file upload
  base64     — ~33% larger payload, but simpler if API is JSON-only

Usage (as a library):
    from src.client.image_edit_client import edit_image
    edit_image(
        src_image_path="data/images/foo/src.jpg",
        instruction="Add red lipstick.",
        dest_path="data/images_gen/foo/tgt.png",
        model="gpt-image-1",
        size="1024x1024",
    )
"""

import logging
import os
import random
import time
import base64
from pathlib import Path

import requests

from src.config import MODEL_API_INFO_DICT, REQUEST_TIMEOUT


log = logging.getLogger(__name__)


def edit_image(
    src_image_path,
    instruction,
    dest_path,
    model="gpt-image-1",
    size="1024x1024",
    quality="medium",
    n=1,
    max_web_retries=5,
):
    """Edit a single image. Returns dest_path on success, raises on failure.

    Picks one (base_url, api_key) per attempt from MODEL_API_INFO_DICT.
    Saves the first returned image to `dest_path`.
    """
    src_path = Path(src_image_path)
    if not src_path.exists():
        raise FileNotFoundError(src_image_path)

    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    last_err = None
    for attempt in range(max_web_retries):
        base_url = random.choice(list(MODEL_API_INFO_DICT.keys()))
        api_key = random.choice(MODEL_API_INFO_DICT[base_url])
        url = base_url.rstrip("/") + "/images/edits"
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            with open(src_path, "rb") as f:
                files = {"image": (src_path.name, f, "image/png")}
                data = {
                    "model": model,
                    "prompt": instruction,
                    "size": size,
                    "n": str(n),
                    "quality": quality,
                }
                r = requests.post(
                    url, headers=headers, files=files, data=data,
                    timeout=REQUEST_TIMEOUT,
                )

            if r.status_code == 429:
                wait = 5 * (attempt + 1)
                log.warning(f"rate-limited, wait {wait}s")
                time.sleep(wait)
                continue
            if r.status_code != 200:
                last_err = f"http_{r.status_code}: {r.text[:300]}"
                log.warning(f"attempt {attempt+1}: {last_err}")
                time.sleep(2 + attempt)
                continue

            payload = r.json()
            items = payload.get("data") or []
            if not items:
                last_err = f"no data in response: {payload}"
                time.sleep(2)
                continue

            item = items[0]
            if "b64_json" in item:
                img_bytes = base64.b64decode(item["b64_json"])
                with open(dest, "wb") as f:
                    f.write(img_bytes)
                return str(dest)
            if "url" in item:
                img_url = item["url"]
                imr = requests.get(img_url, timeout=60)
                if imr.status_code == 200:
                    with open(dest, "wb") as f:
                        f.write(imr.content)
                    return str(dest)
                last_err = f"image download {imr.status_code}"
                time.sleep(2)
                continue
            last_err = f"item has neither b64_json nor url: {item}"
            time.sleep(2)
            continue

        except requests.exceptions.RequestException as e:
            last_err = f"net_err: {type(e).__name__}: {e}"
            log.warning(f"attempt {attempt+1}: {last_err}")
            time.sleep(2 + attempt)
        except Exception as e:
            last_err = f"unexpected: {type(e).__name__}: {e}"
            log.warning(f"attempt {attempt+1}: {last_err}")
            time.sleep(2 + attempt)

    raise RuntimeError(f"all retries failed. last: {last_err}")


# Smoke test entrypoint
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--model", default="gpt-image-1")
    ap.add_argument("--size", default="1024x1024")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO)
    out = edit_image(
        src_image_path=args.src,
        instruction=args.prompt,
        dest_path=args.dest,
        model=args.model,
        size=args.size,
    )
    print("OK ->", out)
