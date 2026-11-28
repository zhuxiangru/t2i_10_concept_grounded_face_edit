# encoding=utf-8
"""按新四大类体系重新给编辑分类，不在体系内的标记出来但不删。纯文本，不读图。

上游 04 的 taxonomy（8 个 part）比本项目最终要的宽：person/style（风格化）、
person/presence（增删人）、clothing、accessory 都不要了。这一步用下面的
TAXONOMY 重标一遍，落在体系内的留、落不进的丢。

判定粒度是**一条记录 = 一个编辑**。multi-turn 的父记录挂 4-6 条指令，那是
一套连续操作做完得到一张目标图（final_image_ref），不是 4-6 个独立编辑 ——
所以整条记录的指令合起来送去分类，不逐条拆。拆开会让指令和目标图对不上：
只取首轮指令、却配着"六步全做完"的目标图。

一个编辑可能同时命中多个二级项（"变成中年男人" = 年龄 + 性别），所以
categories 是 list。一条都命中不了 → in_taxonomy=false。

**记录一条都不删，全量写出。** 不在体系内的也带着 classify_info 往下走，
02-05 各自看 in_taxonomy 决定跳不跳（跳过的原样写出，不调 VLM）。这样
05 的产出就是唯一的全量口径：想统计"多少条被判掉、为什么"，只看它就够了，
不用回头去 join 上游的输入。以前这一步直接丢记录，判掉的理由跟着没了。

输出到 --output_file：原记录 + classify_info，**全量**
断点续传：检查输出文件中已有完整 classify_info 字段的 uid，跳过它们，只处理剩余的。

一批（--batch_size，默认 20）写一次，中断最多丢一批。--worker 个批并发跑（默认 6）。

    python3 -m src.01_classify_instruction_in_taxonomy \\
        --input_file   .../05_filter_src_image/outputs/02_aesthetic_scoring/.../hc_labeled.jsonl \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --output_file  outputs/01_classify_instruction_in_taxonomy/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""
import argparse
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import os
import time

from .llm_client.llm_client import call_llm_refine
from .taxonomy import CLASSIFY_TAXONOMY_PROMPT, TAXONOMY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ENGINE = "gpt-5.6-luna"

VALID_PAIRS = {
    (cat, sub["label"] if isinstance(sub, dict) else sub)
    for cat, info in TAXONOMY.items()
    for sub in (info.get("subcategories", []) if isinstance(info, dict) else info)
}


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 measure_resolution.py / score_images.py 共享同一套约定）
# ---------------------------------------------------------------------------

def load_jsonl_records(filepath):
    """加载 JSONL 文件为列表；若文件不存在则返回空列表"""
    p = Path(filepath)
    if not p.exists():
        return []
    records = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def load_jsonl_file_uid2info_map(filepath, key_field="uid"):
    """读取 JSONL 文件，返回 {key: record} 字典"""
    existing_values = {}
    if not Path(filepath).exists():
        return existing_values
    with open(filepath, "r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                item = json.loads(line)
                if key_field in item:
                    existing_values[item[key_field]] = item
    return existing_values


def write_new_jsonl_file(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()

def append_new_jsonl_file(path, records):
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()

def has_complete_field(r):
    """检查记录是否有完整的 classify_info 字段"""
    if "classify_info" not in r:
        return False
    classify_info = r["classify_info"]
    if not isinstance(classify_info, dict):
        return False
    return ("in_taxonomy" in classify_info and
            "categories" in classify_info and
            "reason" in classify_info)


def split_has_complete_and_todo(input_records, completed_uid2info_dict):
    """根据已有记录比对并校验字段完整性，拆分为交集（已有且完整）和差集（待处理）"""
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete_results = []
    to_process_records = []
    for r in input_records:
        uid = r["uid"]
        if uid in completed_uid2info_dict and has_complete_field(completed_uid2info_dict[uid]):
            has_complete_results.append(completed_uid2info_dict[uid])
        else:
            to_process_records.append(r)
    return has_complete_results, to_process_records


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------


def filter_records(input_records, min_short_side, min_aesthetic_clip):
    """按阈值筛选记录，返回 (满足条件的列表, 不满足条件的列表, 各类筛除统计)。
    不满足条件的记录原样保留，由调用方直接写出——输入多少条，输出就多少条。
    """
    passed_records = []
    filtered_out_records = []
    filter_stats = {"non_human": 0, "short_side": 0, "aesthetic_clip": 0}
    for r in input_records:
        if not r.get("label", {}).get("is_human_centric"):
            filter_stats["non_human"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            filter_stats["short_side"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("aesthetic_clipscore", 0) < min_aesthetic_clip:
            filter_stats["aesthetic_clip"] += 1
            filtered_out_records.append(r)
        else:
            passed_records.append(r)

    log.info("阈值筛选：读入 %d 条", len(input_records))
    log.info("  非人像               砍 %6d", filter_stats["non_human"])
    log.info("  短边 < %-5d         砍 %6d", min_short_side, filter_stats["short_side"])
    log.info("  CLIP美学 < %-5.2f     砍 %6d", min_aesthetic_clip, filter_stats["aesthetic_clip"])
    log.info("  保留                 %6d (%.2f%%)", len(passed_records), len(passed_records) / max(len(input_records), 1) * 100)

    return passed_records, filtered_out_records, filter_stats


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

def load_subset_seen_uid2info_map(own_path, scan_root, needed_uids=None):
    if not scan_root:
        return {}

    seen_map = {}
    target_name = Path(own_path).name  # 用 own_path 提取目标文件名（如 hc_labeled.jsonl）

    for p in sorted(Path(scan_root).rglob(target_name)):
        n = n_skip = 0
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                # 必要过滤：01 没有上游的 filter_records 把 in_taxonomy=false 挡掉，
                # 这里主动跳过，让当前 subset 重新调 LLM 分类，而不是盲目复用旧结论。
                if not (r.get("classify_info") or {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                # 只缓存当前输入会查找的 UID；扫描范围、排序及同 UID 的覆盖规则不变。
                if needed_uids is not None and uid not in needed_uids:
                    continue
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1

        log.info("  读整个subset 产出 %s（收下 %d 条，跳过判 fail 的 %d 条，累计 %d 个键）",
                 p, n, n_skip, len(seen_map))

    return seen_map


def merge_and_deduplicate_uid_dicts(first_class_dict, second_class_dict):
    """
    合并两个 uid 字典并去重。
    如果存在相同的 uid，以 existing_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict

