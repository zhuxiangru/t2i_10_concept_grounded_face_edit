# encoding=utf-8

# source
# https://blog.csdn.net/sherlockMa/article/details/143433080

import requests
import json
from PIL import Image
import base64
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
from .model_registry import resolve_endpoint


# ---- Models that reject the `top_p` sampling param ----
# 某些模型 (gpt-5.6-sol 系列) 对 top_p 返回
# "Unsupported parameter: 'top_p' is not supported with this model" (伪装成 429),
# 导致 client 反复重试硬撞、拖慢单 case (曾见 402s 异常值)。
# 对这些模型直接从 payload 里省掉 top_p。用子串匹配以覆盖 -xhigh/-max 等变体。
_TOP_P_UNSUPPORTED_SUBSTR = ("sol",)


def _supports_top_p(engine):
    e = (engine or "").lower()
    return not any(s in e for s in _TOP_P_UNSUPPORTED_SUBSTR)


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
    except Exception:
        pass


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


def call_mllm_refine(
    prompt,
    image_paths,
    engine=ENGINE,
    temperature=0.3,      # 适中温度，平衡确定性和创造性 temperature=0.3 — 适合提议、分解类任务
    top_p=0.95,           # 提高 top_p，保留更多可能性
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

    Returns:
        成功时返回 result（post_verification_func 的第二个返回值）
    """
    kwargs = kwargs or {}
    # 调用点可能显式传 engine=None（覆盖默认值）→ 回退到 config.ENGINE。
    # 统一在此规范化，确保 _pick_endpoint 与 payload 的 "model" 字段用同一个非空值。
    if not engine:
        engine = ENGINE
    temperature = get_safe_temperature(temperature, engine)

    try_time = 0
    parse_retry_count = 0
    parse_fail_total = 0
    max_parse_fail_total = max(max_web_retries, 20)
    current_prompt = prompt
    last_error_msg = None
    last_response_snippet = None
    # 首轮保持调用方设定（Detector 故意不加 json_object，好让模型先 CoT 再吐
    # ```json```，CoT 是质量杠杆）。只有当模型**整段没吐 JSON**时才升级成强制
    # json_object——拿格式确定性换掉那一轮的 CoT，只在已经失败的轮次上付代价。
    effective_response_format = response_format

    # 网络/服务端错误（5xx、429、SSL、超时、连接）最多重试 max_web_retries 次。
    # 达到上限仍失败 → raise，调用方须记录错误并跳过该 case，绝不用残缺信息打分。
    # 只有服务端明确安全拒绝（401/403/451）或客户端错误（4xx）才立即永久放弃。
    # parse 失败（拿到 200 但内容坏）有独立总上限。
    while try_time < max_web_retries:
        try:
            try_time += 1
            base_url, api_key = _pick_endpoint(engine)

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}"
            }

            # ========== 图像处理（保持不变）==========
            if type(image_paths) == str:
                image_paths = [image_paths]

            image_urls = []
            if mode == "local":
                for image_path in image_paths:
                    base64_image = encode_image(image_path)
                    image_url = f"data:image/jpeg;base64,{base64_image}"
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
                "model": engine,
                "messages": messages,
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
            }
            if effective_response_format is not None:
                payload["response_format"] = effective_response_format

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
                base_url + "/chat/completions",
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
            _finish = (response.get("choices") or [{}])[0].get("finish_reason")
            _usage = response.get("usage") or {}
            # finish_reason/usage 以前一处都没记，导致"模型没吐 JSON"和"被 max_tokens
            # 截断"在日志里长得一模一样，只能靠猜。现在一行就能分辨。
            if _finish not in (None, "stop"):
                logging.warning(
                    f"[FINISH] finish_reason={_finish} completion_tokens="
                    f"{_usage.get('completion_tokens')} max_tokens={max_tokens} content_len={len(content or '')}"
                )
            else:
                logging.debug(
                    f"[FINISH] finish_reason={_finish} completion_tokens="
                    f"{_usage.get('completion_tokens')} content_len={len(content or '')}"
                )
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
                    logging.info(f"try_time={try_time}, parse_retry_count={parse_retry_count}")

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

                    # 模型整段没吐 JSON（纯思考叙述 / 裸值）→ 下一轮强制 json_object。
                    # 只在这种"再讲道理也没用"的情况下升级，正常的字段级错误仍走
                    # 允许 CoT 的原路径。
                    if "{" not in (content or "") and effective_response_format is None:
                        effective_response_format = {"type": "json_object"}
                        logging.warning(
                            "[ESCALATE] 上轮无任何 JSON，下一轮改用 response_format=json_object"
                        )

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
                        effective_response_format = response_format  # 新一轮重新给 CoT 机会
                        continue
            else:
                # 无验证函数，直接返回
                logging.info(f"try_time={try_time}")
                return content_obj

        # ========== 网络/解析异常处理（保持不变）==========
        except KeyError as e:
            logging.error(f"KeyError: {e}, api_key={api_key}")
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
            status_code = e.response.status_code if e.response else None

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
            except Exception:
                pass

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


def call_llm_refine(
    prompt,
    engine=ENGINE,
    temperature=0.0,  # greedy decoding：适合验证、分类等需要确定性输出的任务（Qwen 系列由 get_safe_temperature 自动修正）
    top_p=0.95,       # 提高 top_p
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
    # 统一在此规范化，确保 _pick_endpoint 与 payload 的 "model" 字段用同一个非空值。
    if not engine:
        engine = ENGINE
    temperature = get_safe_temperature(temperature, engine)

    try_time = 0
    parse_retry_count = 0
    parse_fail_total = 0
    max_parse_fail_total = max(max_web_retries, 20)
    current_prompt = prompt
    last_error_msg = None
    last_response_snippet = None
    # 首轮保持调用方设定（Detector 故意不加 json_object，好让模型先 CoT 再吐
    # ```json```，CoT 是质量杠杆）。只有当模型**整段没吐 JSON**时才升级成强制
    # json_object——拿格式确定性换掉那一轮的 CoT，只在已经失败的轮次上付代价。
    effective_response_format = response_format

    # 网络/服务端错误（5xx、429、SSL、超时、连接）最多重试 max_web_retries 次。
    # 达到上限仍失败 → raise，调用方须记录错误并跳过该 case，绝不用残缺信息打分。
    # 只有服务端明确安全拒绝（401/403/451）或客户端错误（4xx）才立即永久放弃。
    # parse 失败（拿到 200 但内容坏）有独立总上限。
    while try_time < max_web_retries:
        try:
            try_time += 1
            base_url, api_key = _pick_endpoint(engine)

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
                "model": engine,
                "messages": messages,
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
            }
            if effective_response_format is not None:
                payload["response_format"] = effective_response_format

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
                base_url + "/chat/completions",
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
            _finish = (response.get("choices") or [{}])[0].get("finish_reason")
            _usage = response.get("usage") or {}
            # finish_reason/usage 以前一处都没记，导致"模型没吐 JSON"和"被 max_tokens
            # 截断"在日志里长得一模一样，只能靠猜。现在一行就能分辨。
            if _finish not in (None, "stop"):
                logging.warning(
                    f"[FINISH] finish_reason={_finish} completion_tokens="
                    f"{_usage.get('completion_tokens')} max_tokens={max_tokens} content_len={len(content or '')}"
                )
            else:
                logging.debug(
                    f"[FINISH] finish_reason={_finish} completion_tokens="
                    f"{_usage.get('completion_tokens')} content_len={len(content or '')}"
                )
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
                    logging.info(f"try_time={try_time}, parse_retry_count={parse_retry_count}")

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

                    # 模型整段没吐 JSON（纯思考叙述 / 裸值）→ 下一轮强制 json_object。
                    # 只在这种"再讲道理也没用"的情况下升级，正常的字段级错误仍走
                    # 允许 CoT 的原路径。
                    if "{" not in (content or "") and effective_response_format is None:
                        effective_response_format = {"type": "json_object"}
                        logging.warning(
                            "[ESCALATE] 上轮无任何 JSON，下一轮改用 response_format=json_object"
                        )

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
                        effective_response_format = response_format  # 新一轮重新给 CoT 机会
                        continue
            else:
                # 无验证函数，直接返回
                logging.info(f"try_time={try_time}")
                return content_obj

        # ========== 网络/解析异常处理（保持不变）==========
        except KeyError as e:
            logging.error(f"KeyError: {e}, api_key={api_key}")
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
            status_code = e.response.status_code if e.response else None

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
            except Exception:
                pass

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

    # 上次压根没吐 JSON（纯思考叙述 / 裸值如 "authorized"）。
    # 这种情况**不能**把原文贴回去当"上次输出片段"——那等于示范给模型看，
    # 它会接着写散文。只给一条硬指令。
    no_json_at_all = "{" not in (last_response or "")

    if is_refusal or no_json_at_all:
        hint = f"""
上一次输出未能生成有效的 JSON，请重新生成。

错误信息：{error_msg}

严格要求：
- 直接输出 ```json``` 代码块，块内是完整 JSON 对象。
- 不要输出任何思考过程、前言、说明或旁白。
- 不要只输出单个字段值，必须是完整对象。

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

请修正后重新输出。注意：**保留上次已经正确的字段**，只补齐/修正报错提到的部分，
不要为了补一个字段而删掉另一个。必须一次性输出包含全部必填字段的完整 JSON 对象。

================================================================================
{original_prompt}
"""
    return hint



def _extract_balanced(text: str, start: int) -> Optional[str]:
    """从 text[start] 处的 { 或 [ 开始，抠出平衡的 JSON 片段。

    字符串字面量内的括号和转义都会被正确跳过，所以
    `{"note": "he said {hi}"}` 不会被截断。
    """
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_str = False
    escaped = False

    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def _best_json_in(text: str) -> Optional[Any]:
    """在含杂质的文本里找出最可能是"正式答案"的 JSON。

    对每个 { / [ 起点做平衡提取并尝试解析，取**解析成功且跨度最长**的那个。
    取最长而不是取第一个/最后一个，是为了同时挡住两类脏数据：
      - 前面的思考过程里出现零散的 { （取最长 → 不会被它劫持）
      - 后面被中转站追加的哨兵尾巴，如 <CPA_DONE>（平衡提取天然丢弃）

    2026-08-25 实测：中转站在不带 response_format 时会追加 `<CPA_DONE>`，
    旧策略3「以 { 开头就原样 json.loads」必然报错，只有模型恰好用 ```json```
    围栏时才侥幸躲过。那批时好时坏的 "JSON解析失败: {" 就是这么来的。
    """
    best = None
    best_len = -1
    for i, ch in enumerate(text):
        if ch not in "{[":
            continue
        frag = _extract_balanced(text, i)
        if not frag or len(frag) <= best_len:
            continue
        try:
            parsed = json.loads(frag)
        except json.JSONDecodeError:
            # 尾逗号是最常见的坏法，单独救一次
            try:
                parsed = json.loads(re.sub(r',\s*([}\]])', r'\1', frag))
            except json.JSONDecodeError:
                continue
        best = parsed
        best_len = len(frag)
    return best


def _safe_json_loads(text: str) -> Optional[Any]:
    """
    安全解析JSON，处理各种常见格式问题

    支持：
    - 纯JSON
    - ```json ... ``` 包裹的JSON
    - ``` ... ``` 包裹的JSON
    - 思考过程 + JSON（提取跨度最长的 JSON 块）
    - 正文后的哨兵/尾巴（如中转站追加的 <CPA_DONE>）
    - 尾部多余逗号
    """
    if not text:
        return None

    text = text.strip()

    # 策略1: 提取 ```json ... ``` 块（优先）
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', text)
    if json_match:
        text = json_match.group(1)
    # 策略2: 提取 ``` ... ``` 块
    elif text.startswith("```"):
        text = re.sub(r'^```\w*\n?', '', text)
        text = re.sub(r'\n?```$', '', text)

    text = text.strip()

    # 快速路径：完全干净的 JSON
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 慢速路径：容忍前后杂质
    result = _best_json_in(text)
    if result is not None:
        return result

    logging.error(f"JSON解析失败: {text[:200]}...")
    return None




