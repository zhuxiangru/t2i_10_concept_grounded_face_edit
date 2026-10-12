# encoding=utf-8
"""批处理执行器：并发调用 + 断点续跑 + 校验失败降级。

断点续跑和原子去重的骨架照搬 01_filter 的
`src/s03_llm_filter/hc_filter.py`（load_done_uids / compact_output_file），
那套在几十万条的跑批上验证过。

降级：一批 20 条校验不过 -> 拆成两个 10 条 -> 还不过就退化成单条。
llm_client 内部已有带错误提示的重试，降级是它耗尽之后的兜底。
"""

import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .llm_client.llm_client import call_llm_refine
from . import prompt as prompt_mod
from . import validators

_write_lock = threading.Lock()


# ------------------------------------------------------------------ 断点续跑

def load_done_keys(output_path):
    """已成功标注的指令文本集合。带 _error 的不算完成，下次会重跑。"""
    done = set()
    if not os.path.exists(output_path):
        return done
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("_error"):
                continue
            key = rec.get("instruction")
            if key:
                done.add(key)
    return done


def compact_output_file(output_path):
    """按指令文本合并重复行 —— **不删任何记录**。

    追加写会让同一条指令在文件里留下多行（旧标注 + 新结果）。这里把它们合成
    一行：优先留成功的，都成功则留最后写入的那条。所以唯一指令数不变，只是行数
    收敛回去。

    .tmp + 原子 rename。返回 (kept, merged)：
      kept   —— 收敛后的记录数（= 唯一指令数）
      merged —— 被合并掉的重复行数。注意这不是「丢掉的数据」，每个 instruction
                都还在，只是从多行变一行。
    """
    if not os.path.exists(output_path):
        return 0, 0

    by_key = {}
    n_in = 0
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_in += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = rec.get("instruction")
            if key:
                # 如果已有记录，优先保留成功的（没有 _error 的）
                existing = by_key.get(key)
                if existing is None:
                    by_key[key] = rec
                elif existing.get("_error") and not rec.get("_error"):
                    # 用新的成功记录替换旧的错误记录
                    by_key[key] = rec
                elif not existing.get("_error") and not rec.get("_error"):
                    # 都是成功的，保留最后一条
                    by_key[key] = rec
                # 如果新记录是错误但旧记录是成功，保持旧记录（不更新）

    if n_in == len(by_key):
        return n_in, 0

    tmp = output_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in by_key.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(tmp, output_path)
    return len(by_key), n_in - len(by_key)


# ------------------------------------------------------------------ 单批调用

def label_batch(instructions, engine, max_web_retries=6, max_parse_retries=4):
    """标注一批指令。返回 list[dict]（与输入等长），失败抛异常。

    **不要传 response_format={"type": "json_object"}** —— 那个模式要求顶层是对象，
    而这里要的是数组。实测 gpt-5.4 在该模式下会把整个数组塌成第一个对象，
    校验必然失败并一路降级到单条。去掉后正常返回数组。
    """
    text = prompt_mod.build_batch_prompt(instructions)
    return call_llm_refine(
        prompt=text,
        engine=engine,
        temperature=0.0,
        post_verification_func=validators.make_verifier(len(instructions)),
        max_web_retries=max_web_retries,
        max_parse_retries=max_parse_retries,
    )


def label_batch_with_fallback(instructions, engine, stats=None):
    """带降级的批标注：20 -> 10 -> 单条。

    Returns:
        list[dict]，与 instructions 等长。某条彻底失败时该位置是
        {"_error": "..."}，不会中断整批。
    """
    stats = stats if stats is not None else {}

    try:
        results = label_batch(instructions, engine)
        stats["batches_ok"] = stats.get("batches_ok", 0) + 1
        return results
    except Exception as e:
        if len(instructions) == 1:
            stats["singles_failed"] = stats.get("singles_failed", 0) + 1
            # 带上调用栈。API 错误看 message 就够，但自己代码的 bug
            # （prompt 构造 / validators 里的 KeyError、TypeError）会被降级
            # 机制吞成一堆一模一样的 _error，光看类型名分不出出错位置。
            return [{
                "_error": "{0}: {1}".format(type(e).__name__, e),
                "_traceback": traceback.format_exc()[-2000:],
            }]
        stats["downgraded"] = stats.get("downgraded", 0) + 1

    # 对半拆
    mid = len(instructions) // 2
    left = label_batch_with_fallback(instructions[:mid], engine, stats)
    right = label_batch_with_fallback(instructions[mid:], engine, stats)
    return left + right


# ------------------------------------------------------------------ 主流程

def run(
    items,
    output_path,
    engine,
    batch_size=20,
    concurrency=8,
    progress_every=20,
    log=None,
):
    """items: list[dict]，每个至少含 'instruction'。

    输出每行一条：原 item 字段 + 'label'（成功）或 '_error'（失败）。
    """
    def _log(msg):
        if log:
            log(msg)
        else:
            print(msg, flush=True)

    batches = [
        items[i:i + batch_size] for i in range(0, len(items), batch_size)
    ]
    _log("待标注 {0:,} 条，分 {1:,} 批（每批 {2}），并发 {3}".format(
        len(items), len(batches), batch_size, concurrency))

    stats = {"ok": 0, "err": 0}
    t0 = time.time()

    def _work(batch):
        texts = [it["instruction"] for it in batch]
        results = label_batch_with_fallback(texts, engine, stats)
        out = []
        for item, res in zip(batch, results):
            rec = dict(item)
            if isinstance(res, dict) and res.get("_error"):
                rec["_error"] = res["_error"]
            else:
                res = dict(res)
                res.pop("index", None)     # index 只在批内有意义
                rec["label"] = res
            out.append(rec)
        return out

    with open(output_path, "a", encoding="utf-8") as fout, \
            ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(_work, b): b for b in batches}
        n_done = 0
        for fut in as_completed(futures):
            n_done += 1
            try:
                records = fut.result()
            except Exception as e:
                # _work 本身抛异常（label_batch_with_fallback 已兜住单条失败，
                # 走到这里的是 zip/dict 之类的代码 bug）。不能只打日志就 continue ——
                # 那样这批既不在输出里、也不在 done 集合里，重跑才会发现。
                # 写成 _error 行，下次启动 compact + load_done_keys 会自动重试。
                tb = traceback.format_exc()[-2000:]
                _log("[ERROR] batch failed entirely: {0}: {1}".format(
                    type(e).__name__, e))
                records = [
                    dict(it,
                         _error="batch_failed: {0}: {1}".format(type(e).__name__, e),
                         _traceback=tb)
                    for it in futures[fut]
                ]

            with _write_lock:
                for rec in records:
                    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    if rec.get("_error"):
                        stats["err"] += 1
                    else:
                        stats["ok"] += 1
                fout.flush()

            if progress_every and n_done % progress_every == 0:
                elapsed = time.time() - t0
                rate = (stats["ok"] + stats["err"]) / elapsed if elapsed else 0
                _log(
                    "批 {0:,}/{1:,} | ok={2:,} err={3:,} | 降级 {4} | "
                    "{5:.1f} 条/秒".format(
                        n_done, len(batches), stats["ok"], stats["err"],
                        stats.get("downgraded", 0), rate)
                )

    stats["elapsed_s"] = round(time.time() - t0, 1)
    return stats
