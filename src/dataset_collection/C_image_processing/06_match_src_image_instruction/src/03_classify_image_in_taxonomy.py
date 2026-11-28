# encoding=utf-8
"""读图检查源图是否满足编辑类别要求的身体可见区域条件。要开 VLM。

读取 02 的产出，按 classify_info.categories 从 TAXONOMY 中提取各类别的
input_requirements，将源图和全部要求一起交给模型判断。所有要求都满足才
通过；任意一项不满足就不通过，并记录满足了什么、缺少什么。

判定粒度是**一条记录**。同一张图对应的编辑类别可能不同，不能仅按图片
复用检查结果。进入本阶段的记录已有有效分类，各类别均定义了 input_requirements。
本步骤只检查身体区域条件，指令是否落地及如何修正由 04 Review/Fix 处理。

**筛选规则**：
  - 沿用 01/02 的 is_human_centric、short_side、aesthetic_clip、in_taxonomy 条件
  - 增加 02 的输出条件：real_image_ref_portrait_info.is_portrait=True
  - real_image_ref_portrait_info.aesthetic_score >= --min_aesthetic_portrait
  - 待处理记录不满足以上条件时，不调用 VLM，原样写出
  - 已有 forward_info 不代替本阶段检查

输出到 --output_file：原记录 + image_in_taxonomy，**全量、不删记录**。
只增加本阶段结果，不修改 classify_info.in_taxonomy 或其他 01/02 字段。
04 只处理 image_in_taxonomy.in_taxonomy is True 的记录。

image_in_taxonomy 保存逐类别分类结果，以及代码计算的逻辑与：
  {
    "categories": [
      {"category": "face_editing", "in_taxonomy": true, "reason": "面部清晰可编辑"}
    ],
    "in_taxonomy": true
  }
模型只返回 categories 对应的列表；汇总 in_taxonomy 由代码 all(...) 计算。
每个涉及的类别恰好判断一次，不遗漏、不重复、不增加其他类别。
不满足筛选条件、尚未检查或调用失败的记录不新增此字段。
历史多类别总失败若无法恢复逐类结论，则重新检查，不编造各类别结果。

断点续传：按 UID 和 has_complete_field 复用完整结果，
已有完整结果时复用输出中的整条记录；缺少完整结果的进入差集。
只读取当前 subset 已有输出；--output_scan_root 仅兼容旧命令，不再扫描。

先将交集和筛掉的记录写入临时文件，在调用模型前替换为正式输出；
--worker 个线程并发检查，每完成一条立即追加写入、flush 并 fsync，
中断后已保存的结果可继续复用，不等全部检查结束才保存。

    python3 -m src.03_classify_image_in_taxonomy \\
        --input_file          outputs/02_judge_image_quality/.../hc_labeled.jsonl \\
        --image_key           real_image_ref \\
        --input_image_dir     .../pico_download/outputs/source_images \\
        --output_file         outputs/03_classify_image_in_taxonomy/.../hc_labeled.jsonl \\
        --min_short_side      512 \\
        --min_aesthetic_clip  5.0 \\
        --min_aesthetic_portrait 6 \\
        --engine              gpt-6-luna \\
        --worker              40
"""
import argparse
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys as _image_path_sys
_image_path_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from image_paths import resolve_image_path

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import IMAGE_IN_TAXONOMY_PROMPT, TAXONOMY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)
ENGINE = "gpt-6-luna"


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 01/02/04 共享同一套约定）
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
    """检查 image_in_taxonomy 是否已有布尔类型的 in_taxonomy 结果。"""
    if not isinstance(r, dict):
        return False
    if "image_in_taxonomy" not in r:
        return False
    image_in_taxonomy = r["image_in_taxonomy"]
    if not isinstance(image_in_taxonomy, dict):
        return False
    return isinstance(image_in_taxonomy.get("in_taxonomy"), bool)


def split_has_complete_and_todo(input_records, completed_uid2info_dict):
    """根据已有记录比对并校验字段完整性，拆分为交集（已有且完整）和差集（待处理）

    返回：
      - has_complete_results: 在输入中、在输出中且字段完整的记录
        （用输出中的版本）
      - to_process_records: 需要处理的记录（用输入中的版本）
    """
    has_complete_results = []
    to_process_records = []
    for r in input_records:
        uid = r["uid"]
        if uid in completed_uid2info_dict and has_complete_field(completed_uid2info_dict[uid]):
            # 已有且完整，直接复用输出中的整条记录，不重复调用模型。
            has_complete_results.append(completed_uid2info_dict[uid])
        else:
            # 需要处理（输出中不存在，或分类结果尚未完整），使用输入记录。
            to_process_records.append(r)
    return has_complete_results, to_process_records


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------

