# encoding=utf-8
"""图像模型 API 统一调用接口，模仿 call_llm_refine / call_mllm_refine 的设计。

提供图像相关的 API 封装：
  - call_image_edit_refine() - 图像编辑（images/edits 表单或 chat/completions JSON）
  - 未来可扩展：call_text_to_image_refine(), call_image_caption_refine() 等

封装功能：
  - 429/5xx 指数退避重试
  - 可选的生成结果验证（post_verification_func）
  - 统一的错误处理和日志记录

设计原则：
  1. 与 llm_client.py 的 call_llm_refine / call_mllm_refine 保持一致的接口风格
  2. 调用方只需关心业务逻辑（指令 + 源图），不用自己处理重试/错误
  3. 返回值：成功时返回图片字节流（或验证后的结果），失败时抛出异常

使用示例：
    from llm_client.image_model_client import call_image_edit_refine
    from PIL import Image

    # 基础用法（指定尺寸）
    image_bytes = call_image_edit_refine(
        src_image_path="path/to/image.jpg",
        instruction="make the person smile",
        engine="gpt-image-2-c",
        size="1024x1024",
    )

    # 保持原图宽高比（在调用方读取尺寸）
    width, height = Image.open("path/to/image.jpg").size
    image_bytes = call_image_edit_refine(
        src_image_path="path/to/image.jpg",
        instruction="make the person smile",
        size=f"{width}x{height}",
    )

    # 带验证的用法
    def verify_image(image_bytes, **kwargs):
        # 检查图片大小、格式等
        if len(image_bytes) < 1024:
            return False, None, "image too small"
        return True, image_bytes, None

    image_bytes = call_image_edit_refine(
        src_image_path="path/to/image.jpg",
        instruction="make the person smile",
        size="1024x1024",
        post_verification_func=verify_image,
    )
"""

import base64
import json
import logging
import os
import random
import re
import time
from pathlib import Path
from typing import Optional, Callable, Tuple, Any

import requests

from PIL import Image
import io

from .model_registry import MODEL_REGISTRY, resolve_endpoint, resolve_model_name
from .image_prompt_enhancement_client import enhance_image_edit_prompt

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# 默认图像生成模型
DEFAULT_IMAGE_MODEL = "gpt-image-2-c"
DEFAULT_TIMEOUT = 180  # seconds (image gen can be slow)

RETRY_STATUSES = {408, 425, 500, 502, 503, 504}
RATE_LIMIT_STATUSES = {429}

MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

# ---------------------------------------------------------------------------
# 图像尺寸计算
# ---------------------------------------------------------------------------

def get_valid_gpt_image_size(img_width: int, img_height: int) -> str:
    """
    根据官方约束，计算出既符合限制、又无限接近原图比例的尺寸字符串。
    约束条件：
    1. 16的倍数
    2. 最大边 <= 3840, 最小边 >= 对应的最小值（保证总像素 >= 655360）
    3. 比例 <= 3:1
    4. 655,360 <= 总像素 <= 8,294,400
    """
    # 1. 优先尝试直接将原图宽高对齐到 16 的倍数（四舍五入，更接近原图）
    w = round(img_width / 16) * 16
    h = round(img_height / 16) * 16

    # 确保宽高至少为 16
    w = max(16, w)
    h = max(16, h)

    current_pixels = w * h
    long_edge = max(w, h)
    short_edge = min(w, h)
    ratio = long_edge / short_edge if short_edge > 0 else 1.0

    # 2. 检查是否完全满足官方的所有约束
    is_valid = (
        long_edge <= 3840 and
        ratio <= 3.0 and
        655360 <= current_pixels <= 8294400
    )

    if is_valid:
        return f"{w}x{h}"

    # 3. 如果不满足（比如原图太大、太小或比例极端），进行等比例缩放（Scaling）
    # 目标：在保持 ratio 不变的前提下，把像素或边长拉回到合规区间

    # 限制 1：像素过大时，等比缩小
    if current_pixels > 8294400:
        scale = (8294400 / current_pixels) ** 0.5
        w = int(w * scale)
        h = int(h * scale)

    # 限制 2：像素过小时，等比放大
    elif current_pixels < 655360:
        scale = (655360 / current_pixels) ** 0.5
        w = int(w * scale)
        h = int(h * scale)

    # 限制 3：最长边超过 3840 时，等比缩小
    if max(w, h) > 3840:
        scale = 3840 / max(w, h)
        w = int(w * scale)
        h = int(h * scale)

    # 限制 4：宽高比大于 3:1 时，对长边进行裁剪或按 3:1 调整（通常按 3:1 压极限）
    if ratio > 3.0:
        if w > h:
            w = h * 3
        else:
            h = w * 3

    # 4. 缩放后，必须"再次严格对齐到 16 的倍数"（四舍五入）
    w = round(w / 16) * 16
    h = round(h / 16) * 16

    # 兜底防止变成 0
    w = max(16, w)
    h = max(16, h)

    return f"{w}x{h}" 


