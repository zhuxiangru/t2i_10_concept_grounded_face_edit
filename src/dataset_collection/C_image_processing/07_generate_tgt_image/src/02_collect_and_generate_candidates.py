# encoding=utf-8
"""收集池子图并生成候选图，写入 target_image_info。

一次调用完成以下流程：

  1. **load** —— 读取 07/01 出题输出 JSONL。原图路径由 input_image_dir 和 image_key 组成，
     指令从 forward_info.summary.instruction 提取，题目字段和池子图信息随原记录保留。

  2. **merge** —— 只读取本 subset 已有输出，不扫描其他 subset。

  3. **split** —— target_image_info.candidates 是列表、数量不少于 num_gen，且每项
     都有 image_id / image_path 时，作为已完成记录直接复用；其余进入待处理记录。

  4. **filter** —— 按下方筛选规则处理待处理记录。不满足条件的记录原样写出，不删记录。

  5. **处理真-差集** —— 收集池子图，并根据通过 06 forward review 的指令生成 gen<N> 图片。
     生成结果写入 target_image_info.candidates；生成失败的图片不加入候选。

**注意**：本脚本只收集和生成候选图，不评估图片、不选择 best，也不修改原图。
进入筛选的待处理记录只有 forward_verdict == "pass" 才会进入候选生成流程。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，不调用生成模型，原样写出
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过
  - forward_info.summary.forward_verdict != "pass" 的，跳过

输出到 --output_file：原记录 + target_image_info。
**不删记录**，筛选未通过的记录原样写出；处理失败的记录也会写出，候选字段不完整时续跑会重新处理。

target_image_info 结构：
  {
    "candidates": [
      {"image_id": "edited_ref", "image_path": "池子图片路径"},
      {"image_id": "source_hash", "image_path": "池子图片路径"},
      {"image_id": "gen1", "image_path": ".../<uid>/gen1.png"}
    ]
  }

池子候选按 edited_ref、source_hash 顺序排列，生成候选按 gen 编号升序排列；写出时只删除
generation_prompt、generation_prompt_profile、generation_prompt_version，其他候选字段保持原样。生成图片保存在 output_image_dir/<uid>/gen<N>.png。已有非空图片直接复用，
仅对缺失编号调用生成 API；磁盘上编号大于本次 num_gen 的生成图也会加入候选。

**断点续跑**：
  - 只复用本 subset 当前输出，不跨 subset 扫描。
  - num_gen 是完成检查的候选数量下限，池子图计入数量；生成时仍准备 gen1...genN，
    因此最终候选数可能超过 num_gen。
  - 候选字段不完整的记录进入差集；生成器按 uid 复用已有生成图片并补生成缺失编号。

workers 控制同时处理的样本数，--concurrent_per_worker 控制每条记录内的生成并发；
生成 API 的最大并发数为 workers × concurrent_per_worker。JSONL 写入由主线程汇总完成。

    cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
    python3 -m src.02_collect_and_generate_candidates \\
        --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/01_generate_questions/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \\
        --image_key real_image_ref \\
        --output_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2.5-flare/round0/png \\
        --num_gen 10 \\
        --models gpt-image-2.5-flare \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/01_collect_and_generate_candidates/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --workers 12 \\
        --concurrent_per_worker 1
"""

import argparse
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys as _image_path_sys
_image_path_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from image_paths import resolve_image_path
import time


try:
    from .candidate_generator import DEFAULT_EDIT_MODELS, EditTargetImageGenerator, extract_instruction, parse_model_pool
    from .streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl
except ImportError:
    from candidate_generator import DEFAULT_EDIT_MODELS, EditTargetImageGenerator, extract_instruction, parse_model_pool
    from streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)



# ---------------------------------------------------------------------------
# JSONL 工具函数（与 06 的 01/02/03 共享同一套约定）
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


def has_complete_field(r, num_gen):
    """检查记录是否有完整的 target_image_info 字段

    完整的定义：
      - 有 target_image_info，且结构正确
      - candidates 是 list，数量不少于 num_gen
      - 每个 candidate 都有 image_id 和 image_path
    """
    if not isinstance(r, dict):
        return False

    # 必须有 target_image_info（候选图的完整信息）
    target_image_info = r.get("target_image_info")
    if not isinstance(target_image_info, dict):
        return False

    # 必须有候选列表，且数量达到本次要求
    candidates = target_image_info.get("candidates")
    if not isinstance(candidates, list):
        return False
    if len(candidates) < num_gen:
        return False

    # 每个候选都必须有身份和图片路径
    for candidate in candidates:
        if not isinstance(candidate, dict):
            return False
        if not candidate.get("image_id") or not candidate.get("image_path"):
            return False

    return True


