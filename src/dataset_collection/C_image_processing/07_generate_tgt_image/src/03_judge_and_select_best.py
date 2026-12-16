# encoding=utf-8
"""评估候选图并筛选合格的最佳图，写入 select_edited_image_info。

一次调用完成以下流程：

  1. **load** —— 读取 02 的 JSONL。原图路径由 input_image_dir 和 image_key 组成，
     指令从 forward_info.summary.instruction 提取，候选图来自 target_image_info.candidates。
     题目随选用的记录传入评估器，不另读 01。

  2. **merge** —— 读取本 subset 已有输出和恢复备份；
     同一 uid 的优先级为：当前输出 > 恢复备份。

  3. **split** —— 同 uid 优先使用已有 03 输出中的候选和评分，按当前阈值重新选图；
     评分完整时直接复用，运行错误或缺少候选评估时进入待处理。

  4. **filter** —— 按下方筛选规则处理待处理记录。不满足条件的记录原样写出，不删记录。

  5. **处理真-差集** —— 每条记录调用一次样本评估，全部候选共用记录携带的题目；
     已有题目和候选结果直接复用，只评缺失候选。由评估流程完成 Q/C 门槛和
     E/P 筛选，将 best_qualified 首项对应的原始候选身份写入 selected。

**注意**：已有 03 输出优先；没有历史时读取 02 携带的候选和题目。本步骤只回答、评估和筛选，不生成候选图、
不生成题目、不修改原图。缺少题目或题目审查未通过时记录 error，不回退到现场出题。
best 按全体候选排序；best_qualified 允许符合条件的单题豁免；selected 使用 best_qualified，不使用 best。
候选排序只看 select_candidates 从逐题答案计算出的 rating=(最大缺口、未达标题数、E均分、P均分)。
保存的 score 汇总不参与排序；保留它不改变选图结果。
06/03 已完成身体部位 Pre-check，不合格记录通过 in_taxonomy=False 筛除，
本步骤不重复调用 Pre-check。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，
    不调用评估流程，直接原样写出
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过
  - forward_info.summary.forward_verdict != "pass" 的，跳过
  - 没有候选图的，跳过；非空候选不设数量下限

输出到 --output_file：原记录 + select_edited_image_info（评分和选择结果）。
**不删记录**，是否选中看 selected；accepted 为正常选中，exhausted 为正常
未选中，error 为运行失败。运行失败时可能仍有部分结果，不能当作正常未选中。
question_generation_info 随选用的记录保留；不复制进选择结果。
target_image_info.candidates 仅保留 image_id、image_path、generation_model。

select_edited_image_info 结构（主要字段）：
  {
    "status": "accepted" | "exhausted" | "error",
    "selection_thresholds": {"Q_threshold": 5, "C_threshold": 6, "E_threshold": 6, "P_threshold": 6},
    "results": [逐图评分、回答、score 汇总、rating 和每图实际 evaluation_config],
    "best": [全体评分中的最优候选索引],
    "best_qualified": [通过 Q/C 门槛及逐项 E/P 门槛的最优候选索引],
    "judged_candidates": [
      {
        "image_id": "候选身份",
        "image_path": "候选图片路径",
        "candidate_index": 0,
        "score": {Q/C/E/P 汇总；不参与候选排序}
      }
    ],
    "selected": {best_qualified 首项对应的 judged_candidates 条目，无合格候选时为 None},
    # 运行失败时额外字段：
    "error": "失败原因"
  }

**断点续跑**：
  - 替换正式输出前，将合并后的历史记录按 uid 去重保存到 output_file.resume.jsonl。
  - 中断后自动读取备份，当前输出中的新结果优先；全部记录写回并核对数量后删除备份。
  - 备份通过临时文件原子替换，连续中断时仍保留尚未写回的历史评分。
  - 已有逐题评分先按当前阈值重新计算选择结果；完成判断要求状态为
    accepted/exhausted，且当前每个候选路径都在 judged_candidates 中。
  - error 或缺少候选评估时进入增量评估，复用成功结果并重试失败候选。
  - 同 uid 优先使用 03 历史候选；没有历史时使用 02 输入候选，不另设数量参数。
  - 进入差集评估时，如有历史题目和候选结果则一并传入，只评缺失候选。
  - 重新筛选以选用的记录中的候选列表为准。
  - 已有失败候选条目保留在历史输出中，重试时不传入评估器复用。
  - 回答过程中断不会修改 02 的输入文件；未落盘的答案重跑时重新获取。
逐题评分和选择结果保存在输出 JSONL；评估交互不持久化。
辅助图保存在 auxiliary_root/<uid>/ 下。
workers 控制样本并发，主线程逐条追加写入 JSONL。

    cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image
    python3 -m src.03_judge_and_select_best \\
        --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/02_collect_and_generate_candidates/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --image_key real_image_ref \\
        --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \\
        --auxiliary_root /home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_auxiliary_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2.5-flare/round0/png \\
        --judge_engine gpt-6-luna \\
        --answer_review_engine gpt-6-sol \\
        --max_answer_revisions 3 \\
        --Q_threshold 6 \\
        --C_threshold 6 \\
        --photo_format jpeg \\
        --jpeg_quality 90 \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --workers 12 \\
        --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/03_judge_and_select_best/pico-banana-400k/pico/sft/hc_labeled.jsonl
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
    from .candidate_evaluator import (CandidateCheckpoint, SelectJudge, select_existing_results,
                                      extract_candidates, extract_instruction)
    from .streaming_records import JsonlOffsetIndex, bounded_completed, iter_jsonl
except ImportError:
    from candidate_evaluator import (CandidateCheckpoint, SelectJudge, select_existing_results,
                                     extract_candidates, extract_instruction)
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
    p = Path(filepath)
    if not p.exists():
        return existing_values
    with open(p, "r", encoding="utf-8") as stream:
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


def keep_only_image_id_path_and_model_in_candidates(target_image_info):
    """返回仅精简 candidates 的 target_image_info，不修改传入字典。"""
    if not isinstance(target_image_info, dict):
        return target_image_info
    candidates = target_image_info.get("candidates")
    if not isinstance(candidates, list):
        return target_image_info
    fields = ("image_id", "image_path", "generation_model")
    return {
        **target_image_info,
        "candidates": [
            {key: candidate[key] for key in fields if key in candidate}
            if isinstance(candidate, dict) else candidate
            for candidate in candidates
        ],
    }


def has_complete_field(r, candidates):
    """检查已有评估是否覆盖本次全部候选。

    比较当前候选图片路径与 r 中 select_edited_image_info.judged_candidates 的图片路径。
    只比较图片路径，不要求顺序一致；正常未选中也算完成，运行错误不算。
    """
    # 必须有已有评估字段和候选评估列表
    info = r.get("select_edited_image_info")
    if not isinstance(info, dict):
        return False
    if info.get("status") not in ("accepted", "exhausted"):
        return False
    judged_candidates = info.get("judged_candidates")
    if not isinstance(judged_candidates, list):
        return False

    # 当前候选就是 sample 的 tgt_paths 来源；每个路径都有评估条目才跳过
    judged_paths = {str(Path(candidate["image_path"])) for candidate in judged_candidates}
    for candidate in candidates:
        if str(Path(candidate["image_path"])) not in judged_paths:
            return False

    return True


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid",
                                E_threshold=None, P_threshold=None,
                                Q_threshold=None, C_threshold=None):
    """拆分交集（已有且完整）和差集（待处理）

    参数：
      - input_records: 当前输入记录
      - completed_uid2info_dict: 已读取并合并的已有输出记录，key 是 uid
      - uid_key: 输入记录中的 uid 字段名

    返回：
      - has_complete: 在输入中、在已有输出中且字段完整的记录（使用已有输出版本）
      - to_process: 需要处理的记录（同 uid 优先使用已有 03 输出，否则使用 02 输入）

    判定规则：
      - 当前记录没有 uid，加入 to_process
      - 已有输出中有同 uid 正常完成记录，且评估覆盖当前全部候选，加入 has_complete
      - 没有正常完成的输出，或存在尚未评估的候选，加入 to_process

    先按当前阈值重选已有评分，完整条件由 has_complete_field 检查。
    缺少评分的候选进入差集，3.3 只评估缺失候选。
    to_process 交给后续筛选和评估流程，其中筛选未通过的记录仍会原样写出。
    has_complete 和 to_process 分别保持输入顺序。
    """
    has_complete = []
    to_process = []

    for r in input_records:
        uid = r.get(uid_key)
        existing = completed_uid2info_dict.get(uid) if uid else None
        r = copy.deepcopy(existing if existing else r)
        thresholds = dict(Q_threshold=Q_threshold, C_threshold=C_threshold,
                          E_threshold=E_threshold, P_threshold=P_threshold)
        reselection_complete = False
        if "select_edited_image_info" in r and all(value is not None for value in thresholds.values()):
            selection, reselection_complete = select_existing_results(
                r["select_edited_image_info"], extract_candidates(r), thresholds)
            r["select_edited_image_info"] = selection
        if existing and reselection_complete and has_complete_field(
                r, candidates=extract_candidates(r)):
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
    与 04 一样只读取字段进行筛选，不将 .get() 的默认值写回记录。

    07/03 的筛选条件：
      - is_human_centric = True（来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（06/01 的分类结果）
      - is_portrait = True（06/02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（06/02 的美感分）
      - forward_info.summary.forward_verdict == "pass"；缺少该字段也筛除
      - 候选图列表非空；不设候选数量下限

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
        "fail_forward_verdict": 0, "fail_candidates": 0, "passed": 0,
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
        # 检查候选图列表；没有候选的原样写出，非空候选不设数量下限
        elif extract_candidates(r) == []:
            stats["fail_candidates"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    if log_stats:
        log.info("身体可见区域检查未通过：%d 条", stats["fail_body_visual_region"])
        log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美学 %d，分类 %d，肖像判断 %d，VLM美感 %d，forward 判定 %d，空候选 %d）",
                 stats["passed"], len(filtered_out_records), stats["fail_human_centric"],
                 stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
                 stats["fail_is_portrait"], stats["fail_aesthetic_portrait"], stats["fail_forward_verdict"],
                 stats["fail_candidates"])

    return passed_records, filtered_out_records, stats


# ---------------------------------------------------------------------------
# 候选评估逻辑
# ---------------------------------------------------------------------------
# 候选评估、历史评分复用和选择结果映射实现见 candidate_evaluator.SelectJudge。



# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="判定候选图 + 选择最佳图，写进 select_edited_image_info")
    # 输入
    ap.add_argument("--input_file", required=True,
                    help="07/02 的产物 hc_labeled.jsonl（含 target_image_info）")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 的目录，和 --image_key 那个字段拼成完整路径")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存原图文件名的字段名")
    ap.add_argument("--output_scan_root",
                    help="兼容旧命令的参数；07 不再跨 subset 扫描，传入时忽略")
    # 输出
    ap.add_argument("--auxiliary_root", required=True,
                    help="辅助图根目录，按 uid 保存各候选的辅助图")
    ap.add_argument("--output_file", required=True)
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
    args = ap.parse_args()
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
    pending_path = Path(f"{args.output_file}.pending_{timestamp}.jsonl")
    input_count = complete_count = filtered_count = passed_count = 0
    filter_stats = {}
    with open(out_path_tmp, "w", encoding="utf-8") as target, pending_path.open("w", encoding="utf-8") as pending:
        for record in iter_jsonl(args.input_file):
            input_count += 1
            complete, todo = split_has_complete_and_todo(
                [record], history,
                E_threshold=args.E_threshold, P_threshold=args.P_threshold,
                Q_threshold=args.Q_threshold, C_threshold=args.C_threshold)
            complete_count += len(complete)
            for item in complete:
                if "target_image_info" in item:
                    item["target_image_info"] = keep_only_image_id_path_and_model_in_candidates(
                        item["target_image_info"])
                target.write(json.dumps(item, ensure_ascii=False) + "\n")
            passed, filtered, stats = filter_records(
                todo, args.min_short_side, args.min_aesthetic_clip,
                args.min_aesthetic_portrait, log_stats=False)
            for key, value in stats.items():
                filter_stats[key] = filter_stats.get(key, 0) + value
            filtered_count += len(filtered)
            passed_count += len(passed)
            for item in filtered:
                if "target_image_info" in item:
                    item["target_image_info"] = keep_only_image_id_path_and_model_in_candidates(
                        item["target_image_info"])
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
    # 因此 07/03 不重复运行 Pre-check。

    # 3.3 处理真-差集（边评估边追加写入，防止中途中断丢失数据）
    # 统计计数器
    counters = {"accepted": 0, "exhausted": 0, "error": 0}
    n_written = complete_count + filtered_count
    lock = threading.Lock()
    # 只记录已经从 worker 正常返回、后续会写入正式 JSONL 的 uid；future 直接抛异常时保留其 checkpoint。
    checkpoint_written_uids = set()

    images_dir = Path(args.input_image_dir)
    evaluator = SelectJudge(args)
    # checkpoint 是正式输出的旁路恢复文件：每张候选完成评分便写一行，正式 JSONL 仍是一条 uid 一行。
    # 文件名固定跟随 output_file，所以用相同参数续跑会自动读回上次已完成的候选分数。
    candidate_checkpoint = CandidateCheckpoint(args.output_file + ".candidate_checkpoint.jsonl")
    log.info("逐候选 checkpoint: %s", candidate_checkpoint.path)
    log.info("开始处理 %d 条记录...", passed_count)
    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            def submit_record(r):
                previous_info = dict(r.get("select_edited_image_info") or {})

                return pool.submit(
                    evaluator.judge_and_select,
                    uid=r["uid"],
                    src_image_path=str(resolve_image_path(images_dir, r[args.image_key])),
                    instruction=extract_instruction(r),
                    candidates=extract_candidates(r),
                    previous_info=previous_info,
                    # 每个 worker 共用同一 checkpoint 对象；对象内部加锁，避免并发追加互相覆盖。
                    checkpoint=candidate_checkpoint,
                    question_generation_info=r.get("question_generation_info"),
                )
            tasks = bounded_completed(iter_jsonl(pending_path), submit_record, args.workers)
            for i, (fut, original_r) in enumerate(tasks, 1):
                try:
                    select_edited_image_info, passed, reason = fut.result()
                    if original_r.get("uid"):
                        checkpoint_written_uids.add(original_r["uid"])

                    # 新增字段：r["select_edited_image_info"]
                    original_r["select_edited_image_info"] = select_edited_image_info
                    # 统计
                    with lock:
                        status = select_edited_image_info["status"]
                        counters[status] += 1
                        log.info("[%d/%d] %s: %s（候选 %d 张）",
                                 i, passed_count, original_r.get("uid"),
                                 status, len(select_edited_image_info["judged_candidates"]))
                        if not passed:
                            log.error("[%d/%d] %s 评估失败：%s",
                                      i, passed_count, original_r.get("uid"), reason)

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, passed_count, original_r.get("uid"), e)

                with lock:
                    # 【写文件】不论成功失败都写，保证「不删记录」；
                    # worker 本身抛异常时，与 04 一样保留当前输入记录。
                    if "target_image_info" in original_r:
                        original_r["target_image_info"] = keep_only_image_id_path_and_model_in_candidates(
                            original_r["target_image_info"])
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()
                    n_written += 1

        # 正式输出落盘后，才能清理用于中断恢复的历史备份。
        log.info("所有记录已处理，正在同步正式输出到磁盘...")
        fout.flush()
        os.fsync(fout.fileno())

    # 上面所有 worker 已结束且正式输出已 fsync，才能清理这些 uid 的 checkpoint。
    # 被 future 异常中断的 uid 没加入集合，checkpoint 会保留到下一次运行。
    log.info("正式输出已落盘，开始逐行清理 checkpoint（%d 个 UID）...", len(checkpoint_written_uids))
    candidate_checkpoint.remove_uids(checkpoint_written_uids)
    log.info("checkpoint 清理完成")

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v) for k, v in sorted(evaluator.counts.items())))
    log.info("共调用评估器入口 %d 次（含逐候选评分和汇总；非模型 API 请求次数）", evaluator.n_judge_calls)
    log.info("处理完成：正常选中 %d 条，正常未选中 %d 条，运行错误 %d 条",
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