def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_aesthetic_portrait, log_stats=True):
    """筛选满足阈值的记录

    03 的筛选条件：
      - is_human_centric = True（布尔值，来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（01 的分类结果）
      - is_portrait = True（02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（02 的美感分）

    返回：
      - passed_records: 满足所有条件的记录
      - filtered_out_records: 不满足条件的记录（原样保留）
      - stats: 统计信息 dict
    """
    passed_records = []
    filtered_out_records = []
    stats = {
        "total": len(input_records), "fail_human_centric": 0, "fail_short_side": 0, "fail_aesthetic_clip": 0,
        "fail_in_taxonomy": 0, "fail_is_portrait": 0, "fail_aesthetic_portrait": 0, "passed": 0,
    }

    for r in input_records:
        # 检查 is_human_centric（布尔值，来自 label）
        if "label" not in r or "is_human_centric" not in r["label"] or not r["label"]["is_human_centric"]:
            stats["fail_human_centric"] += 1
            filtered_out_records.append(r)
        # 检查 short_side（从 real_image_ref_info.size 读取）
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            stats["fail_short_side"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_clip
        elif r.get("real_image_ref_info", {}).get("aesthetic_clipscore", 0) < min_aesthetic_clip:
            stats["fail_aesthetic_clip"] += 1
            filtered_out_records.append(r)
        # 检查 in_taxonomy（01 的分类结果）
        elif not (r.get("classify_info") or {}).get("in_taxonomy"):
            stats["fail_in_taxonomy"] += 1
            filtered_out_records.append(r)
        # 检查 is_portrait（02 的判断）
        elif not (r.get("real_image_ref_portrait_info") or {}).get("is_portrait"):
            stats["fail_is_portrait"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_portrait（02 的美感分）
        elif r.get("real_image_ref_portrait_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            stats["fail_aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    if log_stats:
        log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美学 %d，分类 %d，肖像判断 %d，VLM美感 %d）",
                 stats["passed"], len(filtered_out_records), stats["fail_human_centric"],
                 stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
                 stats["fail_is_portrait"], stats["fail_aesthetic_portrait"])

    return passed_records, filtered_out_records, stats

# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

# 本阶段使用图片和指令所属类别的要求，并非只判断图片；同图不同类别不能直接复用。
# 同一数据集内 uid 不跨 subset 重复，跨 subset UID 扫描没有复用收益，还会浪费内存。
# 05 和 06/02 的纯图片判断仍保留按图片引用跨 subset 复用，避免相同图像重复判断。
# def load_subset_seen_uid2info_map(own_path, scan_root):
#     if not scan_root:
#         return {}
#
#     seen_map = {}
#     target_name = Path(own_path).name  # 用 own_path 提取目标文件名（如 hc_labeled.jsonl）
#
#     for p in sorted(Path(scan_root).rglob(target_name)):
#         n = n_skip = 0
#         with open(p, encoding="utf-8") as f:
#             for line in f:
#                 if not line.strip():
#                     continue
#                 r = json.loads(line)
#                 # 沿用 01/02/04：跳过指令分类不在体系内的记录。
#                 # 检查结果是否完整，由拆分交集和差集时的 has_complete_field 判断。
#                 if not (r.get("classify_info") or {}).get("in_taxonomy"):
#                     n_skip += 1
#                     continue
#                 uid = r.get("uid")
#                 if uid:
#                     seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
#                     n += 1
#
#         log.info("  读整个subset 产出 %s（收下 %d 条，跳过判 fail 的 %d 条，累计 %d 个键）",
#                  p, n, n_skip, len(seen_map))
#
#     return seen_map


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
# 业务逻辑：身体可见区域检查
# ---------------------------------------------------------------------------

def build_prompt(categories):
    """类别名集合 → 图片分类 prompt，逐类给出图片要求。"""
    requirement_lines = []
    for i, category in enumerate(sorted(categories), 1):
        requirement = TAXONOMY[category]["input_requirements"]
        requirement_lines.append(f"{i}. {category}: {requirement}")

    return IMAGE_IN_TAXONOMY_PROMPT.format(requirements_text="\n".join(requirement_lines))


def make_verifier(expected_categories):
    """绑定 expected_categories，生成供 call_mllm_refine 使用的校验函数 (ok, result, err)。"""
    expected_categories = set(expected_categories)

    def _verify_response(json_obj, **kwargs):
        if not isinstance(json_obj, list) or not json_obj:
            return False, None, "response must be a non-empty JSON array"
        categories = []
        for item in json_obj:
            if not isinstance(item, dict) or set(item) != {"category", "in_taxonomy", "reason"}:
                return False, None, "each item must contain category, in_taxonomy and reason"
            if not isinstance(item["category"], str):
                return False, None, "category must be a string"
            if not isinstance(item["in_taxonomy"], bool):
                return False, None, "in_taxonomy must be true or false"
            if not isinstance(item["reason"], str) or not item["reason"].strip():
                return False, None, "reason must explain what is met or missing"
            categories.append(item["category"])
        if len(categories) != len(set(categories)) or set(categories) != expected_categories:
            return False, None, "return every requested category exactly once, without extra categories"
        return True, json_obj, None

    return _verify_response


def judge_one(categories, image_path, engine):
    """按指令所属类别检查原图，供 main 写入 image_in_taxonomy。

    参数：categories 为去重后的类别名集合，image_path 为原图路径，
    engine 为图片分类模型。
    返回：{"categories": [{"category": str, "in_taxonomy": bool,
                        "reason": str}, ...], "in_taxonomy": bool}；
    调用或校验失败时抛异常。

    模型逐类别判断图片是否满足 input_requirements；校验类别无遗漏或重复后，
    用所有类别 in_taxonomy 的逻辑与计算整体结论。
    """
    category_results = call_mllm_refine(
        prompt=build_prompt(categories),
        image_paths=[str(image_path)],
        engine=engine,
        post_verification_func=make_verifier(categories),
    )
    return {
        "categories": category_results,
        "in_taxonomy": all(item["in_taxonomy"] for item in category_results),
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="检查类别要求的身体可见区域")
    ap.add_argument("--input_file", required=True, help="02 判图产出的 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True, help="图片根目录")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--output_scan_root", help="兼容旧命令的参数；本阶段不再跨 subset 扫描，传入时忽略")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--min_short_side", type=int, required=True)
    ap.add_argument("--min_aesthetic_clip", type=float, required=True)
    ap.add_argument("--min_aesthetic_portrait", type=float, required=True)
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--worker", type=int, default=1, help="并发判图线程数")
    args = ap.parse_args()
    if args.worker < 1:
        ap.error("--worker 必须 >= 1")
    if not Path(args.input_file).is_file():
        ap.error("输入文件不存在")
    if Path(args.input_file).resolve() == Path(args.output_file).resolve():
        ap.error("输入和输出文件不能相同")

    # =====================================================================
    # 原子写入：先写交集和筛掉的记录，再 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)
    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 读取已有结果；输入文件逐行处理。
    log.info("读取输出文件已有记录...")
    merged_output_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file)
    log.info("输出文件已有 %d 条记录", len(merged_output_uid2info_dict))
    # 2.2 不再扫描跨 subset 已有记录
    # 本阶段使用图片和指令所属类别的要求，并非只判断图片；同图不同类别不能直接复用。
    # 同一数据集内 uid 不跨 subset 重复，跨 subset UID 扫描没有复用收益，还会浪费内存。
    # 05 和 06/02 的纯图片判断仍保留按图片引用跨 subset 复用，避免相同图像重复判断。
    # subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    # 2. 逐行拆分交集和差集，避免整体加载输入文件。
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
    log.info("读入 %d 条记录，需要处理 %d 条，复用 %d 条",
             input_count, len(to_process_records), complete_count)
    del merged_output_uid2info_dict

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足的记录保留，满足条件的进入判图流程
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process_records, args.min_short_side,
        args.min_aesthetic_clip, args.min_aesthetic_portrait)
    # 3.2 【写文件】不满足筛选条件的原样写出
    log.info("写入没有通过筛选的记录 ...")
    append_new_jsonl_file(out_path_tmp, filtered_out_records)
    log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))

    filtered_count = len(filtered_out_records)
    # 已筛掉的记录写盘后释放；passed_records 保留后续模型调用需要的记录。
    del filtered_out_records
    del to_process_records

    # =====================================================================
    # 在任何模型调用之前，将临时文件替换为正式输出
    # =====================================================================
    os.replace(str(out_path_tmp), args.output_file)

    # 3.3 处理真-差集：并发检查，每完成一条立即追加保存
    counters = {"passed": 0, "failed": 0, "error": 0}
    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.worker) as pool:
            futures = {}
            for r in passed_records:
                categories = {c["category"] for c in r["classify_info"]["categories"]}
                future = pool.submit(judge_one, categories,
                                     resolve_image_path(args.input_image_dir, r[args.image_key]), args.engine)
                futures[future] = r
            for i, future in enumerate(as_completed(futures), 1):
                original_r = futures[future]
                try:
                    info = future.result()
                except Exception as exc:
                    log.error("检查失败，重跑会重判：%s: %s", original_r["uid"], exc)
                    counters["error"] += 1
                else:
                    original_r["image_in_taxonomy"] = info
                    counters["passed" if info["in_taxonomy"] else "failed"] += 1
                fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                fout.flush()
                os.fsync(fout.fileno())
                log.info("[%d/%d] %s 已保存", i, len(passed_records), original_r["uid"])

    log.info("检查完成：通过 %d，不通过 %d，错误 %d",
             counters["passed"], counters["failed"], counters["error"])
    log.info("→ %s", args.output_file)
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
