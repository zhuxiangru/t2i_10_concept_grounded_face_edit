# encoding=utf-8

# source
# https://blog.csdn.net/sherlockMa/article/details/143433080

import requests
import json
from PIL import Image
import base64
import io
import random
import time
import re
import functools
from rich import print
import logging
import pprint
from typing import Optional, List, Dict, Any, Tuple

import sys
from .config import (
    ENGINE,
    IMAGE_MODE,
    REQUEST_TIMEOUT,
    get_safe_temperature,
)
from .model_registry import resolve_endpoint, resolve_model_name


def _join_endpoint(base_url, endpoint_path, default_path):
    path = (endpoint_path or default_path).strip("/")
    if not path:
        raise ValueError("endpoint_path must not be empty")
    return base_url.rstrip("/") + "/" + path


# ---- Disk error log ----
# Env: PIPELINE_ERROR_LOG (defaults to /tmp/pipeline_errors.jsonl)
# Only failed API calls (non-200, exception, verify fail after max retries) are appended.
import os as _os
import datetime as _dt
import threading as _threading

_ERROR_LOG_PATH = _os.environ.get("PIPELINE_ERROR_LOG", "/tmp/pipeline_errors.jsonl")
_ERROR_LOG_LOCK = _threading.Lock()


def _log_api_error(engine, base_url, error_type, error_msg, prompt_snippet="", extra=None):
    """Append one JSON record per API-level failure. Thread-safe."""
    try:
        rec = {
            "ts": _dt.datetime.now().isoformat(timespec="seconds"),
            "engine": engine,
            "base_url": base_url,
            "error_type": error_type,
            "error_msg": (error_msg or "")[:1000],
            "prompt_snippet": (prompt_snippet or "")[:500],
        }
        if extra:
            rec.update(extra)
        line = json.dumps(rec, ensure_ascii=False)
        with _ERROR_LOG_LOCK:
            with open(_ERROR_LOG_PATH, "a") as f:
                f.write(line + "\n")
    except Exception as e:
        logging.error(f"Failed to write API error log to {_ERROR_LOG_PATH}: {e}")


def _pick_endpoint(engine):
    """model 名 → (base_url, api_key)，确定性映射，凭证只在 model_registry.py 维护。

    历史 bug：这里曾对多个 key 做 random.choice，导致某模型被随机分到不属于它
    分组的 key → 503「无可用渠道」，被误当成 API 抖动。现在改为确定性解析。

    engine 缺省（None/空）时回退到 config.ENGINE 默认模型——保留干净版本来的行为。
    """
    if not engine:
        engine = ENGINE
    return resolve_endpoint(engine)

# 日志配置由入口脚本统一初始化，这里不再重复配置
# 如果单独运行本模块，需要先调用日志初始化

def print_func_location(func):
    while isinstance(func, functools.partial):
        func = func.func
    code = func.__code__
    return f"{code.co_filename}:{code.co_firstlineno} {func.__name__}"

def encode_image(image_path):       # 编码本地图片的函数
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')


def _local_image_payloads(image_paths, max_image_size=None):
    """Load local images, resizing only when an explicit size limit is provided.

    ``max_image_size`` may be an integer (maximum width and height) or a
    ``(width, height)`` tuple. Resizing affects request payloads only; source
    files and ``original_data`` remain unchanged for adaptive error retries.
    """
    payloads = []
    for image_path in image_paths:
        with open(image_path, "rb") as image_file:
            data = image_file.read()
        payload = {
            "path": str(image_path),
            "original_data": data,
            "data": data,
            "mime_type": get_image_mime_type(image_path),
            "size": None,
            "resize_count": 0,
        }
        if max_image_size is not None:
            limit = ((max_image_size, max_image_size)
                     if isinstance(max_image_size, int) and not isinstance(max_image_size, bool)
                     else max_image_size)
            if (not isinstance(limit, (tuple, list)) or len(limit) != 2
                    or any(not isinstance(value, int) or isinstance(value, bool) or value < 1
                           for value in limit)):
                raise ValueError("max_image_size must be a positive integer or (width, height)")
            with Image.open(io.BytesIO(data)) as source:
                source = _jpeg_rgb(source)
                original_size = source.size
                source.thumbnail(tuple(limit), Image.Resampling.LANCZOS)
                if source.size != original_size:
                    output = io.BytesIO()
                    source.save(output, format="JPEG", quality=90, optimize=True)
                    payload.update(data=output.getvalue(), mime_type="image/jpeg",
                                   size=source.size, resize_count=1)
                    logging.info("Request image size limit: %s %sx%s -> %sx%s",
                                 image_path, *original_size, *source.size)
        payloads.append(payload)
    return payloads


def _jpeg_rgb(image):
    from PIL import ImageOps
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def _is_image_patch_limit_error(status_code, body):
    """Only repair explicit image patch-limit errors, not arbitrary HTTP 400s."""
    text = body.lower()
    return (status_code == 400 and "image" in text and "patch" in text
            and "limit" in text and ("exceed" in text or "too many" in text))