def compact_output_fields(record):
    """只清理 07/02 输出约定的根字段和候选元数据字段。"""
    if not isinstance(record, dict):
        return record

    record.pop("generation_prompt", None)
    target_info = record.get("target_image_info")
    if not isinstance(target_info, dict):
        return record

    candidates = target_info.get("candidates")
    if isinstance(candidates, list):
        remove_fields = (
            "generation_prompt",
            "generation_prompt_profile",
            "generation_prompt_version",
        )
        for candidate in candidates:
            if isinstance(candidate, dict):
                for field in remove_fields:
                    candidate.pop(field, None)
    return record


def split_has_complete_and_todo(input_records, completed_uid2info_dict, num_gen, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    参数：
      - input_records: 当前输入记录
      - completed_uid2info_dict: 已读取并合并的已有输出记录，key 是 uid
      - num_gen: 完整候选列表的数量下限
      - uid_key: 输入记录中的 uid 字段名

    返回：
      - has_complete: 在输入中、在已有输出中且字段完整的记录（使用已有输出版本）
      - to_process: 需要处理的记录（使用当前输入版本）

    判定规则：
      - 当前记录没有 uid，加入 to_process
      - 已有输出中有同 uid 记录，且 has_complete_field 判定完整，加入 has_complete
      - 没有同 uid 的已有输出，或已有记录字段不完整，加入 to_process

    完整条件由 has_complete_field 检查：target_image_info.candidates 是列表，数量不少于
    num_gen，且每个候选都有非空 image_id / image_path；不检查图片文件是否存在。
    to_process 交给后续筛选和生成流程，其中筛选未通过的记录仍会原样写出。
    has_complete 和 to_process 分别保持输入顺序。
    """
    has_complete = []
    to_process = []

    for r in input_records:
        body_check = r.get("image_in_taxonomy")
        if not isinstance(body_check, dict) or body_check.get("in_taxonomy") is not True:
            to_process.append(r)
            continue
        uid = r.get(uid_key)
        if not uid:
            to_process.append(r)
            continue

        existing = completed_uid2info_dict.get(uid)
        if existing and has_complete_field(existing, num_gen):
            # 保留候选结果，同时同步上游更新的 instruction 和题目。
            existing = dict(existing)
            for key in ("forward_info", "question_generation_info"):
                if key in r:
                    existing[key] = r[key]
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整）
            to_process.append(r)

    return has_complete, to_process


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

# 07/08 按 uid 处理指令及其生成结果；同一数据集内 uid 不跨 subset 重复，
# 因此跨 subset 扫描无法复用结果，还会重复加载当前输出和其他 subset 的整条记录，浪费内存。
# 05/06 的图像级判断可按 real_image_ref 跨 subset 复用，避免相同图像重复判断；
# 那里的图像复用机制仍有用，不应随 07 一起取消。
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
#                 # 冗余过滤（复制自 06/01-03，保持代码风格一致）：
#                 # filter_records 已经把不符合条件的记录挡在 to_process_records 之外，
#                 # 就算放进 seen_map，has_complete_field 也会因为 candidates 数量不够而把它们重新打回差集。
#                 # 但为了与 06 步骤保持一致，这里仍然主动跳过 in_taxonomy=false 的记录。
#                 if not r.get("classify_info", {}).get("in_taxonomy"):
#                     n_skip += 1
#                     continue
#                 uid = r.get("uid")
#                 if uid:
#                     seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
#                     n += 1
#
#         log.info("  读整个subset 产出 %s（收下 %d 条，跳过不在体系内的 %d 条，累计 %d 个键）",
#                  p, n, n_skip, len(seen_map))
#
#     return seen_map


def merge_and_deduplicate_uid_dicts(first_class_dict, second_class_dict):
    """
    合并两个 uid 字典并去重。
    如果存在相同的 uid，以 first_class_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------

def filter_records(input_records, min_short_side, min_aesthetic_clip, min_aesthetic_portrait, log_stats=True):
    """筛选满足条件的记录
    必须 image_in_taxonomy.in_taxonomy is True；缺失、待检查、错误、失败均筛除。

    07/02 的筛选条件：
      - is_human_centric = True（来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（06/01 的分类结果）
      - is_portrait = True（06/02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（06/02 的美感分）
      - forward_info.summary.forward_verdict == "pass"；缺少该字段或值不为 "pass" 均筛除

    返回：
      - passed_records: 满足所有条件的记录
      - filtered_out_records: 不满足条件的记录（原样保留）
      - stats: 统计信息 dict
    """
    passed_records = []
    filtered_out_records = []
    stats = {
        "fail_body_visual_region": 0,
        "total": len(input_records), "fail_human_centric": 0, "fail_short_side": 0, "fail_aesthetic_clip": 0,
        "fail_in_taxonomy": 0, "fail_is_portrait": 0, "fail_aesthetic_portrait": 0,
        "fail_forward_verdict": 0, "passed": 0,
    }

    for r in input_records:
        body_check = r.get("image_in_taxonomy")
        if not isinstance(body_check, dict) or body_check.get("in_taxonomy") is not True:
            stats["fail_body_visual_region"] += 1
            filtered_out_records.append(r)
            continue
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
        # 检查 in_taxonomy（06/01 的分类结果）
        elif not (r.get("classify_info") or {}).get("in_taxonomy"):
            stats["fail_in_taxonomy"] += 1
            filtered_out_records.append(r)
        # 检查 is_portrait（06/02 的判断）
        elif not (r.get("real_image_ref_portrait_info") or {}).get("is_portrait"):
            stats["fail_is_portrait"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_portrait（06/02 的美感分）
        elif r.get("real_image_ref_portrait_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            stats["fail_aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        # 07 只生成通过 06 forward review 的指令
        elif r.get("forward_info", {}).get("summary", {}).get("forward_verdict") != "pass":
            stats["fail_forward_verdict"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    if log_stats:
        log.info("身体可见区域检查未通过/缺失：%d 条", stats["fail_body_visual_region"])
        log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美学 %d，分类 %d，肖像判断 %d，VLM美感 %d，forward 判定 %d）",
                 stats["passed"], len(filtered_out_records), stats["fail_human_centric"],
                 stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
                 stats["fail_is_portrait"], stats["fail_aesthetic_portrait"], stats["fail_forward_verdict"])

    return passed_records, filtered_out_records, stats


# ---------------------------------------------------------------------------
# 图像生成逻辑
# ---------------------------------------------------------------------------
# 图像生成和校验实现见 candidate_generator.EditTargetImageGenerator。



# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="收集池子图 + 生成 N 张候选图，写进 target_image_info")
    # 输入
    ap.add_argument("--input_file", required=True,
                    help="07/01_generate_questions 的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 的目录，和 --image_key 那个字段拼成完整路径")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存原图文件名的字段名")
    ap.add_argument("--output_scan_root",
                    help="兼容旧命令的参数；07 不再跨 subset 扫描，传入时忽略")
    # 输出
    ap.add_argument("--output_image_dir", required=True,
                    help="新生成图落盘的 png 目录")
    ap.add_argument("--output_file", required=True)
    # 生成参数
    ap.add_argument("--num_gen", type=int, default=10,
                    help="候选图数量下限（含池子图），默认 10")
    ap.add_argument("--models", type=parse_model_pool, default=DEFAULT_EDIT_MODELS,
                    help="图像编辑模型，逗号分隔；一个名称用单模型，多个名称逐张等概率随机抽取，默认 {0}".format(",".join(DEFAULT_EDIT_MODELS)))
    # 阈值参数
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="短边 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美感分 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_portrait", type=int, required=True,
                    help="06/02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑")
    # 并发
    ap.add_argument("--workers", type=int, default=12,
                    help="并发线程数，同时处理几条记录")
    ap.add_argument("--concurrent_per_worker", type=int, default=1,
                    help="一条记录内同时生成几张图；全局请求数最多 workers × 这个值")
    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 只读取一份正式输出历史；输入逐行处理。
    log.info("读取输出文件已有记录...")
    history = JsonlOffsetIndex(args.output_file)
    log.info("输出文件已有 %d 条记录", len(history))
    # 2.2 不再扫描跨 subset 已有记录
    # 07/08 按 uid 处理指令及其生成结果；同一数据集内 uid 不跨 subset 重复，
    # 因此跨 subset 扫描无法复用结果，还会重复加载当前输出和其他 subset 的整条记录，浪费内存。
    # 05/06 的图像级判断可按 real_image_ref 跨 subset 复用，避免相同图像重复判断；
    # 那里的图像复用机制仍有用，不应随 07 一起取消。
    # subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    # 2.3 逐行拆分交集/差集，避免整体加载输入文件。
    pending_path = Path(f"{args.output_file}.pending_{timestamp}.jsonl")
    input_count = complete_count = 0
    filtered_count = passed_count = 0
    filter_stats = {}
    with open(out_path_tmp, "w", encoding="utf-8") as target, pending_path.open("w", encoding="utf-8") as pending:
        for record in iter_jsonl(args.input_file):
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], history, args.num_gen)
            complete_count += len(complete)
            for item in complete:
                compact_output_fields(item)
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            passed, filtered, stats = filter_records(
                todo, args.min_short_side, args.min_aesthetic_clip,
                args.min_aesthetic_portrait, log_stats=False)
            for key, value in stats.items():
                filter_stats[key] = filter_stats.get(key, 0) + value
            filtered_count += len(filtered)
            passed_count += len(passed)
            for item in filtered:
                compact_output_fields(item)
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            for item in passed:
                compact_output_fields(item)
                pending.write(json.dumps(item, ensure_ascii=False) + "\n")
            if input_count % 10000 == 0:
                log.info("已扫描 %d 条：复用 %d，筛掉 %d，待生成 %d",
                         input_count, complete_count, filtered_count, passed_count)
        target.flush()
        os.fsync(target.fileno())
        pending.flush()
        os.fsync(pending.fileno())
    log.info("读入 %d 条记录：复用 %d，筛掉 %d，待生成 %d",
             input_count, complete_count, filtered_count, passed_count)
    log.info("筛选统计：%s", filter_stats)

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)

    # 06/03 已按类别要求完成图片身体部位 Pre-check，并将不合格记录标记为
    # classify_info.in_taxonomy=False；上面的 filter_records 会筛除并原样写出这类记录，
    # 因此 07/02 不重复运行 Pre-check。

    # 3.3 处理真-差集（边生成边追加写入，防止中途中断丢失数据）
    # 统计计数器
    counters = {"candidate_sufficient": 0, "candidate_insufficient": 0, "error": 0}
    lock = threading.Lock()

    images_dir = Path(args.input_image_dir)
    output_image_dir = Path(args.output_image_dir)
    editor = EditTargetImageGenerator(output_image_dir, args.num_gen, args.models,
                                      args.concurrent_per_worker)
    log.info("开始处理 %d 条记录...", passed_count)
    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            def submit_record(r):
                return pool.submit(
                    editor.process_one_record,
                    r.get("uid"),
                    str(resolve_image_path(images_dir, r[args.image_key])),
                    extract_instruction(r),
                    r.get("reuse_info", {}).get("pools", {}),
                )

            tasks = bounded_completed(iter_jsonl(pending_path), submit_record, args.workers)
            for i, (fut, original_r) in enumerate(tasks, 1):
                try:
                    target_image_info = fut.result()

                    # 新增字段：r["target_image_info"]
                    original_r["target_image_info"] = target_image_info
                    # 统计
                    with lock:
                        n_candidates = len(target_image_info["candidates"])
                        if n_candidates >= args.num_gen:
                            counters["candidate_sufficient"] += 1
                            candidate_status = "达到候选数下限"
                        else:
                            counters["candidate_insufficient"] += 1
                            candidate_status = "未达到候选数下限"

                        log.info("[%d/%d] %s: %s（%d/%d 张）",
                                 i, passed_count, original_r.get("uid"),
                                 candidate_status, n_candidates, args.num_gen)

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, passed_count, original_r.get("uid"), e)

                with lock:
                    # 【写文件】不论成功失败都写，保证「不删记录」；
                    # 失败的记录字段不完整，续跑时 has_complete_field 会把它打回差集重新处理
                    compact_output_fields(original_r)
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v) for k, v in sorted(editor.counts.items())))
    log.info("共调用生成 API %d 次", editor.n_gen_calls)
    log.info("处理完成：达到候选数下限 %d 条，未达到候选数下限 %d 条，运行错误 %d 条",
             counters["candidate_sufficient"], counters["candidate_insufficient"],
             counters["error"])
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             complete_count + filtered_count + passed_count,
             complete_count, filtered_count, passed_count)
    if input_count == complete_count + filtered_count + passed_count:
        log.info("输入输出数目匹配")
        pending_path.unlink()
    else:
        log.info("输入输出数目不匹配！！！")



if __name__ == "__main__":
    main()
