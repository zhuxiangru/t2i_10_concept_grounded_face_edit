# encoding=utf-8
"""循环生成候选图并评估，直到选中合格图片或达到轮数上限。

一次调用完成以下流程：

  1. **load** —— 读取 03 的 JSONL。原图路径由 input_image_dir 和 image_key 组成，
     指令从 forward_info.summary.instruction 提取，读取已有候选和评估结果。

  2. **merge** —— 读取本 subset 已有输出、恢复备份和其他 subset 的输出；
     同一 uid 的优先级为：当前输出 > 恢复备份 > 其他 subset 输出。

  3. **split** —— 同 uid 优先读取已有 04 历史，否则读取 03 输入。
     已有完整评分先交给 v10 按当前阈值重选，再决定复用或继续补图。

  4. **filter** —— 按下方筛选规则处理待处理记录。不满足条件的记录原样写出，不删记录。

  5. **处理真-差集** —— 读取历史候选、评分和循环轮次；已有合格图片时直接完成。
     否则先评估当前候选，复用已有题目和评分；没有合格 selected 时，
     每轮新增 num_gen_per_round 张候选，再评估并选择。选中即停止，正常未选中继续，
     达到 max_images 候选图片总数上限或发生运行错误时停止。

**注意**：生成复用 EditTargetImageGenerator，评估和选择复用 SelectJudge，
轮次由本文件 GenerateAndSelectLoop 控制，不重复实现评分或选择规则。
候选排序由 v10 select_candidates 从逐题答案计算 rating；已保存的 score 汇总不参与排序。
合格判定和单题豁免由 v10 完成，selected 来自其返回的 best_qualified。
best 仅表示全体候选中的最优，不保证合格；正常评估选出 selected 后停止补图。
只根据通过 forward review 的指令补图，不修改原图。
本步骤只复用 01 已保存、由 03 传下来的题目，不生成或修改题目。
缺少有效题目时返回 error，在补图前停止。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，不调用模型，原样写出
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过
  - forward_info.summary.forward_verdict != "pass" 的，跳过
  - 空候选可以进入补图流程，不设候选数量下限

输出到 --output_file：原记录 + 更新后的 target_image_info、select_edited_image_info、
loop_edited_image_info。**不删记录**，筛除和运行失败的记录也写出。

target_image_info 保存全部候选；select_edited_image_info 保存逐题评分和选择结果；题目从顶层出题记录传入，不保存对话。
loop_edited_image_info 结构：
  {
    "rounds": [
      {"round": 1, "new_candidates": [...], "status": "accepted" | "exhausted" | "error"}
    ],
    "n_rounds_run": "累计完成生成并进入评估的轮数",
    "final_status": "accepted" | "exhausted" | "error",
    "reason": "达到本次图片上限仍无合格图时记录原因",
    # 运行失败时额外字段：
    "error": "失败原因"
  }

新图保存在 gen_pool_dir/<uid>/gen<N>.png，编号接着已有候选继续；gen_pool_dir 使用与
02 分开的图片池。辅助图保存在 auxiliary_root/<uid>/ 下，逐题评分保存到输出 JSONL，交互仅在运行时收集。

**断点续跑**：
  - 替换正式输出前，将合并后的历史记录按 uid 去重保存到 output_file.resume.jsonl。
  - 中断后自动读取备份，当前输出中的新结果优先；全部写回并核对数量后删除备份。
  - 合并历史补图候选，保留累计轮数；启动时扫描同UID目录内全部gen图片补齐候选。
  - accepted 跳过；exhausted 且当前候选达到本次上限时跳过，其他 exhausted 和 error 可续跑。
  - max_images 是每条 case 的候选图片总数上限，包含输入候选和本步骤新增图片。
  - 生成失败后重启按磁盘图片和现有评分恢复，不保存待补编号列表。
  - 备份保护已保存的历史结果；本次每张成功评分立即写checkpoint并fsync，中断后恢复；尚未完成的评分重新获取。

workers 控制样本并发，gen_concurrency 控制每条记录内的生成并发；
JSONL 写入由主线程汇总完成。

    cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
    python3 -m src.04_loop_generate_until_pass_new \\
        --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/03_judge_and_select_best/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \\
        --image_key real_image_ref \\
        --gen_pool_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2.5-flare/loop/png \\
        --auxiliary_root /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_auxiliary_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2.5-flare/loop/png \\
        --models gpt-image-2.5-flare \\
        --max_images 20 \\
        --num_gen_per_round 5 \\
        --judge_engine gpt-6-luna \\
        --answer_review_engine gpt-6-sol \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/04_loop_generate_until_pass/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --workers 12 \\
        --gen_concurrency 1
"""

