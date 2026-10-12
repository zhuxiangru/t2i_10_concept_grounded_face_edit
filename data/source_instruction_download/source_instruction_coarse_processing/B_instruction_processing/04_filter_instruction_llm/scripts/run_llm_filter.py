#!/usr/bin/env python3
# encoding=utf-8
"""Phase 04: LLM 二筛 + taxonomy v2 回标 —— 唯一 CLI 入口。

输入 : extract_unique.py 产出的 unique_instructions.jsonl
输出 : llm_labeled.jsonl，每行 = 原字段 + label（成功）或 _error（失败）

用法：
    # 验证轮（1000 条，兼做模型对拍）
    python3 run_llm_filter.py --limit 1000 --engine gemini-3.5-flash-lite \
        --output ../outputs/_val_gemini.jsonl

    # 全量标注
    nohup python3 run_llm_filter.py --engine <选定> \
        --output ../outputs/llm_labeled.jsonl > ../outputs/run.log 2>&1 &

    # 重标 non_human 编辑（使用过滤器）
    python3 run_llm_filter.py --filter needs_relabel \
        --input ../outputs/llm_labeled.jsonl \
        --output ../outputs/llm_labeled_new.jsonl \
        --engine gemini-3.5-flash-lite

断点续跑：重跑同一条命令，已标注好的指令自动跳过。
"""

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
sys.path.insert(0, str(MODULE_ROOT))

from src import runner, taxonomy  # noqa: E402
from src.label_cache import LabelCache, prompt_fingerprint  # noqa: E402

logging.basicConfig(
    level=logging.WARNING,   # 压掉 llm_client 的 INFO 噪音
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)

DEFAULT_CACHE = str(MODULE_ROOT / "outputs/_cache/labels.db")

# 2026-08-17 那批存量标注的 engine 值。首轮全量 gemini-3.5-flash-lite，
# gemini-3.6-flash 只用于 non_human 重标补漏，逐条区分不出来，所以两个名字都写上。
LEGACY_ENGINE = "gemini-3.5-flash-lite + gemini-3.6-flash"


# ============================================================================
# 内置过滤函数
# ============================================================================

def needs_relabel(rec):
    """判断是否需要重标：hc=true 且有 non_human 编辑，或 hc=true 但 edits 为空。"""
    if rec.get("_error"):
        return False
    label = rec.get("label") or {}
    if not label.get("is_human_centric"):
        return False
    edits = label.get("edits") or []
    if not edits:  # hc=true 但 edits 为空，需要重标
        return True
    return any(e.get("part") == "non_human" for e in edits)


# 可以在此添加更多过滤函数
BUILTIN_FILTERS = {
    "needs_relabel": needs_relabel,
}