def _is_request_image_size_limit_error(status_code, body):
    """Recognize provider request/image-string size errors returned as 400 or 429."""
    text = body.lower()
    request_body_limit = (
        status_code == 429
        and (("请求体超过" in body and "32 mib" in text)
             or ("request body" in text and "32 mib" in text))
    )
    data_uri_limit = (
        status_code == 400
        and "max bytes per data-uri item" in text
        and ("exceeded" in text or "exceed" in text or "超过" in body)
    )
    string_length_limit = (
        status_code == 400
        and "string value length" in text
        and "exceeds the maximum allowed" in text
        and "getmaxstringlength()" in text
    )
    return request_body_limit or data_uri_limit or string_length_limit


def _shrink_largest_local_image(payloads, jpeg_quality=90, by_pixels=False):
    """Halve the largest current image payload, keeping its long side >= 512."""
    def weight(index):
        if by_pixels:
            with Image.open(io.BytesIO(payloads[index]["data"])) as image:
                return image.width * image.height
        return len(payloads[index]["data"])

    for index in sorted(range(len(payloads)), key=weight, reverse=True):
        payload = payloads[index]
        with Image.open(io.BytesIO(payload["original_data"])) as source:
            source = _jpeg_rgb(source)
            current_size = payload["size"] or source.size
            target_size = (max(1, current_size[0] // 2), max(1, current_size[1] // 2))
            if target_size == current_size or max(target_size) < 512:
                continue
            source.thumbnail(target_size, Image.Resampling.LANCZOS)
            output = io.BytesIO()
            source.save(output, format="JPEG", quality=jpeg_quality, optimize=True)
        old_bytes = len(payload["data"])
        payload.update(
            data=output.getvalue(), mime_type="image/jpeg", size=source.size,
            resize_count=payload["resize_count"] + 1,
        )
        return {
            "index": index, "path": payload["path"],
            "old_size": current_size, "new_size": source.size,
            "old_bytes": old_bytes, "new_bytes": len(payload["data"]),
            "resize_count": payload["resize_count"],
        }
    return None


def get_image_mime_type(image_path):
    """根据文件扩展名返回 MIME type，如果无法识别则用 PIL 检测实际格式"""
    import os
    ext = os.path.splitext(image_path)[1].lower()
    mime_map = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
    }
    if ext in mime_map:
        return mime_map[ext]

    # 扩展名无法识别时，用 PIL 检测实际格式
    try:
        with Image.open(image_path) as img:
            format_lower = img.format.lower()
            if format_lower == 'jpeg':
                return 'image/jpeg'
            elif format_lower == 'png':
                return 'image/png'
            elif format_lower == 'gif':
                return 'image/gif'
            elif format_lower == 'webp':
                return 'image/webp'
            else:
                return 'image/jpeg'  # 默认回退
    except Exception:
        return 'image/jpeg'  # 异常时回退


def call_mllm_refine(
    prompt,
    image_paths,
    engine=ENGINE,
    temperature=None,  # 未显式提供时不发送 temperature 参数
    top_p=None,           # 未显式提供时不发送 top_p 参数
    repetition_penalty=1.05,
    max_tokens=32768,     # 提高 max_tokens，支持复杂任务（29步方法论+伪代码需要约20k tokens）
    mode=IMAGE_MODE,
    post_verification_func=None,  # 签名: (json_obj, **kwargs) -> (bool, result, error_msg)
    kwargs=None,
    max_web_retries=10,       # 重试上限。达到即 raise，调用方须记录错误并跳过该 case
    max_parse_retries=5,      # 解析失败重试上限（带error hint）
    enable_error_hint=True,   # 是否在重试时加入错误提示
    response_format=None,     # 可选，如 {"type": "json_object"} 强制JSON输出
    interaction_logger=None,  # 交互记录器（可选）
    logger_stage="",          # 记录器阶段标识
    logger_round_info=None,   # 记录器轮次信息
    endpoint_path="chat/completions",
    max_image_size=None,
):
    """
    增强版MLLM调用器，支持：
    1. 网络级错误自动重试
    2. 解析/验证失败时带错误提示重试

    Args:
        post_verification_func: 验证函数，签名为 (json_obj, **kwargs) -> (bool, result, error_msg)
            - bool: 是否成功
            - result: 成功时为解析结果，失败时可为None
            - error_msg: 失败时的错误信息，成功时可为None或""
        interaction_logger: 交互记录器（可选）
        logger_stage: 记录器阶段标识（如 "oneshot_generation"）
        logger_round_info: 记录器轮次信息（如 {"mini_round": 1, "retry": 0}）
        max_image_size: 可选的请求图片尺寸上限；整数表示宽高上限相同，
            也可传 (max_width, max_height)。默认 None，不做预缩放。

    Returns:
        成功时返回 result（post_verification_func 的第二个返回值）
    """
    kwargs = kwargs or {}
    # 调用点可能显式传 engine=None（覆盖默认值）→ 回退到 config.ENGINE。
    # engine 用于查找端点；请求模型名优先使用注册项的 model 字段。
    if not engine:
        engine = ENGINE
    model_name = resolve_model_name(engine)
    if temperature is not None:
        temperature = get_safe_temperature(temperature, model_name)
    base_url, api_key = _pick_endpoint(engine)

    try_time = 0
    parse_retry_count = 0
    parse_fail_total = 0
    max_parse_fail_total = max(max_web_retries, 20)
    current_prompt = prompt
    last_error_msg = None
    last_response_snippet = None
    if isinstance(image_paths, str):
        image_paths = [image_paths]
    else:
        image_paths = list(image_paths)
    if max_image_size is not None and mode != "local":
        raise ValueError("max_image_size is supported only when mode='local'")
    local_payloads = (_local_image_payloads(image_paths, max_image_size=max_image_size)
                      if mode == "local" else None)

    # 网络/服务端错误（5xx、429、SSL、超时、连接）最多重试 max_web_retries 次。
    # 达到上限仍失败 → raise，调用方须记录错误并跳过该 case，绝不用残缺信息打分。
    # 只有服务端明确安全拒绝（401/403/451）或客户端错误（4xx）才立即永久放弃。
    # parse 失败（拿到 200 但内容坏）有独立总上限。
    while try_time < max_web_retries:
        try:
            try_time += 1

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}"
            }

            # ========== 图像处理 ==========
            image_urls = []
            if mode == "local":
                for payload_image in local_payloads:
                    base64_image = base64.b64encode(payload_image["data"]).decode("ascii")
                    mime_type = payload_image["mime_type"]
                    image_url = f"data:{mime_type};base64,{base64_image}"
                    image_urls.append(image_url)
            else:
                for image_path in image_paths:
                    image_urls.append(image_path)

            # ========== 构建payload ==========
            messages = []

            # user message（问题 + 图片）
            if len(image_urls) == 1:
                user_content = [
                    {"type": "image_url", "image_url": {"url": image_urls[0]}},
                    {"type": "text", "text": current_prompt},
                ]
            else:
                user_content = [{"type": "text", "text": current_prompt}]
                for image_url in image_urls:
                    user_content.append({
                        "type": "image_url",
                        "image_url": {"url": image_url}
                    })
            messages.append({"role": "user", "content": user_content})

            payload = {
                "model": model_name,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            if temperature is not None:
                payload["temperature"] = temperature
            if top_p is not None:
                payload["top_p"] = top_p
            if response_format is not None:
                payload["response_format"] = response_format

            # ========== 发送请求 ==========
            # dump payload 结构（图片截断，只看 messages 角色和文本前200字符）
            _debug_msgs = []
            for m in payload["messages"]:
                _dm = {"role": m["role"]}
                if isinstance(m["content"], str):
                    _dm["content"] = m["content"][:200] + "..." if len(m["content"]) > 200 else m["content"]
                elif isinstance(m["content"], list):
                    _dm["content"] = []
                    for part in m["content"]:
                        if part.get("type") == "text":
                            txt = part["text"]
                            _dm["content"].append({"type": "text", "text": txt[:200] + "..." if len(txt) > 200 else txt})
                        elif part.get("type") == "image_url":
                            _dm["content"].append({"type": "image_url", "url": "...(truncated)"})
                _debug_msgs.append(_dm)
            logging.debug(f"[PAYLOAD] model={payload['model']}, messages_structure={json.dumps(_debug_msgs, ensure_ascii=False, indent=2)}")

            response = requests.post(
                _join_endpoint(base_url, endpoint_path, "chat/completions"),
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            logging.debug(pprint.pformat(response, width=100))
            logging.debug(pprint.pformat(response.text, width=100))

            response = response.json()
            logging.debug(pprint.pformat(response, width=100))

            # if response.get("model") != engine:
            #     continue

            content = response.get("choices", [])[0].get("message", {}).get("content", "")
            logging.debug(pprint.pformat(content, width=100))

            # ========== 解析JSON ==========
            # 直接用 _safe_json_loads 处理，它会自动提取 JSON 代码块
            content_obj = _safe_json_loads(content)
            logging.debug(json.dumps(content_obj, indent=4, ensure_ascii=False))

            # ========== 调用验证函数（新的三返回值格式）==========
            if post_verification_func is not None:
                success, result, error_msg = post_verification_func(json_obj=content_obj, **kwargs)

                if success:
                    logging.debug(f"call fun {print_func_location(post_verification_func)}: successful!")
                    logging.debug(f"try_time={try_time}, parse_retry_count={parse_retry_count}")

                    # 记录成功的交互
                    # BUG FIX: 不能用 `if interaction_logger and ...`，因为 InteractionLogger
                    # 定义了 __len__（返回 len(self.records)）。Python 规则：有 __len__ 的对象，
                    # bool(obj) 会调用 len(obj)，返回 0 时 bool 为 False。
                    # 所以第一次调用时 records 为空 → len=0 → if 跳过 → 永远不记录（死循环）。
                    # 必须用 `is not None` 只判断对象是否存在，不触发 __len__。
                    logging.debug(f"[DEBUG-LOGGER-MLLM] interaction_logger={interaction_logger}, type={type(interaction_logger).__name__}, is_enabled={interaction_logger.is_enabled() if interaction_logger else 'N/A'}")
                    if interaction_logger is not None and interaction_logger.is_enabled():
                        round_info = logger_round_info or {}
                        round_info["retry"] = try_time - 1  # 记录重试次数（从0开始）
                        # 判断是 MLLM 还是 LLM
                        if 'image_paths' in locals() and image_paths:
                            interaction_logger.log_mllm_call(
                                stage=logger_stage,
                                prompt=prompt,
                                image_paths=image_paths if isinstance(image_paths, list) else [image_paths],
                                raw_response=content,
                                parsed_result=result,
                                round_info=round_info,
                                engine=engine,
                                success=True,
                            )
                        else:
                            interaction_logger.log_llm_call(
                                stage=logger_stage,
                                prompt=prompt,
                                raw_response=content,
                                parsed_result=result,
                                round_info=round_info,
                                engine=engine,
                                success=True,
                            )

                    return result  # 成功，返回解析结果

                else:
                    # 解析/验证失败
                    logging.warning(f"Verification failed: {error_msg}")
                    last_error_msg = error_msg
                    last_response_snippet = (content or "")[:500]
                    parse_retry_count += 1
                    parse_fail_total += 1

                    # Parse 失败 = 成功拿到 200 响应但内容无法解析（模型输出质量
                    # 问题，非 API 抖动）。这类有总上限，避免模型持续吐坏内容时死循环。
                    if parse_fail_total > max_parse_fail_total:
                        logging.error(f"Total parse failures ({parse_fail_total}) exceeded cap")
                        raise RuntimeError(
                            f"Max total parse failures ({max_parse_fail_total}) exceeded. "
                            f"Last error: {last_error_msg}"
                        )

                    if enable_error_hint and parse_retry_count <= max_parse_retries:
                        # 构造带错误提示的新prompt
                        current_prompt = _build_error_hint_prompt(
                            original_prompt=prompt,
                            last_response=last_response_snippet,
                            error_msg=last_error_msg,
                            retry_count=parse_retry_count
                        )
                        logging.info(f"Parse retry {parse_retry_count}/{max_parse_retries} with error hint")
                        continue
                    elif parse_retry_count > max_parse_retries:
                        logging.error(f"Max parse retries ({max_parse_retries}) exceeded")
                        # 重置为原prompt，并重置parse计数器，让下一轮web retry重新获得parse retry机会
                        current_prompt = prompt
                        parse_retry_count = 0
                        continue
            else:
                # 无验证函数，直接返回
                logging.debug(f"try_time={try_time}")
                return content_obj

        # ========== 网络/解析异常处理（保持不变）==========
        except KeyError as e:
            logging.error(f"KeyError: {e}, model={engine}")
            _log_api_error(engine, base_url, "KeyError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except json.decoder.JSONDecodeError as e:
            logging.error(f"json.decoder.JSONDecodeError: {e}")
            _log_api_error(engine, base_url, "JSONDecodeError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            last_error_msg = f"JSON解析失败: {e}"
            parse_retry_count += 1
            if enable_error_hint and parse_retry_count <= max_parse_retries:
                current_prompt = _build_error_hint_prompt(
                    original_prompt=prompt,
                    last_response=content[:500] if 'content' in dir() else "",
                    error_msg=last_error_msg,
                    retry_count=parse_retry_count
                )
            time.sleep(3 + try_time)

        except IndexError as e:
            logging.error(f"IndexError: {e}")
            _log_api_error(engine, base_url, "IndexError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except ConnectionResetError as e:
            logging.error(f"ConnectionResetError: {e}")
            _log_api_error(engine, base_url, "ConnectionResetError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.ProxyError as e:
            logging.error(f"requests.exceptions.ProxyError: {e}")
            _log_api_error(engine, base_url, "ProxyError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.SSLError as e:
            logging.error(f"requests.exceptions.SSLError: {e}")
            _log_api_error(engine, base_url, "SSLError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.ChunkedEncodingError as e:
            logging.error(f"requests.exceptions.ChunkedEncodingError: {e}")
            _log_api_error(engine, base_url, "ChunkedEncodingError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            last_error_msg = f"ChunkedEncodingError: {e}"
            wait_time = min(2 * try_time, 30)
            logging.info(f"Incomplete response, retry {try_time}/{max_web_retries} after {wait_time}s")
            time.sleep(wait_time)

        except requests.exceptions.ConnectionError as e:
            logging.error(f"requests.exceptions.ConnectionError: {e}")
            _log_api_error(engine, base_url, "ConnectionError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.Timeout as e:
            logging.error(f"requests.exceptions.Timeout: {e}")
            _log_api_error(engine, base_url, "Timeout", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.HTTPError as e:
            # ⭐ NEW: Handle HTTP errors (4xx, 5xx)
            status_code = e.response.status_code if e.response is not None else None

            # If status_code is None, try to extract from error message
            if status_code is None:
                import re
                match = re.search(r'(\d{3})\s+', str(e))
                if match:
                    status_code = int(match.group(1))

            # ⭐ 关键：记录服务端返回的完整 body。requests 的 str(e) 只有通用
            # "503 Server Error"，真正原因（如 "分组 X 下模型 Y 无可用渠道"）藏在
            # response body 里。不打出来就永远只能看到 "503"，无法区分配置错误 vs 真抖动。
            resp_body = ""
            try:
                if e.response is not None:
                    resp_body = e.response.text[:800]
            except Exception as ex:
                logging.warning(f"Failed to read HTTP response body: {ex}")
                resp_body = "<failed to read response body>"

            logging.error(f"requests.exceptions.HTTPError: {status_code} {e} | key=...{(api_key or '')[-8:]} model={engine} | body={resp_body}")
            _log_api_error(engine, base_url, f"HTTPError_{status_code}", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time, "resp_body": resp_body, "key_tail": (api_key or "")[-8:]})
            last_error_msg = f"HTTPError: {status_code} {e} | body={resp_body}"

            # 413 按编码字节数选最大图片；400 图片 patch 超限按像素面积选最大图片。
            # 仅缩小请求副本，不修改磁盘原图。
            # 宽高各减半后立即重试；若仍为 413，下轮会重新选择当时最大的图片。
            patch_limit = _is_image_patch_limit_error(status_code, resp_body)
            request_image_size_limit = _is_request_image_size_limit_error(status_code, resp_body)
            if (status_code == 413 or patch_limit or request_image_size_limit) and local_payloads:
                resized = _shrink_largest_local_image(local_payloads, by_pixels=patch_limit)
                if resized:
                    logging.warning(
                        "HTTP %s: resized largest request image %s from %sx%s (%.1f MiB) "
                        "to %sx%s (%.1f MiB), resize_count=%d; retrying",
                        status_code, resized["path"], *resized["old_size"],
                        resized["old_bytes"] / (1024 ** 2), *resized["new_size"],
                        resized["new_bytes"] / (1024 ** 2), resized["resize_count"],
                    )
                    try_time -= 1  # Adaptive payload repair is not a transient web retry.
                    continue
                raise RuntimeError(
                    f"API request remains too large but no local image can be reduced: {e}"
                )

            # 安全相关错误：不重试
            if status_code in [401, 403, 451]:
                logging.error(f"Security/Auth error {status_code}, not retrying")
                raise RuntimeError(f"API security error {status_code}: {e} | body={resp_body}")

            # 客户端错误（除了429 rate limit）：不重试
            if status_code and 400 <= status_code < 500 and status_code != 429:
                logging.error(f"Client error {status_code}, not retrying")
                raise RuntimeError(f"API client error {status_code}: {e} | body={resp_body}")

            # 配置错误伪装成 5xx：服务端返回 5xx 但 body 表明是"无可用渠道/模型不可用"
            # 这类靠重试永远好不了（key 与模型分组不匹配），必须停下报错，不能无脑重试。
            cfg_err_markers = ["无可用渠道", "distributor", "无可用", "not available", "no available channel"]
            if resp_body and any(m in resp_body for m in cfg_err_markers):
                logging.error(f"Config error disguised as {status_code} (model/channel unavailable), NOT retrying: {resp_body}")
                raise RuntimeError(
                    f"API config error {status_code}: model '{engine}' has no available channel "
                    f"for key ...{(api_key or '')[-8:]}. body={resp_body}"
                )

            # 服务端错误 (5xx) 或 429 rate limit：有限重试（最多 max_web_retries 次），
            # 指数退避封顶 60s。重试用尽后循环结束 → raise，调用方记录 error 并跳过该 case，
            # 绝不无限重试、绝不用残缺信息打分。
            if status_code and (status_code >= 500 or status_code == 429):
                wait_time = min(5 + try_time * 2, 60)
                logging.info(f"Server error {status_code}, retry {try_time}/{max_web_retries} after {wait_time}s")
                time.sleep(wait_time)
            else:
                # 未知状态码或无法提取，保守重试
                logging.info(f"Unknown HTTP error, retry {try_time}/{max_web_retries} after 3s")
                time.sleep(3)

        except json.JSONDecodeError as e:
            logging.error(f"json.JSONDecodeError: {e}")
            time.sleep(2)

        except AssertionError as e:
            logging.error(f"AssertionError: {e}")
            time.sleep(2)

        except Exception as e:
            # 捕获所有其他未预期的异常（如 AttributeError, TypeError 等）
            logging.error(f"Unexpected error in post_verification_func or other processing: {type(e).__name__}: {e}")
            import traceback
            logging.error(traceback.format_exc())
            last_error_msg = f"{type(e).__name__}: {e}"
            time.sleep(2)

    # 超过最大重试次数
    raise RuntimeError(f"Max web retries ({max_web_retries}) exceeded. Last error: {last_error_msg}")


def call_llm_refine(
    prompt,
    engine=ENGINE,
    temperature=None,  # 未显式提供时不发送 temperature 参数
    top_p=None,       # 未显式提供时不发送 top_p 参数
    repetition_penalty=1.05,
    max_tokens=32768,  # 提高到32k，支持复杂任务（29步方法论+伪代码约需20k tokens）
    mode=IMAGE_MODE,
    post_verification_func=None,  # 签名: (json_obj, **kwargs) -> (bool, result, error_msg)
    kwargs=None,
    max_web_retries=10,       # 重试上限。达到即 raise，调用方须记录错误并跳过该 case
    max_parse_retries=5,      # 解析失败重试上限（带error hint）
    enable_error_hint=True,   # 是否在重试时加入错误提示
    response_format=None,     # 可选，如 {"type": "json_object"} 强制JSON输出
    interaction_logger=None,  # 交互记录器（可选）
    logger_stage="",          # 记录器阶段标识
    logger_round_info=None,   # 记录器轮次信息
    endpoint_path="chat/completions",
):
    """
    增强版LLM调用器，支持：
    1. 网络级错误自动重试
    2. 解析/验证失败时带错误提示重试

    Args:
        post_verification_func: 验证函数，签名为 (json_obj, **kwargs) -> (bool, result, error_msg)
            - bool: 是否成功
            - result: 成功时为解析结果，失败时可为None
            - error_msg: 失败时的错误信息，成功时可为None或""
        interaction_logger: 交互记录器（可选）
        logger_stage: 记录器阶段标识（如 "gap_analysis"）
        logger_round_info: 记录器轮次信息（如 {"mini_round": 1, "retry": 0}）

    Returns:
        成功时返回 result（post_verification_func 的第二个返回值）
    """
    kwargs = kwargs or {}
    # 调用点可能显式传 engine=None（覆盖默认值）→ 回退到 config.ENGINE。
    # engine 用于查找端点；请求模型名优先使用注册项的 model 字段。
    if not engine:
        engine = ENGINE
    model_name = resolve_model_name(engine)
    if temperature is not None:
        temperature = get_safe_temperature(temperature, model_name)
    base_url, api_key = _pick_endpoint(engine)

    try_time = 0
    parse_retry_count = 0
    parse_fail_total = 0
    max_parse_fail_total = max(max_web_retries, 20)
    current_prompt = prompt
    last_error_msg = None
    last_response_snippet = None

    # 网络/服务端错误（5xx、429、SSL、超时、连接）最多重试 max_web_retries 次。
    # 达到上限仍失败 → raise，调用方须记录错误并跳过该 case，绝不用残缺信息打分。
    # 只有服务端明确安全拒绝（401/403/451）或客户端错误（4xx）才立即永久放弃。
    # parse 失败（拿到 200 但内容坏）有独立总上限。
    while try_time < max_web_retries:
        try:
            try_time += 1

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}"
            }

            # ========== 构建payload ==========
            messages = []
            messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": current_prompt},
                ],
            })

            payload = {
                "model": model_name,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            if temperature is not None:
                payload["temperature"] = temperature
            if top_p is not None:
                payload["top_p"] = top_p
            if response_format is not None:
                payload["response_format"] = response_format

            # ========== 发送请求 ==========
            # dump payload 结构（图片截断，只看 messages 角色和文本前200字符）
            _debug_msgs = []
            for m in payload["messages"]:
                _dm = {"role": m["role"]}
                if isinstance(m["content"], str):
                    _dm["content"] = m["content"][:200] + "..." if len(m["content"]) > 200 else m["content"]
                elif isinstance(m["content"], list):
                    _dm["content"] = []
                    for part in m["content"]:
                        if part.get("type") == "text":
                            txt = part["text"]
                            _dm["content"].append({"type": "text", "text": txt[:200] + "..." if len(txt) > 200 else txt})
                        elif part.get("type") == "image_url":
                            _dm["content"].append({"type": "image_url", "url": "...(truncated)"})
                _debug_msgs.append(_dm)
            logging.debug(f"[PAYLOAD] model={payload['model']}, messages_structure={json.dumps(_debug_msgs, ensure_ascii=False, indent=2)}")

            response = requests.post(
                _join_endpoint(base_url, endpoint_path, "chat/completions"),
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            logging.debug(pprint.pformat(response, width=100))
            logging.debug(pprint.pformat(response.text, width=100))

            response = response.json()
            logging.debug(pprint.pformat(response, width=100))

            # if response.get("model") != engine:
            #     continue

            content = response.get("choices", [])[0].get("message", {}).get("content", "")
            logging.debug(pprint.pformat(content, width=100))

            # ========== 解析JSON ==========
            # 直接用 _safe_json_loads 处理，它会自动提取 JSON 代码块
            content_obj = _safe_json_loads(content)
            logging.debug(json.dumps(content_obj, indent=4, ensure_ascii=False))

            # ========== 调用验证函数（新的三返回值格式）==========
            if post_verification_func is not None:
                success, result, error_msg = post_verification_func(json_obj=content_obj, **kwargs)

                if success:
                    logging.debug(f"call fun {print_func_location(post_verification_func)}: successful!")
                    logging.debug(f"try_time={try_time}, parse_retry_count={parse_retry_count}")

                    # 记录成功的交互
                    if interaction_logger is not None and interaction_logger.is_enabled():
                        round_info = logger_round_info or {}
                        round_info["retry"] = try_time - 1  # 记录重试次数（从0开始）
                        # 判断是 MLLM 还是 LLM
                        if 'image_paths' in locals() and image_paths:
                            interaction_logger.log_mllm_call(
                                stage=logger_stage,
                                prompt=prompt,
                                image_paths=image_paths if isinstance(image_paths, list) else [image_paths],
                                raw_response=content,
                                parsed_result=result,
                                round_info=round_info,
                                engine=engine,
                                success=True,
                            )
                        else:
                            interaction_logger.log_llm_call(
                                stage=logger_stage,
                                prompt=prompt,
                                raw_response=content,
                                parsed_result=result,
                                round_info=round_info,
                                engine=engine,
                                success=True,
                            )

                    return result  # 成功，返回解析结果

                else:
                    # 解析/验证失败
                    logging.warning(f"Verification failed: {error_msg}")
                    last_error_msg = error_msg
                    last_response_snippet = (content or "")[:500]
                    parse_retry_count += 1
                    parse_fail_total += 1

                    # Parse 失败 = 成功拿到 200 响应但内容无法解析（模型输出质量
                    # 问题，非 API 抖动）。这类有总上限，避免模型持续吐坏内容时死循环。
                    if parse_fail_total > max_parse_fail_total:
                        logging.error(f"Total parse failures ({parse_fail_total}) exceeded cap")
                        raise RuntimeError(
                            f"Max total parse failures ({max_parse_fail_total}) exceeded. "
                            f"Last error: {last_error_msg}"
                        )

                    if enable_error_hint and parse_retry_count <= max_parse_retries:
                        # 构造带错误提示的新prompt
                        current_prompt = _build_error_hint_prompt(
                            original_prompt=prompt,
                            last_response=last_response_snippet,
                            error_msg=last_error_msg,
                            retry_count=parse_retry_count
                        )
                        logging.info(f"Parse retry {parse_retry_count}/{max_parse_retries} with error hint")
                        continue
                    elif parse_retry_count > max_parse_retries:
                        logging.error(f"Max parse retries ({max_parse_retries}) exceeded")
                        # 重置为原prompt，并重置parse计数器，让下一轮web retry重新获得parse retry机会
                        current_prompt = prompt
                        parse_retry_count = 0
                        continue
            else:
                # 无验证函数，直接返回
                logging.debug(f"try_time={try_time}")
                return content_obj

        # ========== 网络/解析异常处理（保持不变）==========
        except KeyError as e:
            logging.error(f"KeyError: {e}, model={engine}")
            _log_api_error(engine, base_url, "KeyError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except json.decoder.JSONDecodeError as e:
            logging.error(f"json.decoder.JSONDecodeError: {e}")
            _log_api_error(engine, base_url, "JSONDecodeError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            last_error_msg = f"JSON解析失败: {e}"
            parse_retry_count += 1
            if enable_error_hint and parse_retry_count <= max_parse_retries:
                current_prompt = _build_error_hint_prompt(
                    original_prompt=prompt,
                    last_response=content[:500] if 'content' in dir() else "",
                    error_msg=last_error_msg,
                    retry_count=parse_retry_count
                )
            time.sleep(3 + try_time)

        except IndexError as e:
            logging.error(f"IndexError: {e}")
            _log_api_error(engine, base_url, "IndexError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except ConnectionResetError as e:
            logging.error(f"ConnectionResetError: {e}")
            _log_api_error(engine, base_url, "ConnectionResetError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.ProxyError as e:
            logging.error(f"requests.exceptions.ProxyError: {e}")
            _log_api_error(engine, base_url, "ProxyError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.SSLError as e:
            logging.error(f"requests.exceptions.SSLError: {e}")
            _log_api_error(engine, base_url, "SSLError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.ChunkedEncodingError as e:
            logging.error(f"requests.exceptions.ChunkedEncodingError: {e}")
            _log_api_error(engine, base_url, "ChunkedEncodingError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            last_error_msg = f"ChunkedEncodingError: {e}"
            wait_time = min(2 * try_time, 30)
            logging.info(f"Incomplete response, retry {try_time}/{max_web_retries} after {wait_time}s")
            time.sleep(wait_time)

        except requests.exceptions.ConnectionError as e:
            logging.error(f"requests.exceptions.ConnectionError: {e}")
            _log_api_error(engine, base_url, "ConnectionError", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.Timeout as e:
            logging.error(f"requests.exceptions.Timeout: {e}")
            _log_api_error(engine, base_url, "Timeout", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time})
            time.sleep(2)

        except requests.exceptions.HTTPError as e:
            # ⭐ NEW: Handle HTTP errors (4xx, 5xx)
            status_code = e.response.status_code if e.response is not None else None

            # If status_code is None, try to extract from error message
            if status_code is None:
                import re
                match = re.search(r'(\d{3})\s+', str(e))
                if match:
                    status_code = int(match.group(1))

            # ⭐ 关键：记录服务端返回的完整 body。requests 的 str(e) 只有通用
            # "503 Server Error"，真正原因（如 "分组 X 下模型 Y 无可用渠道"）藏在
            # response body 里。不打出来就永远只能看到 "503"，无法区分配置错误 vs 真抖动。
            resp_body = ""
            try:
                if e.response is not None:
                    resp_body = e.response.text[:800]
            except Exception as ex:
                logging.warning(f"Failed to read HTTP response body: {ex}")
                resp_body = "<failed to read response body>"

            logging.error(f"requests.exceptions.HTTPError: {status_code} {e} | key=...{(api_key or '')[-8:]} model={engine} | body={resp_body}")
            _log_api_error(engine, base_url, f"HTTPError_{status_code}", str(e), prompt[:200], {"stage": logger_stage, "retry": try_time, "resp_body": resp_body, "key_tail": (api_key or "")[-8:]})
            last_error_msg = f"HTTPError: {status_code} {e} | body={resp_body}"

            # 安全相关错误：不重试
            if status_code in [401, 403, 451]:
                logging.error(f"Security/Auth error {status_code}, not retrying")
                raise RuntimeError(f"API security error {status_code}: {e} | body={resp_body}")

            # 客户端错误（除了429 rate limit）：不重试
            if status_code and 400 <= status_code < 500 and status_code != 429:
                logging.error(f"Client error {status_code}, not retrying")
                raise RuntimeError(f"API client error {status_code}: {e} | body={resp_body}")

            # 配置错误伪装成 5xx：服务端返回 5xx 但 body 表明是"无可用渠道/模型不可用"
            # 这类靠重试永远好不了（key 与模型分组不匹配），必须停下报错，不能无脑重试。
            cfg_err_markers = ["无可用渠道", "distributor", "无可用", "not available", "no available channel"]
            if resp_body and any(m in resp_body for m in cfg_err_markers):
                logging.error(f"Config error disguised as {status_code} (model/channel unavailable), NOT retrying: {resp_body}")
                raise RuntimeError(
                    f"API config error {status_code}: model '{engine}' has no available channel "
                    f"for key ...{(api_key or '')[-8:]}. body={resp_body}"
                )

            # 服务端错误 (5xx) 或 429 rate limit：有限重试（最多 max_web_retries 次），
            # 指数退避封顶 60s。重试用尽后循环结束 → raise，调用方记录 error 并跳过该 case，
            # 绝不无限重试、绝不用残缺信息打分。
            if status_code and (status_code >= 500 or status_code == 429):
                wait_time = min(5 + try_time * 2, 60)
                logging.info(f"Server error {status_code}, retry {try_time}/{max_web_retries} after {wait_time}s")
                time.sleep(wait_time)
            else:
                # 未知状态码或无法提取，保守重试
                logging.info(f"Unknown HTTP error, retry {try_time}/{max_web_retries} after 3s")
                time.sleep(3)

        except json.JSONDecodeError as e:
            logging.error(f"json.JSONDecodeError: {e}")
            time.sleep(2)

        except AssertionError as e:
            logging.error(f"AssertionError: {e}")
            time.sleep(2)

        except Exception as e:
            # 捕获所有其他未预期的异常（如 AttributeError, TypeError 等）
            logging.error(f"Unexpected error in post_verification_func or other processing: {type(e).__name__}: {e}")
            import traceback
            logging.error(traceback.format_exc())
            last_error_msg = f"{type(e).__name__}: {e}"
            time.sleep(2)

    # 超过最大重试次数
    raise RuntimeError(f"Max web retries ({max_web_retries}) exceeded. Last error: {last_error_msg}")


def _build_error_hint_prompt(original_prompt: str, last_response: str, error_msg: str, retry_count: int) -> str:
    """构造带错误提示的重试prompt"""
    # 如果上次回复是 Claude 的拒绝声明，不要引用回去（会加剧拒绝）
    refusal_keywords = ["I am Claude", "I'm Claude", "I need to clarify", "I appreciate you sharing", "AI assistant", "Anthropic"]
    is_refusal = any(kw in last_response for kw in refusal_keywords)

    if is_refusal:
        hint = f"""
上一次输出未能生成有效的 JSON，请重新生成。

错误信息：{error_msg}

请直接输出 ```json``` 代码块，不要输出其他内容。

================================================================================
{original_prompt}
"""
    else:
        hint = f"""
上一次输出格式有误（第{retry_count}次重试），无法正确解析。

错误信息：{error_msg}

上次输出片段：
```
{last_response}
```

请修正后重新输出，确保格式正确。

================================================================================
{original_prompt}
"""
    return hint


def _safe_json_loads(text: str) -> Optional[Any]:
    """
    安全解析JSON，处理各种常见格式问题

    支持：
    - 纯JSON
    - ```json ... ``` 包裹的JSON
    - ``` ... ``` 包裹的JSON
    - 思考过程 + JSON（提取最后一个JSON块）
    - 尾部多余逗号
    """
    if not text:
        return None

    text = text.strip()

    # 先把 <think>...</think> 前缀剥掉 —— 推理模型的输出常以此开头。
    # 必须在后面几条策略之前做，否则策略3/4 会把 think 块里的 { 当成根 JSON。
    text = re.sub(r'^<think>[\s\S]*?</think>\s*', '', text, flags=re.IGNORECASE).strip()

    # 策略1: 提取 ```json ... ``` 块（优先）
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', text)
    if json_match:
        text = json_match.group(1)
    # 策略2: 提取 ``` ... ``` 块
    elif text.startswith("```"):
        text = re.sub(r'^```\w*\n?', '', text)
        text = re.sub(r'\n?```$', '', text)
    # 策略3: 如果文本以 { 或 [ 开头，直接尝试解析
    elif text.startswith('{') or text.startswith('['):
        # 直接尝试解析，不做额外处理
        pass
    # 策略4: 如果有前导文字，找第一个完整的根级 JSON 块（用 find 不用 rfind ——
    # rfind 会找到嵌套对象里最后一个 {，截出来的是子对象而不是根对象）。
    else:
        first_json_start = text.find('{')
        if first_json_start == -1:
            first_json_start = text.find('[')
        if first_json_start != -1:
            open_ch = text[first_json_start]
            close_ch = '}' if open_ch == '{' else ']'
            bracket_count = 0
            json_end = -1
            for i in range(first_json_start, len(text)):
                if text[i] == open_ch:
                    bracket_count += 1
                elif text[i] == close_ch:
                    bracket_count -= 1
                    if bracket_count == 0:
                        json_end = i + 1
                        break
            if json_end != -1:
                text = text[first_json_start:json_end]

    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试修复常见问题：尾部多余逗号
        try:
            text = re.sub(r',\s*}', '}', text)
            text = re.sub(r',\s*]', ']', text)
            return json.loads(text)
        except:
            logging.error(f"JSON解析失败: {text[:200]}...")
            return None