import argparse
import copy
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
    from .candidate_evaluator import CandidateCheckpoint, SelectJudge, select_existing_results, extract_candidates, extract_instruction
    from .candidate_generator import EditTargetImageGenerator, DEFAULT_EDIT_MODELS, parse_model_pool
    from .generation_prompts import read_generation_metadata
    from .streaming_records import JsonlOffsetIndex, iter_jsonl, bounded_completed
except ImportError:
    from candidate_evaluator import CandidateCheckpoint, SelectJudge, select_existing_results, extract_candidates, extract_instruction
    from candidate_generator import EditTargetImageGenerator, DEFAULT_EDIT_MODELS, parse_model_pool
    from generation_prompts import read_generation_metadata
    from streaming_records import JsonlOffsetIndex, iter_jsonl, bounded_completed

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


def has_complete_field(r, max_images=None, candidates=None):
    """检查重选后的循环状态是否完成，不判断评分或筛选阈值。

    调用方负责先按当前阈值调用 v10 重选。
    accepted 直接完成；达到本次图片上限且覆盖候选的终态 exhausted
    以及 dropped 也算完成；error 需要继续处理。
    """
    if not isinstance(r, dict):
        return False

    # 必须有本脚本产生的循环结果
    loop_edited_image_info = r.get("loop_edited_image_info")
    if not isinstance(loop_edited_image_info, dict):
        return False

    # 上限提高后旧 exhausted 不再是终态，允许继续生成和评估。
    if loop_edited_image_info.get("final_status") == "accepted":
        return True
    if (loop_edited_image_info.get("final_status") == "exhausted"
            and max_images is not None and candidates is not None
            and len(candidates) >= max_images
            and not loop_edited_image_info.get("error")):
        judged_paths = {
            str(Path(item["image_path"]))
            for item in (r.get("select_edited_image_info") or {}).get("judged_candidates", [])
            if isinstance(item, dict) and item.get("image_path")
        }
        if candidates is None or all(
                str(Path(candidate["image_path"])) in judged_paths
                for candidate in candidates):
            return True
    if loop_edited_image_info.get("final_status") == "dropped":
        return True

    return False


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid", max_images=None,
                                E_threshold=None, P_threshold=None,
                                Q_threshold=None, C_threshold=None, *, editor):
    """拆分交集（已有且完整）和差集（待处理）

    参数：
      - input_records: 当前输入记录
      - completed_uid2info_dict: 已读取并合并的已有输出记录，key 是 uid
      - uid_key: 输入记录中的 uid 字段名

    返回：
      - has_complete: 在输入中、在已有输出中且字段完整的记录（使用已有输出版本）
      - to_process: 需要处理的记录（同 uid 优先使用 04 历史，否则使用 03 输入）

    判定规则：
      - 当前记录没有 uid，加入 to_process
      - 已有输出中有同 uid 记录，且 has_complete_field 判定完整，加入 has_complete
      - 没有同 uid 的已有输出，或已有记录字段不完整，加入 to_process

    完整评分由 v10 按当前阈值重选；has_complete_field 只检查重选后的完成状态。
    待处理记录携带权威来源的候选、评分和循环轮次，3.3 继续未完成的循环。
    to_process 交给后续筛选和循环，其中筛选未通过的记录仍会原样写出。
    has_complete 和 to_process 分别保持输入顺序。
    """
    has_complete = []
    to_process = []

    for r in input_records:
        uid = r.get(uid_key)
        existing = completed_uid2info_dict.get(uid) if uid else None
        # 1. 确定本次处理的记录来源（整条择一使用，不合并两边的评分）：
        #    有同 UID 的 04 历史 -> 使用历史中的候选、逐题评分和循环进度；
        #    没有 04 历史 -> 使用当前 03 输入中的候选和评分。
        #    即使新阈值下需要继续补图，也不能回退到 03 覆盖已有 04 记录。
        #    深拷贝后再更新选择，避免原地修改 history 或输入对象。
        r = copy.deepcopy(existing if existing else r)
        # 完成判断前检查磁盘：有未登记gen图片时，交给worker补齐候选和评分。
        known_ids = {c["image_id"] for c in extract_candidates(r)}
        disk_candidates_complete = all(
            f"gen{i}" in known_ids for i in editor.scan_existing_gen_indices(uid))
        # 历史04整条优先；只精简本阶段自己的输出，不改顶层出题记录。
        r.pop("pipeline_drop", None)
        loop_info = r.get("loop_edited_image_info")
        if isinstance(loop_info, dict):
            loop_info.pop("n_images", None)
            loop_info.pop("image_limit", None)
            loop_info.pop("pending_image_ids", None)
            for row in loop_info.get("rounds", []):
                row.pop("selected", None)
                row["new_candidates"] = [
                    {key: c[key] for key in ("image_id", "image_path", "generation_model") if key in c}
                    for c in row.get("new_candidates", [])]
        # 使用本次调用传入的阈值，不使用历史 evaluation_config 中的旧阈值。
        thresholds = dict(Q_threshold=Q_threshold, C_threshold=C_threshold,
                          E_threshold=E_threshold, P_threshold=P_threshold)
        reselection_complete = False
        # 2. 四个阈值都不是 None -> 正常重选分支；主入口会传齐四个参数。
        if all(value is not None for value in thresholds.values()):
            # 只用已有逐题评分调用 v10 select，不调用模型重新打分。
            # info 保存新的 best/best_qualified/selected 等选择结果。
            # reselection_complete=True 表示评分完整且重选完成，不等于选中了合格图：
            #   完整评分、有合格图 -> True，selected 非空；
            #   完整评分、无合格图 -> True，selected 为 None；
            #   缺评分、含失败评分或候选路径无法完整对应 -> False，留给后续评估恢复。
            info, reselection_complete = select_existing_results(
                r.get("select_edited_image_info"), extract_candidates(r), thresholds)
            # 原记录有评估字段 -> 写回选择结果；原来没有 -> 不额外插入空字段。
            if "select_edited_image_info" in r:
                r["select_edited_image_info"] = info
            loop_info = r.get("loop_edited_image_info")
            # 3. 仅在已有循环信息且旧循环状态不是 error 时同步状态：
            #    重选完成 -> 使用 info.status（通常有合格图为 accepted，无合格图为 exhausted）；
            #                若 info 自身仍记录运行错误，则保留该错误状态。
            #    重选未完成 -> 标为 error，后续不能当作已完成记录跳过。
            #    旧循环本来是 error -> 不在这里清除尚未解决的运行错误。
            #    没有循环信息（通常是首次读入 03）-> 后续 process_one_record 创建。
            #    此处 exhausted 只表示当前未选中，不单独证明图片额度已经用完；
            #    后面还会检查图片上限，未达上限的记录仍可继续补图。
            if isinstance(loop_info, dict) and loop_info.get("final_status") != "error":
                loop_info["final_status"] = info.get("status") if reselection_complete else "error"
            if isinstance(loop_info, dict):
                if (reselection_complete and info.get("status") == "exhausted"
                        and max_images is not None and len(extract_candidates(r)) >= max_images
                        and not loop_info.get("error")):
                    loop_info["reason"] = "no_qualified_target_after_max_images"
                else:
                    loop_info.pop("reason", None)
        else:
            # 任一阈值为 None -> 旧调用兼容分支：没有执行重选，只允许检查历史完成状态。
            # 注意：这里 True 不是“实际重选成功”，而是绕过重选检查的兼容标记。
            # 此分支不保证 best/best_qualified 与当前阈值一致；主入口传齐阈值，不走这里。
            # 待清理：按统一重选的要求，应改为阈值必传并删除这个兼容分支。
            reselection_complete = True
        # 5. 三项条件同时成立 -> 归入已完成列表，continue 跳过本条后续筛选/补图：
        #    有 04 历史 + 重选完成（或上面的旧兼容分支）+ has_complete_field 判断可结束。
        #    可结束包括 accepted，或符合图片上限/候选覆盖要求且有淘汰标记的 exhausted，
        #    以及 dropped；error 不算完成。
        #    任一条件不成立 -> 向下进入待处理分支。
        #    首次读入 03 即使已经有合格图，也因 existing 为空而进入后续流程，
        #    由 process_one_record 建立 04 循环信息后直接结束，不必补图。
        if existing and disk_candidates_complete and reselection_complete and has_complete_field(
                r, max_images=max_images, candidates=extract_candidates(r)):
            has_complete.append(r)
            continue
        body_check = r.get("image_in_taxonomy")
        if not isinstance(body_check, dict) or body_check.get("in_taxonomy") is not True:
            to_process.append(r)
            continue
        if not uid:
            to_process.append(r)
            continue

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
#                 # 就算放进 seen_map，has_complete_field 也会把评估不完整的记录重新打回差集。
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

    07/03 的筛选条件：
      - is_human_centric = True（来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（06/01 的分类结果）
      - is_portrait = True（06/02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（06/02 的美感分）
      - forward_info.summary.forward_verdict == "pass"；缺少该字段或值不为 "pass" 均筛除

    空候选也可进入补图流程，不设候选数量下限。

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
        # 07 只处理通过 06 forward review 的指令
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
# 循环补图流程
# ---------------------------------------------------------------------------

