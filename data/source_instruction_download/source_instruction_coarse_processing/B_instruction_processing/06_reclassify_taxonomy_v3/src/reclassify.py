# encoding=utf-8
"""用 C/06 的四大类体系（taxonomy.py）重标 interedit 的指令，为下载定量。

为什么要这一步
--------------
04 的标签体系是 8 个 part（face/hair/body/person/clothing/accessory/other_human/
other），比本项目最终要的宽。interedit 是**通用物体编辑数据集**，它的
is_human_centric=true 命中里绝大多数是「人身上穿的戴的」而不是人本身：

    add a hat                          accessory/hat        <- 画面里有人，但编辑动的是帽子
    change to a running shoe           clothing/shoes
    remove the person                  person/presence      <- 整人增删，新体系不收
    make the baby smile                face/expression      <- 这个才是我们要的
    shorten the woman's hair           hair/head_hair

按旧标签的 part 直接映射，估出留 2,301 条 / 2,253 张图（对比 hc_true 的
54,491 条 / 50,877 张图，缩 23 倍）。但那是**按旧标签映射的估计，不是 LLM 判的**
—— 旧标注器把 `change the sweater's texture` 打成 clothing/shirt，新体系读同一句
话可能给出不同结果，两个方向都可能变。这一步用真正的 CLASSIFY_TAXONOMY_PROMPT
重判一遍，把数字定死，再决定下载方案。

**这一步只碰指令文本，不读图、不下图。** 图还没下 —— 这正是要先跑它的原因：
2,253 张（~4.3 GB，Range 跳读一小时）和 38,719 张（1 TB 顺序流式一天）是两套
完全不同的传输方案。

去重是关键
----------
54,491 条 hc_true 记录只有 21,381 个唯一指令元组（一句 "remove the person" 在
成千上万条记录里重复）。按唯一指令调用 LLM，再摊回全量 —— 21,381 / 20 ≈ 1,070
次调用，而不是 2,725 次。这跟 04 的 extract_unique -> label -> apply 是同一个
路子。

产出（--output_dir 下，每个 subset 一个子目录）
------------------------------------------------
  hc_labeled.jsonl   原记录 + classify_info，**只写 in_taxonomy=true 的**
  by_instr.jsonl      一行一个唯一指令元组的判定，断点续传用（含被丢弃的）
  stats.json          对账数字：记录数、唯一图数、命中 shard 数

断点续传按 by_instr.jsonl 走，不按产出走 —— 这一步会丢掉大部分记录（估计 96%），
按产出判会把丢掉的每轮重跑一遍（01 踩过：上一轮丢了 74%，全白跑）。
by_instr.jsonl 是**跨 subset 共享**的：四个 subset 的指令有重叠，一份缓存全用。

    python3 -m src.reclassify \\
        --input_root  ../04_filter_instruction_llm/outputs/inter-edit-train/interedit \\
        --output_dir  outputs/inter-edit-train/interedit \\
        --engine      gpt-5.6-luna
"""
import argparse
import json
import logging
import re
import threading
import time
import traceback
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .llm_client.llm_client import call_llm_refine
from .taxonomy import CLASSIFY_TAXONOMY_PROMPT, TAXONOMY

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ENGINE = "gpt-5.6-luna"
SUBSETS = ["local", "add", "remove", "texture"]
PROGRESS_NAME = "by_instr.jsonl"

VALID_PAIRS = {
    (cat, sub["label"] if isinstance(sub, dict) else sub)
    for cat, info in TAXONOMY.items()
    for sub in (info.get("subcategories", []) if isinstance(info, dict) else info)
}

_write_lock = threading.Lock()


# ----------------------------------------------------------------- prompt
def build_prompt(edits):
    """一批编辑 -> 分类 prompt。照搬 C/06 01_classify_edit_taxonomy 的拼法，
    保证判定口径和主线一致（同一个 prompt、同一份 taxonomy、同样锁枚举）。

    edits 的每一项是 list[str]：一个编辑可能由多条指令组成，要当整体判。
    interedit 全是 single-turn（每条一句），但保留这个形状以便和主线对齐。
    """
    lines = []
    for cat, cat_info in TAXONOMY.items():
        req = cat_info.get("input_requirements", "")
        req_str = f" (Input: {req})" if req else ""
        lines.append(f"- {cat}{req_str}:")
        for sub in cat_info.get("subcategories", []):
            if isinstance(sub, dict):
                details = sub.get("details", "")
                detail_str = f" ({details})" if details else ""
                lines.append(f"    - {sub.get('label','')}{detail_str}")
            else:
                lines.append(f"    - {sub}")
    taxonomy_text = "\n".join(lines)

    blocks = []
    for i, steps in enumerate(edits):
        if len(steps) == 1:
            body = steps[0]
        else:
            body = "(a sequence of {0} steps applied in order)\n{1}".format(
                len(steps),
                "\n".join("     step {0}: {1}".format(j + 1, s)
                          for j, s in enumerate(steps)))
        blocks.append("{0}. {1}".format(i, body))

    return CLASSIFY_TAXONOMY_PROMPT.format(
        taxonomy=taxonomy_text, numbered="\n".join(blocks), n=len(edits))