def call_image_edit_refine(
    src_image_path: str,
    instruction: str,
    engine: str = DEFAULT_IMAGE_MODEL,
    size: str = "auto",
    quality: str = "auto",
    response_format: str = "b64_json",
    max_retries: int = 3,
    post_verification_func: Optional[Callable[[bytes, Any], Tuple[bool, Any, Optional[str]]]] = None,
    enable_error_hint: bool = True,
    kwargs: Optional[dict] = None,
) -> bytes:
    """图像编辑 API 统一调用接口（模仿 call_llm_refine / call_mllm_refine）

    Args:
        src_image_path: 源图片路径
        instruction: 编辑指令（prompt）
        engine: 模型名称（从 model_registry 解析 base_url + api_key）
        size: 图片尺寸（支持的值）
            - same_ratio: 自动读取原图尺寸，保持原图宽高比（推荐）
            - "1024x1024", "1024x768", "768x1024" 等: 明确指定尺寸
            - "auto"（默认）: 让 gpt-image-2 模型自动选择输出分辨率
                     ⚠️ 注意：模型会自动选择输出分辨率，但这个自动选择可能不会保持原图比例，
                     你无法保证它生成的图和原图是相同比例
        quality: 图片画质（low, medium, high, auto）
        response_format: 响应格式（b64_json 或 url）
        max_retries: 最大重试次数（429/5xx 时指数退避）
        post_verification_func: 可选的验证函数
            签名: (image_bytes: bytes, **kwargs) -> (bool, result, error_msg)
            - bool: 是否成功
            - result: 成功时为处理后的结果（默认返回原 image_bytes），失败时可为 None
            - error_msg: 失败时的错误信息
        enable_error_hint: 验证失败时是否在 instruction 中加入错误提示
        kwargs: 传递给 post_verification_func 的额外参数

    Returns:
        成功时返回图片字节流（或 post_verification_func 的 result）
        失败时抛出异常

    Raises:
        RuntimeError: API 调用失败（达到重试上限）
        FileNotFoundError: 源图片不存在
        ValueError: 验证失败（达到重试上限）
    """
    # ========== 参数准备 ==========
    kwargs = kwargs or {}
    src_path = Path(src_image_path)

    if not src_path.exists():
        raise FileNotFoundError(f"Source image not found: {src_path}")

    # 如果 size 为 same_ratio，自动读取原图尺寸
    if size == "same_ratio":
        try:
            with Image.open(src_path) as img:
                width, height = img.size
                size = get_valid_gpt_image_size(width, height)
                log.info(f"Auto-inferred size from source image: {size}")
                # 自动设置 expected_size 用于验证
                if "expected_size" not in kwargs:
                    kwargs["expected_size"] = size
        except Exception as e:
            log.warning(f"Failed to infer size from {src_path}: {e}, using size='auto'")
            size = "auto"

    # 从 model_registry 解析端点
    base_url, api_key = resolve_endpoint(engine)
    endpoint = MODEL_REGISTRY[engine].get("endpoint", "images/edits")

    # 读取源图片
    with open(src_path, "rb") as f:
        src_bytes = f.read()

    # ========== 初始化变量 ==========
    last_error_msg = None
    verification_retry_count = 0
    try_time = 0
    t0 = time.time()
    current_instruction = instruction  # 当前使用的 instruction（验证失败时会加错误提示）

    pre_process = MODEL_REGISTRY[engine].get("pre_process")
    if pre_process:
        try:
            current_instruction = enhance_image_edit_prompt(
                instruction, src_bytes, src_path.name, pre_process
            )
        except Exception as e:
            log.warning("Context IR enhancement failed; using original instruction: %s", e)
    generation_instruction = current_instruction

    # ========== 主循环 ==========
    while try_time < max_retries:
        try:
            try_time += 1
            response = None

            # ========== 按协议发送请求并提取图片 ==========
            headers = {"Authorization": f"Bearer {api_key}"}
            url = base_url.rstrip("/") + "/" + endpoint.strip("/")
            log.info(f"[{try_time}/{max_retries}] Calling image edit API: {engine}")

            if endpoint.strip("/") == "v3/images/generations":
                # Seedream /api/v3/images/generations requires a JSON body.
                # Sending these fields as multipart form data makes the API
                # report the misleading error "model name ... cannot be empty".
                mime = MIME.get(src_path.suffix.lower(), "image/jpeg")
                payload = {
                    "model": resolve_model_name(engine),
                    "prompt": current_instruction,
                    "image": f"data:{mime};base64,{base64.b64encode(src_bytes).decode('ascii')}",
                    "size": size,
                    "response_format": response_format,
                }
                response = requests.post(
                    url, headers={**headers, "Content-Type": "application/json"},
                    json=payload, timeout=DEFAULT_TIMEOUT,
                )
                response.raise_for_status()
                data_list = response.json().get("data", [])
                if not data_list:
                    raise ValueError("Empty data in Seedream response")
                entry = data_list[0]
                if "b64_json" in entry:
                    image_bytes = base64.b64decode(entry["b64_json"])
                elif "url" in entry:
                    img_resp = requests.get(entry["url"], timeout=DEFAULT_TIMEOUT)
                    if img_resp.status_code != 200:
                        raise RuntimeError(f"Failed to fetch image URL: HTTP {img_resp.status_code}")
                    image_bytes = img_resp.content
                else:
                    raise ValueError(f"No b64_json or url in Seedream response: {entry}")
            elif endpoint.strip("/") == "chat/completions":
                # Chat 协议：JSON 输入，实测返回 Markdown 内嵌的 base64 图片。
                mime = MIME.get(src_path.suffix.lower(), "image/jpeg")
                image_url = f"data:{mime};base64,{base64.b64encode(src_bytes).decode('ascii')}"
                payload = {
                    "model": resolve_model_name(engine),
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": current_instruction},
                            {"type": "image_url", "image_url": {"url": image_url}},
                        ],
                    }],
                    "stream": False,
                }
                response = requests.post(
                    url, headers=headers, json=payload, timeout=DEFAULT_TIMEOUT,
                )
                response.raise_for_status()
                choices = response.json().get("choices", [])
                if not choices:
                    raise ValueError("Empty choices in chat image response")
                content = choices[0].get("message", {}).get("content")
                if not isinstance(content, str):
                    raise ValueError("Expected text content in chat image response")
                match = re.search(r"data:image/[^;\s]+;base64,([A-Za-z0-9+/=]+)", content)
                if not match:
                    raise ValueError("No base64 image in chat response content")
                image_bytes = base64.b64decode(match.group(1), validate=True)
            elif endpoint.rstrip("/").endswith(":generateContent"):
                # Gemini 原生 generateContent 协议：图片作为 inline_data 输入，
                # 生成结果从 candidates[].content.parts[].inlineData 中提取。
                mime = MIME.get(src_path.suffix.lower(), "image/jpeg")
                payload = {
                    "contents": [{
                        "parts": [
                            {"text": current_instruction},
                            {"inline_data": {
                                "mime_type": mime,
                                "data": base64.b64encode(src_bytes).decode("ascii"),
                            }},
                        ],
                    }],
                    "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
                }
                response = requests.post(
                    url, headers={**headers, "Content-Type": "application/json"},
                    json=payload, timeout=DEFAULT_TIMEOUT,
                )
                response.raise_for_status()
                candidates = response.json().get("candidates", [])
                image_bytes = None
                for candidate in candidates:
                    parts = candidate.get("content", {}).get("parts", [])
                    for part in parts:
                        inline_data = part.get("inlineData") or part.get("inline_data")
                        if inline_data and inline_data.get("data"):
                            image_bytes = base64.b64decode(inline_data["data"], validate=True)
                            break
                    if image_bytes is not None:
                        break
                if image_bytes is None:
                    raise ValueError("No inline image in Gemini generateContent response")
            else:
                # Images 协议：multipart/form-data 输入，data 数组返回图片。
                files_payload = {
                    "image": (src_path.name, src_bytes, MIME.get(src_path.suffix.lower(), "image/jpeg")),
                }
                data_payload = {
                    "model": resolve_model_name(engine),
                    "prompt": current_instruction,
                    "n": 1,
                    "size": size,
                    "quality": quality,
                    "response_format": response_format,
                }
                response = requests.post(
                    url, headers=headers, files=files_payload, data=data_payload,
                    timeout=DEFAULT_TIMEOUT,
                )
                response.raise_for_status()
                data_list = response.json().get("data", [])
                if not data_list:
                    raise ValueError("Empty data in API response")
                entry = data_list[0]
                if "b64_json" in entry:
                    image_bytes = base64.b64decode(entry["b64_json"])
                elif "url" in entry:
                    img_resp = requests.get(entry["url"], timeout=DEFAULT_TIMEOUT)
                    if img_resp.status_code != 200:
                        raise RuntimeError(f"Failed to fetch image URL: HTTP {img_resp.status_code}")
                    image_bytes = img_resp.content
                else:
                    raise ValueError(f"No b64_json or url in response: {entry}")

            elapsed = time.time() - t0
            log.info(f"✓ Image generated: {len(image_bytes)} bytes in {elapsed:.2f}s")

            # ========== 验证生成的图片 ==========
            if post_verification_func:
                success, result, error_msg = post_verification_func(image_bytes, **kwargs)
                if not success:
                    log.warning(f"Verification failed: {error_msg}")
                    last_error_msg = error_msg
                    verification_retry_count += 1

                    if try_time < max_retries:
                        # 验证失败，准备重试；用户明确要求保留此提示。
                        if enable_error_hint:
                            current_instruction = (
                                f"{generation_instruction}\n\n"
                                f"[RETRY {verification_retry_count}] Previous attempt failed: {error_msg}. "
                                f"Please generate again with correct specifications."
                            )
                            log.info(f"Verification retry {verification_retry_count} with error hint")
                        log.info(f"Retrying generation...")
                        continue
                    else:
                        raise ValueError(f"Verification failed after {max_retries} retries: {error_msg}")

                # 验证成功，返回 result（默认是 image_bytes 本身）
                return result if result is not None else image_bytes

            # 没有验证函数，直接返回图片字节流
            return image_bytes

        # ========== 异常处理 ==========
        except requests.exceptions.Timeout as e:
            log.error(f"requests.exceptions.Timeout: {e}")
            last_error_msg = f"Timeout: {e}"
            time.sleep(2)

        except requests.exceptions.ConnectionError as e:
            log.error(f"requests.exceptions.ConnectionError: {e}")
            last_error_msg = f"ConnectionError: {e}"
            time.sleep(2)

        except requests.exceptions.ProxyError as e:
            log.error(f"requests.exceptions.ProxyError: {e}")
            last_error_msg = f"ProxyError: {e}"
            time.sleep(2)

        except requests.exceptions.SSLError as e:
            log.error(f"requests.exceptions.SSLError: {e}")
            last_error_msg = f"SSLError: {e}"
            time.sleep(2)

        except requests.exceptions.HTTPError as e:
            # HTTP 错误（4xx, 5xx）
            status_code = e.response.status_code if e.response is not None else None

            # 读取响应 body（可能包含详细错误信息）
            resp_body = ""
            try:
                if e.response is not None:
                    resp_body = e.response.text[:800]
            except Exception as ex:
                log.warning(f"Failed to read HTTP response body: {ex}")
                resp_body = "<failed to read response body>"

            log.error(f"requests.exceptions.HTTPError: {status_code} {e} | key=...{(api_key or '')[-8:]} model={engine} | body={resp_body}")
            last_error_msg = f"HTTPError: {status_code} {e} | body={resp_body}"

            # 一律走完 max_retries，最后由循环外统一抛。
            # 不给任何状态码开提前抛的口子（含 401/403/451 鉴权和 4xx 请求错误）。
            if status_code and (status_code >= 500 or status_code == 429):
                # 服务端错误 (5xx) 或 429 rate limit：指数退避
                wait_time = min(5 + try_time * 2, 60)
                log.info(f"Server error {status_code}, retry {try_time}/{max_retries} after {wait_time}s")
                time.sleep(wait_time)
            else:
                log.info(f"HTTP error {status_code}, retry {try_time}/{max_retries} after 3s")
                time.sleep(3)

        except json.JSONDecodeError as e:
            status = getattr(response, "status_code", None)
            content_type = getattr(response, "headers", {}).get("Content-Type") if response is not None else None
            body = getattr(response, "text", "")[:500] if response is not None else ""
            log.error(
                "json.JSONDecodeError: %s | HTTP %s | content-type=%s | body=%r",
                e, status, content_type, body,
            )
            last_error_msg = f"JSONDecodeError: {e} (HTTP {status}, content-type={content_type}, body={body!r})"
            time.sleep(2)

        except ValueError as e:
            log.error(f"ValueError: {e}")
            last_error_msg = f"ValueError: {e}"
            time.sleep(2)

        except Exception as e:
            # 捕获所有其他未预期的异常
            log.error(f"Unexpected error: {type(e).__name__}: {e}")
            import traceback
            log.error(traceback.format_exc())
            last_error_msg = f"{type(e).__name__}: {e}"
            time.sleep(2)

    # ========== 超过最大重试次数 ==========
    raise RuntimeError(f"Max retries ({max_retries}) exceeded. Last error: {last_error_msg}")
