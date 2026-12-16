# encoding=utf-8
"""根据原图和正向指令生成、审查题目，写入 question_generation_info。

一次调用完成以下流程：

  1. **load** —— 读取上游 JSONL。原图路径由 input_image_dir 和 image_key 组成，
     指令从 forward_info.summary.instruction 提取，不读取候选图或 target_image_info。

  2. **merge** —— 读取本 subset 已有输出、恢复备份和其他 subset 的输出；
     同一 uid 的优先级为：当前输出 > 恢复备份 > 其他 subset 输出。

  3. **split** —— question_generation_info 中 status 为 ready 且题目非空时，
     作为已完成记录直接复用；其余进入待处理记录。

  4. **filter** —— 按下方筛选规则处理待处理记录。不满足条件的记录原样写出，不删记录。

  5. **处理真-差集** —— 每条记录只根据原图和通过 06 forward review 的指令出题，
     完成题目生成、审查和类型标注后，立即把题目、审查状态和交互记录写入独立 JSONL。

**注意**：本脚本只生成和审查题目，不生成候选图、不读取 tgt、不回答题目、不修改原图。
输入可以直接使用 06/03 的产物，不要求先运行 07/02。全部候选共用同一套题目；
03 负责读取本步骤的题目并回答，04 循环补图时继续复用已有题目，不重复出题。
06/03 已完成身体部位 Pre-check，不合格记录通过 in_taxonomy=False 筛除，
本步骤不重复调用 Pre-check。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，不调用生成模型，原样写出
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过
  - forward_info.summary.forward_verdict != "pass" 的，跳过
  - 不检查候选图列表；没有候选图时仍可正常出题

输出到 --output_file：原记录 + question_generation_info。
**不删记录**，筛选未通过的记录原样写出；处理失败的记录也会写出，题目字段不完整时续跑会重新处理。

question_generation_info 结构：
  {
    "status": "ready" | "error",
    "uid": "样本 uid",
    "instruction": "正向指令",
    "src_path": "原图路径",
    "question_config": {题目生成模型、审查模型和修改次数上限},
    "question_infos": [完成审查和类型标注的共用题目],
    "question_review": {"passed": true | false, "reason": "未通过原因或调用错误"},
    "interactions": [本轮出题和审查的完整交互记录],
    # 运行失败时额外字段：
    "error": "失败原因"
  }

ready 表示题目非空且通过审查，可以交给 03/04 回答；error 表示本轮出题未正常完成。
题目输出独立于候选图和答案输出，候选增加或回答中断不会覆盖本文件。

**断点续跑**：
  - 替换正式输出前，将合并后的历史记录按 uid 去重保存到 output_file.resume.jsonl。
  - 中断后自动读取备份，当前输出中的新结果优先；全部记录写回并核对数量后删除备份。
  - 备份通过临时文件原子替换，连续中断时仍保留尚未写回的历史题目。
  - has_complete_field 只检查 status 是否为 ready、题目是否非空。
  - 已有且完整的题目直接复用；缺失或失败的记录进入差集重新出题。
  - 每条记录完成后由主线程追加写入并 flush/fsync，不等待任何候选图的回答。
  - 筛选未通过时仍保留已有题目字段，不因阈值调整覆盖历史成果。

workers 控制同时处理的样本数，JSONL 写入由主线程汇总完成。

    cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
    python3 -m src.01_generate_questions \\
        --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/03_judge_and_fix_forward/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \\
        --image_key real_image_ref \\
        --question_engine gpt-6-luna \\
        --question_review_engine gpt-6-sol \\
        --max_question_revisions 3 \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/01_generate_questions/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --workers 12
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
    from .candidate_evaluator_new import extract_instruction
    from .streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl
except ImportError:
    from candidate_evaluator_new import extract_instruction
    from streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl

from rubric_learning_v10.src.orchestrator.judge_one_pair import JudgeOnePair
from rubric_learning_v10.src.utils.llm_clients.interaction_logger import InteractionLogger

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


def merge_history_files(output_file, resume_file, merged_file):
    """合并历史文件：正式输出优先，resume 只补缺失 UID。"""
    output_uids = set()
    with open(merged_file, "w", encoding="utf-8") as target:
        if Path(output_file).exists():
            with open(output_file, "r", encoding="utf-8") as source:
                for line in source:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    uid = record.get("uid")
                    if uid is not None:
                        output_uids.add(uid)
                    target.write(json.dumps(record, ensure_ascii=False) + "\n")
        seen_uids = set(output_uids)
        if Path(resume_file).exists():
            with open(resume_file, "r", encoding="utf-8") as source:
                for line in source:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    uid = record.get("uid")
                    if uid not in seen_uids:
                        target.write(json.dumps(record, ensure_ascii=False) + "\n")
                        if uid is not None:
                            seen_uids.add(uid)
        target.flush()
        os.fsync(target.fileno())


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
    """检查记录是否有完整的 question_generation_info 字段。

    完整的定义：
      - status 为 ready
      - 题目列表非空

    这里只检查题目，不检查候选图或回答状态。
    """
    if not isinstance(r, dict):
        return False

    # 必须有 question_generation_info
    question_generation_info = r.get("question_generation_info")
    if not isinstance(question_generation_info, dict):
        return False

    return (
        question_generation_info.get("status") == "ready"
        and bool(question_generation_info.get("question_infos"))
    )


def split_has_complete_and_todo(input_records, completed_uid2info_dict, args, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    参数：
      - input_records: 当前输入记录
      - completed_uid2info_dict: 已读取并合并的已有输出记录，key 是 uid
      - args: 本次原图目录和图片字段名
      - uid_key: 输入记录中的 uid 字段名

    返回：
      - has_complete: 在输入中、在已有输出中且题目完整的记录（复用已有题目）
      - to_process: 需要处理的记录（使用当前输入版本）

    判定规则：
      - 当前记录没有 uid，加入 to_process
      - 已有输出中有同 uid 记录，且题目完整，加入 has_complete
      - 没有同 uid 的已有输出，或题目不完整，加入 to_process

    完整条件由 has_complete_field 检查；不读取候选图或回答结果。
    to_process 交给后续筛选和出题流程，其中筛选未通过的记录仍会原样写出。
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

        image_ref = r.get(args.image_key)
        if not image_ref:
            to_process.append(r)
            continue

        existing = completed_uid2info_dict.get(uid)
        if has_complete_field(existing):
            # 使用本次输入中的其他字段，只复用已有题目。
            completed_record = dict(r)
            completed_record["question_generation_info"] = existing["question_generation_info"]
            has_complete.append(completed_record)
        elif has_complete_field(r):
            # 输入本身已有有效题目时也可复用，不重复出题。
            has_complete.append(dict(r))
        else:
            # 需要处理（输出中不存在，或题目尚未正常完成）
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

    07/01 的筛选条件：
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
        # 07 只根据通过 06 forward review 的指令出题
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
# 题目生成逻辑
# ---------------------------------------------------------------------------
# 题目生成、审查和类型标注由 JudgeOnePair.generate_questions() 完成。
# 只传入原图路径和指令；本文件负责恢复、筛选和逐条写出，不读取 tgt。


def generate_question_info(uid, src_image_path, instruction, question_config):
    """根据原图和正向指令生成并审查题目，供 main 写入 question_generation_info。

    参数：uid 为记录 ID，src_image_path 为原图路径，instruction 为最终正向指令，
    question_config 包含生成/审查模型及最大修订次数。
    返回：(question_generation_info, passed, reason)；失败也返回结果字典，
    passed=False 且 reason 为失败原因。

    question_generation_info 包含 uid、src_path、instruction、question_config、
    status（ready/error）、question_infos（题目列表）、question_review
    （passed/reason）、error 和 interactions。先检查输入，再调用出题与审查流程；
    只有审查通过且题目非空时状态为 ready。
    """

    logger = InteractionLogger()
    info = {
        "uid": uid,
        "src_path": str(Path(src_image_path)),
        "instruction": instruction,
        "question_config": question_config,
        "status": "error",
        "question_infos": [],
        "question_review": {"passed": False, "reason": ""},
        "error": "",
    }
    try:
        if not instruction:
            reason = "缺少 forward_info.summary.instruction"
            info["error"] = reason
            info["question_review"]["reason"] = reason
            info["interactions"] = logger.get_all_records()
            return info, False, reason
        if not Path(src_image_path).is_file():
            reason = "原图不存在：{0}".format(src_image_path)
            info["error"] = reason
            info["question_review"]["reason"] = reason
            info["interactions"] = logger.get_all_records()
            return info, False, reason
        question_infos, passed, reason = JudgeOnePair(
            question_engine=question_config["question_generate_engine"],
            question_review_engine=question_config["question_review_engine"],
            max_question_revisions=question_config["max_question_revisions"],
            interaction_logger=logger,
        ).generate_questions(instruction, str(Path(src_image_path)))
        question_infos = question_infos or []
        passed = bool(passed) and bool(question_infos)
        if not passed and not reason:
            reason = "题目为空或未通过审查"
        info.update(
            question_infos=question_infos,
            question_review={"passed": passed, "reason": reason},
            status="ready" if passed else "error",
        )
        if not passed:
            info["error"] = reason
    except Exception as exc:
        reason = str(exc)
        info["error"] = reason
        info["question_review"] = {"passed": False, "reason": reason}
    info["interactions"] = logger.get_all_records()
    return info, info["status"] == "ready", info["error"]



# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="只根据原图和指令出题，写进 question_generation_info")
    # 输入
    ap.add_argument("--input_file", required=True,
                    help="06/03 的产物 hc_labeled.jsonl；也兼容 07/02，不要求存在候选图")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 的目录，和 --image_key 那个字段拼成完整路径")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存原图文件名的字段名")
    ap.add_argument("--output_scan_root",
                    help="兼容旧命令的参数；07 不再跨 subset 扫描，传入时忽略")
    # 输出
    ap.add_argument("--output_file", required=True)
    # 模型配置
    ap.add_argument("--question_engine", default="gpt-6-luna",
                    help="题目生成模型")
    ap.add_argument("--question_review_engine", default="gpt-6-sol",
                    help="题目审查模型")
    ap.add_argument("--max_question_revisions", type=int, default=3,
                    help="题目最大修改次数；0 表示只审查")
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
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("workers 必须至少为 1")
    if args.max_question_revisions < 0:
        ap.error("修改次数上限不能为负数")
    if not Path(args.input_file).is_file():
        raise FileNotFoundError(args.input_file)

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)
    history_backup_path = Path(f"{args.output_file}.resume.jsonl")
    history_backup_tmp_path = Path(f"{history_backup_path}.tmp_{timestamp}")

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 先在磁盘上合并正式输出和恢复备份；正式输出优先。
    log.info("合并正式输出与恢复备份：正式输出优先")
    merge_history_files(args.output_file, history_backup_path, history_backup_tmp_path)
    os.replace(str(history_backup_tmp_path), str(history_backup_path))
    history = JsonlOffsetIndex(history_backup_path)
    log.info("合并历史已有 %d 条记录", len(history))

    pending_path = Path(f"{args.output_file}.pending_{timestamp}.jsonl")
    input_count = complete_count = 0
    filtered_count = passed_count = 0
    filter_stats = {}
    with open(out_path_tmp, "w", encoding="utf-8") as target, pending_path.open("w", encoding="utf-8") as pending:
        for record in iter_jsonl(args.input_file):
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], history, args)
            complete_count += len(complete)
            for item in complete:
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            passed, filtered, stats = filter_records(
                todo, args.min_short_side, args.min_aesthetic_clip,
                args.min_aesthetic_portrait, log_stats=False)
            for key, value in stats.items():
                filter_stats[key] = filter_stats.get(key, 0) + value
            filtered_count += len(filtered)
            passed_count += len(passed)
            for item in filtered:
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            for item in passed:
                pending.write(json.dumps(item, ensure_ascii=False) + "\n")
            if input_count % 10000 == 0:
                log.info("已扫描 %d 条：复用 %d，筛掉 %d，待出题 %d",
                         input_count, complete_count, filtered_count, passed_count)
        target.flush()
        os.fsync(target.fileno())
        pending.flush()
        os.fsync(pending.fileno())
    log.info("读入 %d 条记录：复用 %d，筛掉 %d，待出题 %d",
             input_count, complete_count, filtered_count, passed_count)
    log.info("筛选统计：%s", filter_stats)
    # 2.2 不再扫描跨 subset 已有记录
    # 07/08 按 uid 处理指令及其生成结果；同一数据集内 uid 不跨 subset 重复，
    # 因此跨 subset 扫描无法复用结果，还会重复加载当前输出和其他 subset 的整条记录，浪费内存。
    # 05/06 的图像级判断可按 real_image_ref 跨 subset 复用，避免相同图像重复判断；
    # 那里的图像复用机制仍有用，不应随 07 一起取消。
    # subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    log.info("需要处理 %d 条记录", passed_count)

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)

    # 06/03 已按类别要求完成图片身体部位 Pre-check，并将不合格记录标记为
    # classify_info.in_taxonomy=False；上面的 filter_records 会筛除并原样写出这类记录，
    # 因此 07/01 不重复运行 Pre-check。

    # 3.3 处理真-差集（边生成边追加写入，防止中途中断丢失数据）
    # 统计计数器
    counters = {"ready": 0, "error": 0}
    n_written = complete_count + filtered_count
    lock = threading.Lock()

    images_dir = Path(args.input_image_dir)
    question_config = {
        "question_generate_engine": args.question_engine,
        "question_review_engine": args.question_review_engine,
        "max_question_revisions": args.max_question_revisions,
    }
    log.info("开始处理 %d 条记录...", passed_count)
    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            def submit_record(r):
                return pool.submit(
                    generate_question_info,
                    r.get("uid"),
                    str(resolve_image_path(images_dir, r[args.image_key])),
                    extract_instruction(r),
                    question_config,
                )

            tasks = bounded_completed(iter_jsonl(pending_path), submit_record, args.workers)
            for i, (fut, original_r) in enumerate(tasks, 1):
                try:
                    question_generation_info, passed, reason = fut.result()

                    # 新增字段：r["question_generation_info"]
                    original_r["question_generation_info"] = question_generation_info
                    # 统计
                    with lock:
                        status = question_generation_info["status"]
                        counters[status] += 1
                        log.info("[%d/%d] %s: %s（题目 %d 个）",
                                 i, passed_count, original_r.get("uid"),
                                 status, len(question_generation_info.get("question_infos") or []))
                        if not passed:
                            log.error("[%d/%d] %s 出题失败：%s",
                                      i, passed_count, original_r.get("uid"),
                                      reason)

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, passed_count, original_r.get("uid"), e)

                with lock:
                    # 【写文件】不论成功失败都写，保证「不删记录」；
                    # 失败的记录字段不完整，续跑时 has_complete_field 会把它打回差集重新处理
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()
                    # 题目独立落盘，不等待 03 回答；中断不会影响已经写出的题目。
                    os.fsync(fout.fileno())
                    n_written += 1

        # 正式输出落盘后，才能清理用于中断恢复的历史备份。
        fout.flush()
        os.fsync(fout.fileno())

    log.info("→ %s", args.output_file)
    log.info("处理完成：题目正常完成 %d 条，运行错误 %d 条",
             counters["ready"], counters["error"])
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             n_written, complete_count, filtered_count, passed_count)
    if input_count == n_written:
        log.info("输入输出数目匹配")
        history_backup_path.unlink()
        pending_path.unlink()
        log.info("已清理恢复备份：%s", history_backup_path)
    else:
        log.error("输入输出数目不匹配，保留恢复备份：%s", history_backup_path)

    if counters["error"] or input_count != n_written:
        raise SystemExit(1)



if __name__ == "__main__":
    main()