def make_verifier(expected_size):
    """校验：结构 / 数量 / index 对齐 / 枚举合规。照搬 01 的实现。

    锁枚举是必须的 —— 不锁的话模型会自由发挥出体系外的标签（04 踩过：
    l1 定义 11 个值，实际回标出 23 个）。
    """
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"

        # 有些模型爱在外面套一层 {"results": [...]}，剥掉不算错、不触发重试
        if isinstance(json_obj, dict):
            for key in ("results", "output", "outputs", "labels", "data", "items"):
                if isinstance(json_obj.get(key), list):
                    json_obj = json_obj[key]
                    break

        if not isinstance(json_obj, list):
            return False, None, (
                "expected a JSON array of {0} objects, got a single {1}. Return a "
                "bare JSON array — one object per input instruction."
                .format(expected_size, type(json_obj).__name__))

        if len(json_obj) != expected_size:
            return False, None, (
                "expected exactly {0} objects (one per input instruction), got {1}."
                .format(expected_size, len(json_obj)))

        by_index = {}
        for i, item in enumerate(json_obj):
            if not isinstance(item, dict):
                return False, None, "element {0} is {1}, expected an object".format(
                    i, type(item).__name__)
            idx = item.get("index")
            if not isinstance(idx, int):
                return False, None, (
                    "element {0} has index={1!r}; every object must carry the "
                    "integer index copied from its input".format(i, idx))
            if idx in by_index:
                return False, None, "index {0} appears more than once".format(idx)
            if not 0 <= idx < expected_size:
                return False, None, "index {0} is out of range 0..{1}".format(
                    idx, expected_size - 1)
            by_index[idx] = item

        missing = [i for i in range(expected_size) if i not in by_index]
        if missing:
            return False, None, (
                "missing objects for index {0}; return exactly one object per "
                "input instruction".format(missing))

        errors = []
        for idx in sorted(by_index):
            cats = by_index[idx].get("categories")
            if not isinstance(cats, list):
                errors.append("index {0}: 'categories' must be a list (use [] for "
                              "out-of-taxonomy)".format(idx))
                continue
            for c in cats:
                if not isinstance(c, dict):
                    errors.append("index {0}: each category entry must be an object "
                                  "with 'category' and 'subcategory'".format(idx))
                    continue
                pair = (c.get("category"), c.get("subcategory"))
                if pair not in VALID_PAIRS:
                    errors.append(
                        "index {0}: ({1!r}, {2!r}) is not in the taxonomy".format(
                            idx, pair[0], pair[1]))
            if len(errors) >= 8:
                errors.append("... (more errors suppressed)")
                break
        if errors:
            return False, None, "schema violations:\n  " + "\n  ".join(errors)

        return True, [by_index[i] for i in sorted(by_index)], None

    return _verify


def classify(edits, engine):
    """一批编辑 -> list[dict]，与输入等长。失败抛异常，由调用方兜住。

    不传 response_format={"type":"json_object"} —— 那个模式要求顶层是对象，
    这里要数组，实测会把整个数组塌成第一个对象（01/04 都踩过）。
    """
    return call_llm_refine(
        prompt=build_prompt(edits),
        engine=engine,
        temperature=0.0,
        post_verification_func=make_verifier(len(edits)),
    )


# ----------------------------------------------------------------- io
def instr_key(instructions):
    """唯一指令元组的键。指令文本本身就是键，不哈希 —— by_instr.jsonl 要能
    直接读、直接 grep，看得见判的是哪句话。"""
    return json.dumps(list(instructions or []), ensure_ascii=False, sort_keys=False)