def main():
    ap = argparse.ArgumentParser(description="Phase 04 LLM filter + taxonomy v2")
    # 输入输出一律显式给 —— 这两个路径决定读哪份、写哪份数据，给默认值等于
    # 允许「命令看着没错但打到了别的文件上」，几十万条跑完才发现。
    ap.add_argument("--input", required=True, help="输入 jsonl")
    ap.add_argument("--output", required=True, help="输出 jsonl（不可与 --input 相同）")
    # 默认用便宜的 3.5-flash-lite。3.6-flash 贵得多，只在少数条目反复过不去时
    # 手动指定着补漏，别让它成为默认值。
    ap.add_argument("--engine", default="gemini-3.5-flash-lite",
                    help="模型名（见 model_registry）。默认 gemini-3.5-flash-lite")
    ap.add_argument("--batch-size", type=int, default=20, help="每次调用几条指令")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 条（验证轮用）")
    ap.add_argument("--filter", choices=list(BUILTIN_FILTERS.keys()), default=None,
                    help="过滤器：needs_relabel=重标 non_human 编辑")
    ap.add_argument("--stats", default="", help="统计输出路径，默认 <output>.stats.json")
    ap.add_argument("--cache", default=DEFAULT_CACHE,
                    help="跨数据集共享的标注缓存 SQLite；传空字符串禁用")
    ap.add_argument("--cache-accept-engine", action="append", default=[],
                    help="额外接受哪个 engine 的存量标注（可多次给）。存量那 895,299 条的 "
                         "engine 是 {0!r}，要复用就照抄这个值。".format(LEGACY_ENGINE))
    ap.add_argument("--no-cache-write", action="store_true",
                    help="只查缓存不回写（验证轮用，免得把对拍结果污染进库）")
    args = ap.parse_args()

    # 同一个文件既读又写会把输入写脏，且没法回退。提前拦掉，别等跑完才发现。
    if Path(args.input).resolve() == Path(args.output).resolve():
        ap.error("--input 和 --output 不能是同一个文件：{0}".format(args.input))

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    filter_func = BUILTIN_FILTERS.get(args.filter) if args.filter else None
    done = set()

    if filter_func:
        # 重标模式：输出是「输入的修正版」，必须含全量记录，否则下游拿不到没被
        # 改动的那些。所以首跑先把输入整份复制过来当底本，之后一律从**输出**读
        # 待办 —— 输入全程只读，中断了也不会被写坏。
        #
        # 不用 load_done_keys 判续传：它只看有没有 _error，那批 hc=true 但
        # 编辑落在 non_human 的记录在它眼里是「已完成」，会被全部跳过。
        # needs_relabel 这类过滤器本身就是续传判据 —— 重标成功后记录不再命中，
        # 下次自然跳过。
        if not Path(args.output).exists():
            log.info("输出不存在，从输入复制底本：%s", args.input)
            shutil.copy(args.input, args.output)
        read_from = args.output
        log.info("使用过滤器 %s（从输出续跑）", args.filter)
    else:
        read_from = args.input

    # 启动时清理：按 instruction 去重（优先留成功的），修掉上次中断留下的残行。
    # 必须在复制底本之后 —— 否则首跑时输出还不存在，这一步是空转。
    kept, merged = runner.compact_output_file(args.output)
    if merged:
        log.info("接上次进度：%s 条记录，其中 %s 条已用新结果替换旧标注",
                 format(kept, ","), format(merged, ","))

    if not filter_func:
        done = runner.load_done_keys(args.output)
        log.info("已完成 %s 条", format(len(done), ","))

    items = []
    with open(read_from, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)

            # 应用过滤逻辑
            if filter_func:
                # 使用指定的过滤器
                if not filter_func(rec):
                    continue
            else:
                # 默认：跳过已完成的
                if args.limit and len(items) >= args.limit and not done:
                    break
                if rec.get("instruction") in done:
                    continue

            items.append(rec)
            if args.limit and len(items) >= args.limit:
                break

    if not items:
        log.info("没有待处理的条目。")
        return 0

    # ── 跨数据集缓存 ────────────────────────────────────────────────────────
    # 按叶子跑时去重只在叶子内部发生，同一句在 gie 和 imgedit 会各标一次。
    # 实测按叶子独立跑要 942,537 次调用，共享缓存后 895,299 次，省 47,238 次。
    # 先查缓存、只把 miss 送 LLM，标完写回 —— 新数据集接进来也天然只标新增部分。
    cache = None
    n_hit = 0
    if args.cache and not filter_func:
        fp = prompt_fingerprint()
        cache = LabelCache(args.cache, prompt_version=fp, engine=args.engine)
        keys = [r.get("instruction") for r in items if r.get("instruction")]
        hits = cache.get_many(keys, also_engines=args.cache_accept_engine)
        if hits:
            # 命中的直接落盘，不进 LLM 队列
            with open(args.output, "a", encoding="utf-8") as f:
                for rec in items:
                    label = hits.get(rec.get("instruction"))
                    if label is not None:
                        out = dict(rec)
                        out["label"] = label
                        out["_cached"] = True
                        f.write(json.dumps(out, ensure_ascii=False) + "\n")
            n_hit = len(hits)
            items = [r for r in items if r.get("instruction") not in hits]
        log.info("缓存 %s：命中 %s 条，待调用 %s 条（prompt_version=%s engine=%s%s）",
                 args.cache, format(n_hit, ","), format(len(items), ","), fp, args.engine,
                 " +存量 " + ",".join(args.cache_accept_engine)
                 if args.cache_accept_engine else "")

    if not items:
        log.info("全部命中缓存，无需调用 LLM。")
        if cache:
            cache.close()
        kept, _ = runner.compact_output_file(args.output)
        log.info("输出 %s 条记录", format(kept, ","))
        return 0

    log.info("待处理: %s 条 | 引擎 %s | 批 %d | 并发 %d",
             format(len(items), ","), args.engine, args.batch_size, args.concurrency)

    stats = runner.run(
        items,
        output_path=args.output,
        engine=args.engine,
        batch_size=args.batch_size,
        concurrency=args.concurrency,
        log=log.info,
    )

    # 新标出来的写回缓存，下一个叶子遇到同一句直接命中。
    if cache and not args.no_cache_write:
        rows = []
        with open(args.output, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get("_error") or rec.get("_cached"):
                    continue
                if rec.get("instruction") and rec.get("label"):
                    rows.append((rec["instruction"], rec["label"]))
        n_put = cache.put_many(rows)
        log.info("回写缓存 %s 条（库内共 %s 条）",
                 format(n_put, ","), format(cache.count(), ","))
    if cache:
        cache.close()

    # 跑批是追加写，重标模式下同一 instruction 会同时存在旧行（底本）和新行（结果）。
    # 收尾再 compact 一次，让输出落地就是干净的 —— 不能指望使用者记得「跑完再空跑
    # 一遍」，那种隐式约定迟早被漏掉，而下游 stats_by_source_group.py 是按行累加
    # 计数的，重复行会被算两遍。
    kept, merged = runner.compact_output_file(args.output)
    log.info("输出 %s 条记录（新结果已替换对应的旧标注 %s 条）",
             format(kept, ","), format(merged, ","))
    stats["final_records"] = kept

    stats["filter"] = args.filter
    stats["engine"] = args.engine
    stats["batch_size"] = args.batch_size
    stats["input"] = str(Path(args.input).resolve())
    stats["taxonomy_parts"] = list(taxonomy.PARTS)
    stats["cache_hits"] = n_hit
    stats["prompt_version"] = prompt_fingerprint() if args.cache else None

    stats_path = args.stats or (args.output + ".stats.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    log.info("=" * 60)
    log.info("完成 ok=%s err=%s 降级=%s 单条失败=%s 用时=%ss",
             format(stats.get("ok", 0), ","), format(stats.get("err", 0), ","),
             stats.get("downgraded", 0), stats.get("singles_failed", 0),
             stats.get("elapsed_s"))
    log.info("统计 -> %s", stats_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