class GenerateAndSelectLoop:
    """只控制补图轮次；生成、评分和候选选择复用现有类。"""

    def __init__(self, args):
        self.max_images = args.max_images
        self.num_gen_per_round = args.num_gen_per_round
        self.gen_concurrency = args.gen_concurrency
        self.editor = EditTargetImageGenerator(
            args.gen_pool_dir, 0, args.models, args.gen_concurrency)
        self.evaluator = SelectJudge(args)

    def process_one_record(self, uid, src_image_path, instruction, candidates,
                           previous_info=None, previous_loop_info=None, *, question_generation_info):
        """继续补图和评估，供 main 更新一条记录的三个结果字段。

        参数：uid 为记录 ID，src_image_path 为原图路径，instruction 为正向指令，
        candidates 为已有候选；previous_info 为已有选图结果，previous_loop_info
        为可续跑的循环进度；轮数、每轮生成数及模型由实例配置。
        返回：(result, passed, reason)；result 包含：
          target_image_info: {"candidates": 当前全部候选图}
          select_edited_image_info: 当前评估与最佳候选结果
          loop_edited_image_info: {"rounds": 每轮新增图及选图状态,
                                   "n_rounds_run": 已完成轮数,
                                   "final_status": accepted/exhausted/error}
        passed=False 表示运行失败，reason 为原因；达到轮数上限但未选中属于正常完成。

        已有合格图直接完成；否则先评估已有候选，再逐轮补图并重评，直至选中或
        达到轮数上限。主线程负责将这三个字段写入 JSONL。
        """
        candidates = copy.deepcopy(list(candidates))
        # 扫描所有gen编号，不按max_images截断；已有候选和评分不覆盖。
        known_ids = {c["image_id"] for c in candidates}
        for index in sorted(self.editor.scan_existing_gen_indices(uid)):
            image_id = f"gen{index}"
            if image_id not in known_ids:
                image_path = self.editor.output_image_dir / uid / f"{image_id}.png"
                candidates.append({"image_id": image_id, "image_path": str(image_path),
                                   **read_generation_metadata(image_path)})
                known_ids.add(image_id)
        selection = previous_info or {}
        loop_info = copy.deepcopy(previous_loop_info) if previous_loop_info else {
            "rounds": [], "n_rounds_run": 0,
        }
        loop_info.pop("n_images", None)
        loop_info.pop("image_limit", None)
        loop_info.pop("pending_image_ids", None)
        loop_info.pop("reason", None)
        for row in loop_info.get("rounds", []):
            row.pop("selected", None)
            row["new_candidates"] = [
                {key: c[key] for key in ("image_id", "image_path", "generation_model") if key in c}
                for c in row.get("new_candidates", [])]
        result = {
            "target_image_info": {"candidates": candidates},
            "select_edited_image_info": selection,
            "loop_edited_image_info": loop_info,
        }

        thresholds = {key: self.evaluator.config[key] for key in
                      ("Q_threshold", "C_threshold", "E_threshold", "P_threshold")}
        selection, selection_complete = select_existing_results(selection, candidates, thresholds)
        result["select_edited_image_info"] = selection
        if (selection_complete and selection.get("status") != "error"
                and not loop_info.get("error") and selection.get("selected")):
            loop_info.update(final_status="accepted")
            return result, True, ""

        judged_paths = {
            str(Path(candidate.get("image_path", "")))
            for candidate in selection.get("judged_candidates", [])
            if isinstance(candidate, dict)
        }
        candidates_judged = all(str(Path(c["image_path"])) in judged_paths for c in candidates)
        if (loop_info.get("final_status") == "exhausted"
                and selection_complete
                and selection.get("status") != "error"
                and len(candidates) >= self.max_images
                and not loop_info.get("error")
                and candidates_judged):
            loop_info.update(final_status="exhausted")
            loop_info["reason"] = "no_qualified_target_after_max_images"
            return result, True, ""

        # 1. 先评估已有候选；已有题目和评分交给评估器复用。
        # evaluator 会优先从正式输入评分或 candidate_checkpoint 恢复每张图，只给缺分候选发起请求。
        if candidates:
            selection, passed, reason = self.evaluator.judge_and_select(
                uid=uid, src_image_path=src_image_path, instruction=instruction,
                candidates=candidates, previous_info=selection,
                checkpoint=getattr(self, "candidate_checkpoint", None),
                question_generation_info=question_generation_info)
            result["select_edited_image_info"] = selection
            if not passed:
                loop_info.update(final_status="error", error=reason)
                return result, False, reason
            if selection["selected"]:
                loop_info.update(final_status="accepted")
                loop_info.pop("error", None)
                return result, True, ""

        if not candidates:
            selection, passed, reason = self.evaluator.judge_and_select(
                uid=uid, src_image_path=src_image_path, instruction=instruction,
                candidates=[], previous_info=selection,
                checkpoint=getattr(self, "candidate_checkpoint", None),
                question_generation_info=question_generation_info)
            result["select_edited_image_info"] = selection
            if not passed:
                loop_info.update(final_status="error", error=reason)
                return result, False, reason

        # 2. 图片编号接着记录中的候选继续，盘上已有同名图片由生成器直接复用。
        next_gen_num = 1
        for candidate in candidates:
            image_id = candidate["image_id"]
            if image_id.startswith("gen") and image_id[3:].isdigit():
                next_gen_num = max(next_gen_num, int(image_id[3:]) + 1)

        round_i = loop_info["n_rounds_run"] + 1
        while len(candidates) < self.max_images:
            remaining_images = self.max_images - len(candidates)
            log.info("%s round %d 开始，剩余候选图片额度 %d 张", uid, round_i, remaining_images)
            # 根据当前候选数量与最大gen编号即时安排本轮新增图片。
            image_count = min(self.num_gen_per_round, remaining_images)
            image_ids = [f"gen{i}" for i in range(next_gen_num, next_gen_num + image_count)]
            new_candidates = []
            errors = []
            with ThreadPoolExecutor(max_workers=self.gen_concurrency) as pool:
                futures = []
                for image_id in image_ids:
                    fut = pool.submit(self.editor.edit_one_image,
                                      uid, src_image_path, instruction, image_id)
                    futures.append((image_id, fut))
                for image_id, fut in futures:
                    image_path, reason = fut.result()
                    if image_path is None:
                        errors.append(reason)
                    else:
                        candidate = {"image_id": image_id, "image_path": image_path,
                                     **read_generation_metadata(image_path)}
                        new_candidates.append(candidate)
                        if not any(c["image_path"] == image_path for c in candidates):
                            candidates.append(candidate)

            if errors:
                reason = " / ".join(errors)
                loop_info.update(final_status="error", error=reason)
                return result, False, reason

            # 3. 把当前全部候选交给统一评估器。评估器逐张补齐缺分项、每张完成就写 checkpoint，
            #    全部完成后才汇总 best/best_qualified。若已经选中合格图，本循环随即停止补图。
            selection, passed, reason = self.evaluator.judge_and_select(
                uid=uid, src_image_path=src_image_path, instruction=instruction,
                candidates=candidates, previous_info=selection,
                checkpoint=getattr(self, "candidate_checkpoint", None),
                question_generation_info=question_generation_info)
            result["select_edited_image_info"] = selection
            loop_info["rounds"].append({
                "round": round_i, "new_candidates": new_candidates,
                "status": selection["status"],
            })
            loop_info["n_rounds_run"] = round_i
            if not passed:
                loop_info.update(final_status="error", error=reason)
                return result, False, reason
            if selection["selected"]:
                loop_info.update(final_status="accepted")
                loop_info.pop("error", None)
                return result, True, ""
            next_gen_num = max(int(image_id[3:]) for image_id in image_ids) + 1
            round_i += 1

        # 达到本次图片数量上限仍未选中，原因只保存在循环记录。
        loop_info.update(final_status="exhausted")
        loop_info["reason"] = "no_qualified_target_after_max_images"
        loop_info.pop("error", None)
        return result, True, ""


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="循环补图并评估，直到选中或达到轮数上限")
    # 输入
    ap.add_argument("--input_file", required=True,
                    help="07/03 的产物 hc_labeled.jsonl（含候选和评估结果）")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 的目录，和 --image_key 那个字段拼成完整路径")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存原图文件名的字段名")
    ap.add_argument("--output_scan_root",
                    help="兼容旧命令的参数；07 不再跨 subset 扫描，传入时忽略")
    # 输出
    ap.add_argument("--gen_pool_dir", required=True,
                    help="补图图片池，使用与 02 分开的绝对路径")
    ap.add_argument("--auxiliary_root", required=True,
                    help="辅助图根目录，按 uid 保存各候选的辅助图")
    ap.add_argument("--output_file", required=True)
    # 生成和循环参数
    ap.add_argument("--max_images", type=int, default=20,
                    help="每条 case 的候选图片总数上限，包含已有候选")
    ap.add_argument("--num_gen_per_round", type=int, default=5,
                    help="每轮新增候选数量")
    ap.add_argument("--models", type=parse_model_pool, default=DEFAULT_EDIT_MODELS,
                    help="图像编辑模型，逗号分隔；一个名称用单模型，多个名称逐张等概率随机抽取，默认 {0}".format(",".join(DEFAULT_EDIT_MODELS)))
    # 评估参数
    ap.add_argument("--judge_engine", default="gpt-6-luna",
                    help="答案生成模型")
    ap.add_argument("--answer_review_engine", default="gpt-6-sol",
                    help="答案审查模型")
    ap.add_argument("--max_answer_revisions", type=int, default=3,
                    help="答案最大修改次数；0 表示只审查")
    ap.add_argument("--Q_threshold", type=float, default=5.0,
                    help="全部题目的质量分数门槛")
    ap.add_argument("--C_threshold", type=float, default=6.0,
                    help="correctness=True 题目的分数门槛")
    ap.add_argument("--E_threshold", type=float, default=6.0,
                    help="每个 edit_visual_quality 子项的最低分数门槛")
    ap.add_argument("--P_threshold", type=float, default=6.0,
                    help="每个 preserve_quality 子项的最低分数门槛")
    ap.add_argument("--photo_format", choices=("jpeg", "png"), default="jpeg",
                    help="辅助图格式")
    ap.add_argument("--jpeg_quality", type=int, default=90,
                    help="JPEG 质量，范围 1～100")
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
    ap.add_argument("--gen_concurrency", type=int, default=1,
                    help="一条记录内同时生成几张图；全局请求数最多 workers × 这个值")
    args = ap.parse_args()
    if args.max_images < 0 or args.num_gen_per_round < 1 or args.gen_concurrency < 1:
        ap.error("max_images 不能为负，num_gen_per_round 和 gen_concurrency 必须至少为 1")
    if args.workers < 1:
        ap.error("workers 必须至少为 1")
    if args.max_answer_revisions < 0:
        ap.error("修改次数上限不能为负数")
    if not 1 <= args.jpeg_quality <= 100:
        ap.error("jpeg_quality 必须为 1～100")
    if not all(0 <= value <= 10 for value in
               (args.Q_threshold, args.C_threshold, args.E_threshold, args.P_threshold)):
        ap.error("Q/C/E/P 阈值必须为 0～10")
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
    log.info("建立历史 UID 文件位置索引（不加载完整历史）...")
    history = JsonlOffsetIndex(history_backup_path)
    log.info("历史索引已有 %d 条记录，开始逐行筛选输入", len(history))

    # 待处理记录也留在磁盘，避免筛选后或提交所有 Future 时再次堆积整份数据。
    looper = GenerateAndSelectLoop(args)
    pending_path = Path(f"{args.output_file}.pending_{timestamp}.jsonl")
    input_count = complete_count = filtered_count = passed_count = 0
    filter_stats = {}
    with open(out_path_tmp, "w", encoding="utf-8") as target, pending_path.open("w", encoding="utf-8") as pending:
        for record in iter_jsonl(args.input_file):
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], history, max_images=args.max_images,
                E_threshold=args.E_threshold, P_threshold=args.P_threshold,
                Q_threshold=args.Q_threshold, C_threshold=args.C_threshold, editor=looper.editor)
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
                log.info("已扫描 %d 条：复用 %d，筛掉 %d，待处理 %d",
                         input_count, complete_count, filtered_count, passed_count)
        target.flush()
        os.fsync(target.fileno())
        pending.flush()
        os.fsync(pending.fileno())
    log.info("读入 %d 条：复用 %d，筛掉 %d，待处理 %d",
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
    # 因此 07/04 不重复运行 Pre-check。

    # 3.3 处理真-差集（边循环补图边追加写入，防止中途中断丢失数据）
    # 统计计数器
    counters = {"accepted": 0, "exhausted": 0, "error": 0}
    n_written = complete_count + filtered_count
    lock = threading.Lock()
    # 只有 worker 正常返回的记录才会把当前成功评分带进正式 JSONL；异常退出的 uid 要留下 checkpoint。
    checkpoint_written_uids = set()

    images_dir = Path(args.input_image_dir)
    # 04 使用独立于正式 JSONL 的逐候选恢复文件。它记录每张图的评分，
    # looper 每一轮都传同一个对象，因此已有图和新补图共用相同恢复逻辑。
    candidate_checkpoint = CandidateCheckpoint(args.output_file + ".candidate_checkpoint.jsonl")
    looper.candidate_checkpoint = candidate_checkpoint
    log.info("逐候选 checkpoint: %s", candidate_checkpoint.path)
    log.info("开始处理 %d 条记录...", passed_count)
    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            def submit_record(r):
                # The pending record already carries authoritative 04 history and current selection.
                previous = r
                candidates = copy.deepcopy((r.get("target_image_info") or {}).get("candidates") or [])
                previous_info = dict(r.get("select_edited_image_info") or {})

                return pool.submit(
                    looper.process_one_record,
                    uid=r["uid"],
                    src_image_path=str(resolve_image_path(images_dir, r[args.image_key])),
                    instruction=extract_instruction(r),
                    candidates=candidates,
                    previous_info=previous_info,
                    question_generation_info=r.get("question_generation_info"),
                    previous_loop_info=previous.get("loop_edited_image_info"),
                )

            tasks = bounded_completed(iter_jsonl(pending_path), submit_record, args.workers)
            for i, (fut, original_r) in enumerate(tasks, 1):
                try:
                    result, passed, reason = fut.result()
                    if original_r.get("uid"):
                        checkpoint_written_uids.add(original_r["uid"])

                    # 新增/更新字段：r["target_image_info"]、r["select_edited_image_info"]、
                    # r["loop_edited_image_info"]；保留原记录的其他字段
                    original_r.setdefault("target_image_info", {}).update(result["target_image_info"])
                    original_r["select_edited_image_info"] = result["select_edited_image_info"]
                    original_r["loop_edited_image_info"] = result["loop_edited_image_info"]
                    # 统计
                    with lock:
                        loop_info = result["loop_edited_image_info"]
                        status = loop_info["final_status"]
                        counters[status] += 1
                        original_r.pop("pipeline_drop", None)
                        log.info("[%d/%d] %s: %s（累计补图 %d 轮，候选 %d 张）",
                                 i, passed_count, original_r.get("uid"), status,
                                 loop_info["n_rounds_run"], len(result["target_image_info"]["candidates"]))
                        if not passed:
                            log.error("[%d/%d] %s 循环失败：%s",
                                      i, passed_count, original_r.get("uid"), reason)

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, passed_count, original_r.get("uid"), e)

                with lock:
                    # 【写文件】不论成功失败都写，保证「不删记录」；
                    # 未返回循环结果时保留原记录，已有候选、评分和轮次留待续跑复用
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()
                    n_written += 1

        # 正式输出落盘后，才能清理用于中断恢复的历史备份。
        fout.flush()
        os.fsync(fout.fileno())

    # 只有 worker 全部结束、正式 JSONL 已经 fsync 后才清理 checkpoint。
    # 若某个 worker 在返回结果前异常退出，它的 uid 不会加入集合，已完成的候选分数会留待续跑。
    log.info("正式输出已落盘，开始逐行清理 checkpoint...")
    candidate_checkpoint.remove_uids(checkpoint_written_uids)
    log.info("checkpoint 清理完成")

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v) for k, v in sorted(looper.evaluator.counts.items())))
    log.info("共调用评估器入口 %d 次（含逐候选评分和汇总；非模型 API 请求次数）", looper.evaluator.n_judge_calls)
    log.info("共调用生成 API %d 次", looper.editor.n_gen_calls)
    log.info("处理完成：正常选中 %d 条，未选中/达到图片上限 %d 条，运行错误 %d 条",
             counters["accepted"], counters["exhausted"], counters["error"])
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             n_written, complete_count, filtered_count, passed_count)
    if input_count == n_written:
        log.info("输入输出数目匹配")
        history_backup_path.unlink()
        pending_path.unlink()
        log.info("已清理恢复备份：%s", history_backup_path)
    else:
        log.error("输入输出数目不匹配，保留恢复备份：%s", history_backup_path)



if __name__ == "__main__":
    main()