def load_records(input_root):
    """读四个 subset 的 hc_labeled，只留 is_human_centric=true 的。

    hc=false 的不用重判：那些是 04 判定「跟人无关」的（风景、物件），
    新体系只会更严，不可能把它们收回来。
    """
    per_subset = {}
    for sub in SUBSETS:
        p = Path(input_root) / sub / "hc_labeled.jsonl"
        if not p.exists():
            log.warning("缺 %s，跳过这个 subset", p)
            continue
        keep, total = [], 0
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            total += 1
            r = json.loads(line)
            lab = r.get("label") or {}
            if lab.get("is_human_centric"):
                keep.append(r)
        per_subset[sub] = keep
        log.info("  %-8s 读入 %6d 条，hc_true %6d 条", sub, total, len(keep))
    return per_subset


def load_progress(prog_path):
    """指令键 -> classify 结果。跨 subset 共享，被丢弃的也记。"""
    if not prog_path.exists():
        return {}
    done = {}
    for line in open(prog_path, encoding="utf-8"):
        if line.strip():
            e = json.loads(line)
            done[e["instr_key"]] = e["classify"]
    return done


def shard_of(r):
    m = re.search(r"source-(\d+)-of", r["source_info"]["source_archive"])
    return int(m.group(1)) if m else -1


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(
        description="用 C/06 的四大类体系重标 interedit 指令（纯文本，不读图）")
    ap.add_argument("--input_root", required=True,
                    help="指到 .../04_filter_instruction_llm/outputs/inter-edit-train/interedit")
    ap.add_argument("--output_dir", required=True)
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--batch_size", type=int, default=20)
    ap.add_argument("--concurrency", type=int, default=12,
                    help="并发批数。跟 C/06 run.sh 的 CALL_LLM_WORKER 默认值一致")
    ap.add_argument("--progress_every", type=int, default=10,
                    help="每多少批打一行进度。不用 tqdm —— \\r 会跟 logging 抢 "
                         "stderr，把 nohup 日志里的 INFO 全覆盖掉")
    ap.add_argument("--limit_unique", type=int, default=0,
                    help="只判前 N 个唯一指令（试跑用，0 = 全判）")
    args = ap.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    prog_path = out_dir / PROGRESS_NAME

    log.info("=" * 66)
    log.info("input_root:  %s", args.input_root)
    log.info("output_dir:  %s", out_dir)
    log.info("engine:      %s  batch=%d  concurrency=%d",
             args.engine, args.batch_size, args.concurrency)
    log.info("=" * 66)

    per_subset = load_records(args.input_root)
    if not per_subset:
        log.error("一个 subset 都没读到，检查 --input_root")
        return

    n_rec_all = sum(len(v) for v in per_subset.values())

    # 唯一指令元组：跨 subset 一起去重，一句话只判一次。
    # 54,491 条 hc_true 只有 21,381 个唯一元组 —— 不去重要多烧 2.5 倍调用。
    uniq = {}
    for sub, recs in per_subset.items():
        for r in recs:
            uniq.setdefault(instr_key(r.get("instructions")), r.get("instructions") or [])
    log.info("hc_true 记录 %d 条 -> 唯一指令元组 %d 个（去重省 %.1f 倍调用）",
             n_rec_all, len(uniq), n_rec_all / max(len(uniq), 1))

    results = load_progress(prog_path)
    if results:
        log.info("断点续传：%s 已有 %d 个判定", PROGRESS_NAME, len(results))

    todo_keys = [k for k in uniq if k not in results]
    if args.limit_unique:
        todo_keys = todo_keys[:args.limit_unique]
        log.info("--limit_unique=%d：本轮只判 %d 个", args.limit_unique, len(todo_keys))
    log.info("待判 %d 个唯一指令元组 -> 约 %d 次 LLM 调用",
             len(todo_keys), (len(todo_keys) + args.batch_size - 1) // args.batch_size)

    # ---------------- LLM 重标 ----------------
    if todo_keys:
        batches = [todo_keys[i:i + args.batch_size]
                   for i in range(0, len(todo_keys), args.batch_size)]
        stats = {"ok": 0, "err": 0}
        t0 = time.time()

        def _work(batch_keys):
            edits = [uniq[k] for k in batch_keys]
            res = classify(edits, args.engine)
            return list(zip(batch_keys, res))

        with open(prog_path, "a", encoding="utf-8") as fprog, \
                ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = {pool.submit(_work, b): b for b in batches}
            n_done = 0
            for fut in as_completed(futures):
                n_done += 1
                try:
                    pairs = fut.result()
                except Exception as e:
                    # 整批失败（重试耗尽 / 代码 bug）。**不写进度**，下轮自动重试。
                    # 写个 _error 进度行会让这批永远不再重判 —— 那是静默丢数据。
                    log.error("批失败，留给下轮重试: %s: %s\n%s",
                              type(e).__name__, e, traceback.format_exc()[-600:])
                    stats["err"] += len(futures[fut])
                    continue

                with _write_lock:
                    for k, res in pairs:
                        results[k] = res
                        fprog.write(json.dumps(
                            {"instr_key": k, "classify": res},
                            ensure_ascii=False) + "\n")
                        stats["ok"] += 1
                    fprog.flush()

                if args.progress_every and n_done % args.progress_every == 0:
                    el = max(time.time() - t0, 1e-6)
                    rate = stats["ok"] / el
                    left = len(todo_keys) - stats["ok"] - stats["err"]
                    eta = left / rate / 60 if rate > 0 else float("inf")
                    log.info("[progress] 批 %d/%d | 已判 %d 个 err %d | "
                             "%.1f 个/秒 | ETA %.1f min",
                             n_done, len(batches), stats["ok"], stats["err"],
                             rate, eta)
        log.info("LLM 重标结束：ok=%d err=%d（err 的下轮重跑）",
                 stats["ok"], stats["err"])

    # ---------------- 摊回全量 + 写产出 ----------------
    # 产出是 by_instr.jsonl + 输入的纯推导，每轮整份重写 —— 幂等，不会有重复行。
    grand = {"per_subset": {}, "engine": args.engine}
    all_imgs, all_shards, kept_all = set(), set(), 0
    pair_counter = Counter()
    unresolved = 0

    for sub, recs in per_subset.items():
        sub_dir = out_dir / sub
        sub_dir.mkdir(parents=True, exist_ok=True)
        out_path = sub_dir / "hc_labeled.jsonl"

        n_keep = 0
        imgs, shards = set(), set()
        with open(out_path, "w", encoding="utf-8") as fout:
            for r in recs:
                res = results.get(instr_key(r.get("instructions")))
                if res is None:
                    unresolved += 1
                    continue
                cats = res.get("categories") or []
                r["classify_info"] = {
                    "in_taxonomy": bool(cats),
                    "categories": cats,
                    "reason": res.get("reason", ""),
                    "taxonomy_version": "C06_v3",
                }
                if not cats:
                    continue
                n_keep += 1
                si = r["source_info"]
                imgs.add(si["source_file"])
                shards.add(si["source_archive"])
                for c in cats:
                    pair_counter[(c.get("category"), c.get("subcategory"))] += 1
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")

        all_imgs |= imgs
        all_shards |= shards
        kept_all += n_keep
        grand["per_subset"][sub] = {
            "hc_true_in": len(recs), "in_taxonomy": n_keep,
            "unique_images": len(imgs), "shards": len(shards),
        }
        log.info("  %-8s hc_true %6d -> 体系内 %5d 条 / %5d 张图 / %3d shard",
                 sub, len(recs), n_keep, len(imgs), len(shards))

    if unresolved:
        log.warning("%d 条记录的指令还没判出来（上面有失败批），重跑本脚本补齐",
                    unresolved)

    grand["total"] = {
        "hc_true_in": n_rec_all,
        "unique_instructions": len(uniq),
        "classified": len(results),
        "in_taxonomy_records": kept_all,
        "unique_images": len(all_imgs),
        "shards_touched": len(all_shards),
        "unresolved_records": unresolved,
    }
    grand["taxonomy_pairs"] = {f"{a}/{b}": n for (a, b), n in pair_counter.most_common()}

    (out_dir / "stats.json").write_text(
        json.dumps(grand, ensure_ascii=False, indent=2), encoding="utf-8")

    log.info("=" * 66)
    log.info("合计 hc_true %d 条 -> 体系内 %d 条", n_rec_all, kept_all)
    log.info("唯一源图 %d 张，摊在 %d 个 source shard 上", len(all_imgs), len(all_shards))
    if all_shards:
        log.info("每 shard 平均命中 %.1f 张（每 shard 装 2500 张 -> 密度 %.2f%%）",
                 len(all_imgs) / len(all_shards),
                 len(all_imgs) / len(all_shards) / 2500 * 100)
    log.info("体系内 (category, subcategory) 分布：")
    for (a, b), n in pair_counter.most_common(20):
        log.info("    %6d  %s/%s", n, a, b)
    log.info("-> %s", out_dir / "stats.json")
    log.info("=" * 66)


if __name__ == "__main__":
    main()