# ---------------------------------------------------------------------------
# LLM 分类
# ---------------------------------------------------------------------------

def build_prompt(edits):
    """一批编辑 → 分类 prompt。要求回传 index，批内错位才查得出来。
    edits 的每一项是 list[str] —— 一个编辑可能由多条指令组成（multi-turn 的
    父记录是一套连续操作做完得到一张目标图），它们要当成一个整体来判。
    """
    lines = []
    for cat, cat_info in TAXONOMY.items():
        req_str = f" (Input: {cat_info['input_requirements']})" if "input_requirements" in cat_info else ""
        lines.append(f"- {cat}{req_str}:")
        for sub in cat_info.get("subcategories", []):
            if isinstance(sub, dict):
                label = sub.get("label", "")
                details = sub.get("details", "")
                detail_str = f" ({details})" if details else ""
                lines.append(f"    - {label}{detail_str}")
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
                "\n".join("     step {0}: {1}".format(j + 1, s) for j, s in enumerate(steps))
            )
        blocks.append("{0}. {1}".format(i, body))
    numbered = "\n".join(blocks)

    return CLASSIFY_TAXONOMY_PROMPT.format(taxonomy=taxonomy_text, numbered=numbered, n=len(edits))


def make_verifier(expected_size):
    """绑定 expected_size，生成供 call_llm_refine 使用的校验函数 (ok, result, err)。"""
    def _verify_response(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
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
                return False, None, "element {0} is {1}, expected an object".format(i, type(item).__name__)
            idx = item.get("index")
            if not isinstance(idx, int):
                return False, None, (
                    "element {0} has index={1!r}; every object must carry the "
                    "integer index copied from its input".format(i, idx))
            if idx in by_index:
                return False, None, "index {0} appears more than once".format(idx)
            if not 0 <= idx < expected_size:
                return False, None, "index {0} is out of range 0..{1}".format(idx, expected_size - 1)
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
                errors.append("index {0}: 'categories' must be a list (use [] for out-of-taxonomy)".format(idx))
                continue
            for c in cats:
                if not isinstance(c, dict):
                    errors.append("index {0}: each category entry must be an object with 'category' and 'subcategory'".format(idx))
                    continue
                pair = (c.get("category"), c.get("subcategory"))
                if pair not in VALID_PAIRS:
                    errors.append("index {0}: ({1!r}, {2!r}) is not in the taxonomy".format(idx, pair[0], pair[1]))
            if len(errors) >= 8:
                errors.append("... (more errors suppressed)")
                break
        if errors:
            return False, None, "schema violations:\n  " + "\n  ".join(errors)
        return True, [by_index[i] for i in sorted(by_index)], None

    return _verify_response


def classify_one(edits, engine):
    """一批编辑 → list[dict]，与输入等长。失败抛异常。"""
    return call_llm_refine(
        prompt=build_prompt(edits),
        engine=engine,
        post_verification_func=make_verifier(len(edits)),
    )


def classify_batch(chunk, engine):
    """批量分类指令，原地填充每条记录的 classify_info。

    参数：chunk 为记录列表，engine 为分类模型。
    返回：同一个 chunk；模型调用或校验失败时抛异常。

    每条记录新增 classify_info：
      {"in_taxonomy": bool, "categories": [{"category": ..., "subcategory": ...}, ...],
       "reason": str}
    按输入顺序将模型结果写回记录；有类别时 in_taxonomy 为 True。
    """
    res_list = classify_one([r["instructions"] for r in chunk], engine)

    for r, res in zip(chunk, res_list):
        cats = res.get("categories") or []
        # 新增字段：r["classify_info"] 
        r["classify_info"] = {
            "in_taxonomy": bool(cats),
            "categories": cats,
            "reason": res.get("reason", ""),
        }

    return chunk


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="按四大类体系重新分类编辑指令")
    ap.add_argument("--input_file", required=True,
                    help="05 美学打分的产物 hc_labeled.jsonl")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--batch_size", type=int, default=20)
    ap.add_argument("--worker", type=int, default=6,
                    help="并发跑几个批。加大 batch_size 不是加速（同样的 token "
                         "挤进更少的请求，单次更慢、还容易 JSON 截断/批内错位），"
                         "真加速靠这个")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名，跨 subset 去重的键要用")
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="图片短边下限（像素）。来自 05 步 real_image_ref_info.size.short_side")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美学分下限（1-10）。来自 05 步 real_image_ref_info.aesthetic_clipscore")
    ap.add_argument("--output_scan_root",
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，"
                         "按 (图,指令) 跨 subset 去重。不传则不去重")
    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 第一遍只收集 UID，避免把输入文件整体加载。
    needed_uids = set()
    with open(args.input_file, encoding="utf-8") as source:
        for line in source:
            if line.strip():
                uid = json.loads(line).get("uid")
                if uid:
                    needed_uids.add(uid)
    log.info("输入文件包含 %d 个 UID", len(needed_uids))

    # 2. 查找已有的结果，避免多次重复处理
    # 2.1 读取输出文件已有的记录
    log.info("读取输出文件已有记录...")
    existing_output_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file)
    log.info("输出文件已有 %d 条记录", len(existing_output_uid2info_dict.keys()))
    # 2.2 读取输出文件跨 subset 去重
    log.info("读取输出文件跨 subset 已有记录...")
    # 当前任务不会复用输入之外的 UID，避免跨 subset 的无关完整记录驻留内存。
    subset_seen_uid2info_dict = load_subset_seen_uid2info_map(
        args.output_file, args.output_scan_root, needed_uids=needed_uids)
    del needed_uids
    log.info("输出文件跨 subset 已有 %d 条记录", len(subset_seen_uid2info_dict.keys()))
    # 2.3 合并已有output结果 
    # 参照 07/03 原地合并；当前输出仍优先于跨 subset 的同 UID 记录。
    merged_output_uid2info_dict = subset_seen_uid2info_dict
    merged_output_uid2info_dict.update(existing_output_uid2info_dict)
    # 2.4 第二遍逐行拆分输入内容和已有结果的交集/差集
    to_process_records = []
    input_count = complete_count = 0
    with open(args.input_file, encoding="utf-8") as source, open(out_path_tmp, "w", encoding="utf-8") as target:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], merged_output_uid2info_dict)
            complete_count += len(complete)
            for item in complete:
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            to_process_records.extend(todo)
        target.flush()
        os.fsync(target.fileno())
    log.info("读入 %d 条记录，需要分类 %d 条，复用 %d 条",
             input_count, len(to_process_records), complete_count)
    # 参照 07/03：交集已写入临时文件；后续只使用当前输入的待处理记录。
    # 此阶段不读取未完成历史进度，无需新增恢复备份；解除全部历史字典别名。
    del existing_output_uid2info_dict
    del merged_output_uid2info_dict
    del subset_seen_uid2info_dict

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足条件的原样写出，满足条件的才进入分类流程
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process_records, args.min_short_side,
        args.min_aesthetic_clip)
    log.info("阈值筛选：保留 %d 条，筛掉 %d 条", len(passed_records), len(filtered_out_records))
    # 3.2 【写文件】不满足条件的原样写出
    log.info("写入没有通过筛选的记录 ... ")
    append_new_jsonl_file(out_path_tmp, filtered_out_records)
    log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))

    filtered_count = len(filtered_out_records)
    # 已筛掉的记录写盘后释放；passed_records 保留后续模型调用需要的记录。
    del filtered_out_records
    del to_process_records

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)
    
    # 3.3 处理 真-差集（边分类边追加写入，防止中途中断丢失数据）
    batches = [passed_records[i:i + args.batch_size]
               for i in range(0, len(passed_records), args.batch_size)]
    lock = threading.Lock()
    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.worker) as pool:
            futures = {pool.submit(classify_batch, batch, args.engine): batch for batch in batches}
            for fut in as_completed(futures):
                original_batch = futures[fut]
                try:
                    processed_chunk = fut.result()
                except Exception as e:
                    with lock:
                        log.error("一批失败（%d 个编辑，本次按原样未分类写入，重跑会重判）：%s: %s", len(original_batch), type(e).__name__, e)
                        # 【写文件】补救措施-模型崩了时，把这一批原始记录直接原样写进文件，保住总数不丢
                        for r in original_batch:
                            fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                        fout.flush()
                    continue

                with lock:
                    # 【写文件】处理完的数据写入
                    # 新增字段：r["classify_info"]
                    for r in processed_chunk:
                        fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                    fout.flush()

    log.info("→ %s", args.output_file)
    log.info("差集处理完成：%d 条", len(passed_records))
    log.info("总计输入：%d 条", input_count)
    log.info("总计输出：%d 条（交集）+ %d 条（筛掉）+ %d 条（差集）= %d 条",
             complete_count, filtered_count, len(passed_records),
             complete_count + filtered_count + len(passed_records))
    if input_count == complete_count + filtered_count + len(passed_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")



if __name__ == "__main__":
    main()
