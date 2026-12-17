# encoding=utf-8
"""单模型 generate + 多模型投票式 review + 单模型 fix，循环审查 tgt → src 的反向指令。

文件用途与用法：
  为 07/04 delta 流程准备独立分片、运行单片并把完成的结果合并回 08 输出。
  在本目录上级（08_generate_reverse_instruction）按顺序运行，例如：
    python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset imgedit --subset action --action prepare
    python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset imgedit --subset action --action run --part 1
    python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset imgedit --subset action --action status
    python scripts/reverse_instruction_delta_rerun/rerun_deltas_sharded.py --dataset imgedit --subset action --action merge
  run 中断后用相同 work_id 和 part 重跑；非分片参数可在 run 时通过模型、workers、
  max_fix_retries、max_image_size 等选项指定。具体选项见 --help。

三个阶段，一次调用里完成：

  1. **单模型 generate reverse** —— 读取 07 已选出的真实目标图 tgt、原图 src，
     参考 forward_info.summary.instruction（src → tgt），生成一条描述
     tgt → src 的反向指令。先看两张实际图片，不机械地否定正向指令。

  2. **多模型 review reverse**（投票式）—— 默认用 3 个强模型独立审查两张图片，
     检查方向、目标状态、编辑覆盖、主体与空间指代、自足性和无关内容保持，
     逐点投票决定 pass/fail，并合并所有模型的 note，给 fix 阶段提供诊断。

  3. **单模型 fix reverse**（循环）—— 按审查意见和两张图片修改反向指令，
     改完后重新跑 review 验证，最多修改 N 次。达到上限仍未通过时，
     保留最后指令、审查结果和原因，标记 fail，不作为合格训练指令。

**输入**：07 的 04_loop_generate_until_pass 输出 JSONL。
目标图取 select_edited_image_info.best_qualified 第一项索引对应的
target_image_info.candidates 图片；没有合格候选时不处理，不回退到 best。
原图取 --input_image_dir 与 --image_key 字段拼成的路径。
传给模型的图片顺序始终为 [tgt, src]：tgt 是反向编辑的输入，src 是希望恢复的结果。

**注意**：只生成、审查和修改文本，不生成或修改图片，也不要求已有反向指令。
每次 review 均调用完整的模型列表，任何模型运行失败都记为 error，不当作反对票。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，
    不调 VLM 直接原样写出（不新增 reverse_info）
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过
  - forward_info.summary.forward_verdict != "pass" 或正向指令为空的，跳过
  - 07/04 最终状态或选图状态不是 accepted，或没有可定位的 best_qualified 目标图的，跳过

输出到 --output_file：原记录 + reverse_info（最终反向指令的完整状态）。
**不删记录**，reverse 是否合格看 reverse_info.summary.reverse_verdict。
pass 表示审查通过，fail 表示达到修改上限仍未通过。
只有 pass 可以作为合格训练指令；运行异常由主线程记录并原样写出，不新增 reverse_info。
新一批 prepare 只复用 reverse pass；reverse fail 会进入新批次重跑并从本轮 fix #1 开始。
同一批次 run 时，已得到 pass/fail 的记录作为该批次 checkpoint 恢复，避免重复处理。

reverse_info 结构：
  {
    "src_path": "原图路径",
    "tgt_path": "合格目标图路径",
    "forward_instruction": "正向指令",
    "summary": {
      "instruction": "最终反向指令",
      "reverse_verdict": "pass" | "fail",
      "fix_attempts": 0~N,
      "overwritten_steps": [...],
      "dropped": [...],
      "reason": "...",
      # fail 时额外字段：
      "fail_type": "...",
      "final_fail_reasons": [...]
    },
    "generate_info": {初稿生成结果},
    "judge_info": {完整的 review 结果，包含 review_history},
    "fix_info": {完整的 fix 结果，没有修改时为 None},
    "interactions": [本样本的模型交互记录]
  }

    cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction
    python3 -m src.01_judge_and_fix_reverse \\
        --input_file       /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/04_loop_generate_until_pass/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --image_key        real_image_ref \\
        --input_image_dir  /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \\
        --generator_engine gpt-6-sol-tiantoken \\
        --review_models    gpt-6.2-sol-tiantoken,MiniMax-M3.1-Flash,gemini-3.8-flash \\
        --fix_model        gpt-6-sol-tiantoken \\
        --max_fix_retries  3 \\
        --min_short_side   1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --output_file      /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction/outputs/judge_and_fix_reverse/pico-banana-400k/pico/sft/hc_labeled.jsonl
"""
import argparse
import fcntl
import hashlib
import json
import logging
import math
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
import sys as _image_path_sys
_image_path_sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from image_paths import resolve_image_path

try:
    from .llm_client.llm_client import call_mllm_refine
    from .llm_client.interaction_logger import InteractionLogger
    from .reverse_prompts import (
        GENERATE_REVERSE_PROMPT,
        JUDGE_REVERSE_PROMPT,
        FIX_REVERSE_INSTRUCTION_PROMPT,
    )
except ImportError:
    # Direct execution of this temporary copy from the 08 project root.
    _module_root = Path(__file__).resolve().parents[2]
    _image_path_sys.path.insert(0, str(_module_root))
    from src.llm_client.llm_client import call_mllm_refine
    from src.llm_client.interaction_logger import InteractionLogger
    from src.reverse_prompts import (
        GENERATE_REVERSE_PROMPT,
        JUDGE_REVERSE_PROMPT,
        FIX_REVERSE_INSTRUCTION_PROMPT,
    )

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 默认模型配置
# 以下模型选择依据和实测记录来自 06 的 forward 流程，08 沿用配置；不代表 reverse 已实测。
# ----------------------------------------------------------------
# Review 模型：3 个强模型投票（避免 2 个模型 1:1 平局）
# ⚠️ 不要随便换模型！某些模型在空间方向判断（left/right）上非常不可靠。
# 测试过的模型（test case: pico_sft_206205_v0 方向错误检测）：
#   ✓ gpt-5.6-sol:       准确识别方向错误，判断稳定可靠
#   ✓ gemini-3.8-flash:  准确识别方向错误，成本效益好
#   ✓ claude-opus-5:     判断最详细，能区分真正的方向错误 vs 参考系混淆
#   ✗ MiniMax-M3:        方向判断不可靠，把错误的"viewer's right"判断为正确
#   ✗ qwen3.5-flash:     同样把方向错误判断为正确
#   ✗ glm-5.3-flash:     判断不准确，降低投票准确性
# ----------------------------------------------------------------
DEFAULT_REVIEW_MODELS = ["gpt-6-sol", "MiniMax-M3.1-Flash", "deepseek-v4.1-flash"]
# DEFAULT_REVIEW_MODELS = ["gpt-5.6-sol", "claude-opus-5", "gemini-4-argon"]

# ----------------------------------------------------------------
# Fix 模型：单个中等模型 + 多轮重试
# 理念：Review 强 + Fix 弱（有反馈循环兜底）> Review 弱 + Fix 强
#
# 测试过的 Fix 模型（pico all 数据集，29 条需要 review 的记录）：
#   ✓ gemini-3.8-flash:  修复效率 100%（9 条需修复，全部 1 次成功）
#                        关键 case（pico_sft_237277_v0 因果矛盾）1 次修复成功
#                        第 1 轮识别问题更全面（9/29 需修复 vs MiniMax 7/29）
#                        价格便宜（flash 级别）
#
#   ✗ MiniMax-M3:        修复效率 85.7%（7 条需修复，1 条需要 2 次）
#                        关键 case 需要 2 次修复（第 1 次改得不彻底）
#                        第 1 轮判断较宽松（可能漏掉问题）
#                        价格相同但质量略差
#
#   ✗ gpt-5.6-luna:      倾向于"换措辞"而非"真正改动作或结果"
#                        看到 FIX OPTIONS 但不执行，只是重新表述
#
# 结论：gemini-3.8-flash 在修复质量、效率、成本上都优于其他候选模型。
# ----------------------------------------------------------------
DEFAULT_FIX_MODEL = "gemini-3.8-flash"
# DEFAULT_FIX_MODEL = "gemini-4-argon"



# ---------------------------------------------------------------------------
# JSONL 工具函数（与 06 的 01/02/03/04 共享同一套约定）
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
    """检查记录是否有完整的 reverse_info 字段。

    完整的定义：
      - 有 reverse_info 和 summary，且结构正确
      - summary 包含 instruction 和 reverse_verdict
      - 仅 reverse_verdict == "pass" 可以跨批次复用；fail 和 error 进入新待处理批次
    """
    if not isinstance(r, dict):
        return False

    # 必须有 reverse_info（最终反向指令的完整状态）
    if "reverse_info" not in r:
        return False
    reverse_info = r["reverse_info"]
    if not reverse_info or not isinstance(reverse_info, dict):
        return False

    # 必须有 summary 字段和最终指令、审查结论
    if "summary" not in reverse_info:
       return False
    summary = reverse_info["summary"]
    if not summary or not isinstance(summary, dict):
        return False
    if not ("instruction" in summary and "reverse_verdict" in summary):
        return False

    return summary["reverse_verdict"] == "pass"


def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_aesthetic_portrait, log_stats=True):
    """筛选满足阈值的记录
    必须 image_in_taxonomy.in_taxonomy is True；缺失、待检查、错误、失败均筛除。

    沿用 06 的筛选条件：
      - is_human_centric = True（布尔值，来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（01 的分类结果）
      - is_portrait = True（02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（02 的美感分）
      - image_in_taxonomy.in_taxonomy is True（03 的结果）

    08 额外要求：
      - forward_verdict == "pass"，且正向 instruction 非空
      - 07/04 final_status 和选图 status 均为 accepted
      - best_qualified 第一项能对应到目标图片（不使用 best）

    返回：
      - passed_records: 满足所有条件的记录
      - filtered_out_records: 不满足条件的记录（原样保留）
      - stats: 统计信息 dict
    """
    passed_records = []
    filtered_out_records = []
    stats = {
        "fail_upstream_drop": 0,
        "fail_body_visual_region": 0,
        "total": len(input_records), "fail_human_centric": 0, "fail_short_side": 0, "fail_aesthetic_clip": 0,
        "fail_in_taxonomy": 0, "fail_is_portrait": 0, "fail_aesthetic_portrait": 0, "passed": 0,
        "fail_forward": 0, "fail_instruction": 0, "fail_evaluation": 0, "fail_target": 0,
    }

    for r in input_records:
        # 07 的终态 drop 记录保留在输出中，但不进入反向指令生成。
        if isinstance(r.get("pipeline_drop"), dict):
            stats["fail_upstream_drop"] += 1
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
        # 在之前的筛选条件上增加 03 的输出条件。
        elif (not isinstance(r.get("image_in_taxonomy"), dict)
              or r["image_in_taxonomy"].get("in_taxonomy") is not True):
            stats["fail_body_visual_region"] += 1
            filtered_out_records.append(r)

        # 检查 06 的正向指令最终是否通过（达到上限仍 fail 的不能继续处理）
        elif r.get("forward_info", {}).get("summary", {}).get("forward_verdict") != "pass":
            stats["fail_forward"] += 1
            filtered_out_records.append(r)
        # 检查正向 instruction，供反向生成参考
        elif not get_revised_forward_instruction(r):
            stats["fail_instruction"] += 1
            filtered_out_records.append(r)
        # 运行失败不等于正常未选中，不进入反向生成
        elif ((r.get("loop_edited_image_info") or {}).get("final_status") != "accepted"
              or (r.get("select_edited_image_info") or {}).get("status") != "accepted"):
            stats["fail_evaluation"] += 1
            filtered_out_records.append(r)
        # 只处理 best_qualified 对应的目标图
        elif not get_best_qualified_target_image_path(r):
            stats["fail_target"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    if log_stats:
        log.info("身体可见区域检查未通过/缺失：%d 条", stats["fail_body_visual_region"])
        log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美学 %d，分类 %d，肖像判断 %d，VLM美感 %d）",
                 stats["passed"], len(filtered_out_records), stats["fail_human_centric"],
                 stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
                 stats["fail_is_portrait"], stats["fail_aesthetic_portrait"])

        log.info("反向指令条件：正向未通过 %d，无正向指令 %d，上游未 accepted %d，无合格目标图 %d",
                 stats["fail_forward"], stats["fail_instruction"],
                 stats["fail_evaluation"], stats["fail_target"])

    return passed_records, filtered_out_records, stats


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）

    已有输出且 has_complete_field 判定完整时，复用已有输出。
    没有已有输出，或已有输出不完整、运行失败时，使用当前输入待处理。
    """
    has_complete_results = []
    to_process_records = []

    for r in input_records:
        uid = r[uid_key]
        if uid in completed_uid2info_dict and has_complete_field(completed_uid2info_dict[uid]):
            # 已有且完整，直接复用输出中的整条记录，不重复 review/fix。
            previous = completed_uid2info_dict[uid]
            reverse = previous["reverse_info"]
            # uid 相同也可能重新选过目标图或修改过正向指令。
            if (reverse.get("tgt_path") != get_best_qualified_target_image_path(r)
                    or reverse.get("forward_instruction") != get_revised_forward_instruction(r)
                    or previous.get("real_image_ref") != r.get("real_image_ref")):
                to_process_records.append(r)
                continue
            has_complete_results.append({**r, "reverse_info": reverse})
        else:
            # 需要处理（输出中不存在，或 reverse_info 尚未完整），使用输入记录。
            to_process_records.append(r)
    return has_complete_results, to_process_records


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

# 08 使用具体指令和图片生成、审查反向指令，并非纯图片判断。
# 同一数据集内 uid 不跨 subset 重复，跨 subset UID 扫描无复用收益，且重复加载整条记录浪费内存。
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
#                 # 冗余过滤（复制自 01，在 03 里不影响正确性但也不必要）：
#                 # filter_records 已经把 in_taxonomy=false 的记录挡在 to_process_records 之外，
#                 # has_complete_field 只检查 reverse_info 是否正常结算，不代替这里的分类筛选。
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
    如果存在相同的 uid，以 first_class_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------

def get_revised_forward_instruction(record):
    instruction = ((record.get("forward_info") or {}).get("summary") or {}).get("instruction")
    return instruction if isinstance(instruction, str) and instruction.strip() else None


def get_best_qualified_target_image_path(record):
    """只取 best_qualified 第一项对应的候选，不使用 best。"""
    qualified = (record.get("select_edited_image_info") or {}).get("best_qualified")
    candidates = (record.get("target_image_info") or {}).get("candidates")
    if not isinstance(qualified, list) or not qualified or not isinstance(candidates, list):
        return None
    index = qualified[0]
    if type(index) is not int or not 0 <= index < len(candidates):
        return None
    candidate = candidates[index]
    path = candidate.get("image_path") if isinstance(candidate, dict) else None
    return path if isinstance(path, str) and path.strip() else None




# ===========================================================================
# 业务逻辑：生成反向指令 + 多模型 review + 单模型 fix
# ===========================================================================

# ---------------------------------------------------------------------------
# 1. 初稿返回结构校验（只检查字段，不重新判断指令语义）
# ---------------------------------------------------------------------------

def make_generate_reverse_verifier():
    """校验反向初稿及逐项源/目标状态清单。"""
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        ins = json_obj.get("instruction")
        if not isinstance(ins, str) or not ins.strip():
            return False, None, "'instruction' must be a non-empty string"
        reason = json_obj.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return False, None, "'reason' must be a non-empty string"

        states = json_obj.get("restored_state")
        if not isinstance(states, list):
            return False, None, "'restored_state' must be a list, one entry per concrete change"
        for i, e in enumerate(states):
            if not isinstance(e, dict):
                return False, None, "restored_state[{0}] must be an object".format(i)
            if type(e.get("edit_id")) is not int or e["edit_id"] != i + 1:
                return False, None, (
                    "restored_state edit_id values must be consecutive integers starting at 1")
            for k in ("edit", "in_source", "in_target"):
                if not isinstance(e.get(k), str) or not e[k].strip():
                    return False, None, (
                        "restored_state[{0}].{1} must be a non-empty string".format(i, k))

        return True, json_obj, None

    return _verify


# ---------------------------------------------------------------------------
# 2. 生成反向指令（06 已有正向指令，08 需要先生成反向初稿）
# ---------------------------------------------------------------------------

def generate_reverse_instruction(instruction, image_paths, generator_engine, interaction_logger,
                                 max_image_size=None):
    """生成一次 tgt → src 的反向初稿及逐项源/目标状态清单。"""
    prompt = GENERATE_REVERSE_PROMPT.format(forward_instruction=instruction)
    return call_mllm_refine(
        prompt=prompt,
        image_paths=image_paths,
        engine=generator_engine,
        post_verification_func=make_generate_reverse_verifier(),
        interaction_logger=interaction_logger,
        logger_stage="generate_reverse",
        max_image_size=max_image_size,
    )


# ---------------------------------------------------------------------------
# 3. 多模型 review reverse（逐点投票，图片顺序为 tgt、src）
# ---------------------------------------------------------------------------

# 每个具体编辑的四项判定；不是固定的抽象编辑清单。
REVERSE_CHECK_FIELDS = ("present", "grounded", "workable", "matches_source")


def build_judge_prompt(instruction, reverse_instruction, restored_state):
    """各模型接收同一份具体编辑清单，每轮独立审查当前指令。"""
    return JUDGE_REVERSE_PROMPT.format(
        forward_instruction=instruction, reverse_instruction=reverse_instruction,
        restored_state=json.dumps(restored_state, ensure_ascii=False, indent=2))


def verify_judge_reverse_response(json_obj, restored_state=None,
                                  reverse_instruction=None, **kwargs):
    """沿用 06/03 的 grounding 规则，增加逐项状态和方向证据校验。"""
    if not isinstance(json_obj, dict):
        return False, None, "expected a JSON object"
    if not isinstance(restored_state, list) or not isinstance(reverse_instruction, str):
        return False, None, "judge verifier requires restored_state and reverse_instruction"
    g = json_obj.get("grounding")
    # 与 06/03 一样，接受单个对象并规范化为单条列表。
    if isinstance(g, dict):
        g = [g]
        json_obj["grounding"] = g
    if not isinstance(g, list) or len(g) != len(restored_state):
        return False, None, "'grounding' must report every supplied edit_id exactly once, in order"

    instruction_words = " ".join(reverse_instruction.split())
    for i, (e, expected) in enumerate(zip(g, restored_state)):
        if not isinstance(e, dict):
            return False, None, "grounding[{0}] must be an object".format(i)
        if (type(e.get("edit_id")) is not int or e["edit_id"] != expected["edit_id"]
                or e.get("edit") != expected["edit"]):
            return False, None, "grounding[{0}] must keep the supplied edit_id and edit label".format(i)
        for key in REVERSE_CHECK_FIELDS:
            if not isinstance(e.get(key), bool):
                return False, None, "grounding[{0}].{1} must be true or false".format(i, key)
        for key in ("in_target", "in_source", "ends_at", "looked_for", "note"):
            if not isinstance(e.get(key), str) or not e[key].strip():
                return False, None, "grounding[{0}].{1} must contain concrete evidence".format(i, key)
        if e["ends_at"].strip().lower() in ("a", "a'", "source", "target", "in_source", "in_target"):
            return False, None, "'ends_at' must describe the resulting state, not name an image/state label"
        clause = e.get("reverse_clause")
        if not isinstance(clause, str):
            return False, None, "grounding[{0}].reverse_clause must be a string (empty if omitted)".format(i)
        if clause.strip() and " ".join(clause.split()) not in instruction_words:
            return False, None, "grounding[{0}].reverse_clause must quote the current reverse instruction".format(i)
        if not e["matches_source"] and e["grounded"]:
            return False, None, "matches_source=false requires grounded=false for the same edit"
        if not clause.strip() and not e["matches_source"] and e["workable"]:
            return False, None, "an omitted required reversal must have workable=false"
        # 参考 06/03：存在且 grounded 时必须说明位置和大小；否则允许空值。
        for key in ("where", "how_big"):
            if not isinstance(e.get(key), str):
                return False, None, "grounding[{0}].{1} must be a string".format(i, key)
            if e["present"] and e["grounded"] and not e[key].strip():
                return False, None, "grounding[{0}].{1} must be filled in words".format(i, key)

    issues = json_obj.get("other_issues")
    reasons = json_obj.get("fail_reasons")
    for key, value in (("other_issues", issues), ("fail_reasons", reasons)):
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
            return False, None, "'{0}' must be a list of non-empty strings (use [] if none)".format(key)
    failed_edits = sum(not all(e[key] for key in REVERSE_CHECK_FIELDS) for e in g)
    expected_verdict = "fail" if failed_edits or issues else "pass"
    if json_obj.get("verdict") != expected_verdict:
        return False, None, "verdict must agree with all per-edit checks and other_issues"
    if len(reasons) != failed_edits + len(issues):
        return False, None, "fail_reasons must contain one reason per failing edit and per other_issue"
    return True, json_obj, None


def judge_single_model(instruction, reverse_instruction, restored_state, image_paths,
                       model, interaction_logger, attempt, max_image_size=None):
    """用单个模型逐项判定当前 reverse 指令。"""
    return call_mllm_refine(
        prompt=build_judge_prompt(instruction, reverse_instruction, restored_state),
        image_paths=image_paths,
        engine=model,
        temperature=0.0,
        post_verification_func=verify_judge_reverse_response,
        kwargs={"restored_state": restored_state, "reverse_instruction": reverse_instruction},
        interaction_logger=interaction_logger,
        logger_stage="judge_reverse",
        logger_round_info={"attempt": attempt},
        max_image_size=max_image_size,
    )




def judge_reverse_with_ensemble(instruction, reverse_instruction, restored_state, image_paths,
                                review_models, interaction_logger, attempt, max_image_size=None):
    """多模型投票式 review，逐项汇总，结构与 06/04 的 ensemble 函数一致。"""
    model_results = []
    for model in review_models:
        judge_info = judge_single_model(
            instruction, reverse_instruction, restored_state, image_paths,
            model, interaction_logger, attempt, max_image_size=max_image_size)
        model_results.append({"model": model, **judge_info})

    if not model_results:
        raise ValueError("reverse review requires at least one model result")
    n_models = len(model_results)
    merged_grounding = []
    for i, item in enumerate(restored_state):
        entries = [result["grounding"][i] for result in model_results]
        if any(entry["edit_id"] != item["edit_id"] for entry in entries):
            raise ValueError("review edit_id does not match the shared inventory")
        merged = {"edit_id": item["edit_id"], "edit": item["edit"]}
        counts = {key: sum(e[key] for e in entries) for key in REVERSE_CHECK_FIELDS}
        merged.update({key: counts[key] > n_models / 2 for key in REVERSE_CHECK_FIELDS})
        merged["vote_distribution"] = {
            key: "{0}/{1}".format(counts[key], n_models) for key in REVERSE_CHECK_FIELDS}
        # 文本证据不投票，也不选某个模型的描述冒充共同结论。
        for key in ("in_source", "in_target", "reverse_clause", "ends_at",
                    "looked_for", "where", "how_big", "note"):
            merged[key] = "\n".join(
                "[{0}] {1}".format(result["model"], entry[key])
                for result, entry in zip(model_results, entries) if entry[key])
        merged_grounding.append(merged)

    # 清单外的实际漏项/多余动作另行检查，避免具体编辑均通过就忽略其他错误。
    issue_votes = sum(bool(result["other_issues"]) for result in model_results)
    other_issues_failed = issue_votes > n_models / 2
    issues = ["[{0}] {1}".format(result["model"], issue)
              for result in model_results for issue in result["other_issues"]]
    fail_reasons = []
    fail_type = None
    for e in merged_grounding:
        failed = [key for key in REVERSE_CHECK_FIELDS if not e[key]]
        if failed:
            fail_reasons.append("edit {0} ({1}): {2}".format(
                e["edit_id"], e["edit"], ", ".join(failed)))
            if any(key in failed for key in ("present", "grounded", "matches_source")):
                fail_type = "instruction_problem"
            elif fail_type is None:
                fail_type = "ambiguous"
    if other_issues_failed:
        fail_reasons.append("Other required reversals or unsupported actions failed majority review")
        fail_type = "instruction_problem"
    return {
        "verdict": "fail" if fail_reasons else "pass",
        "restored_state": restored_state,
        "grounding": merged_grounding,
        "other_issues": issues,
        "other_issues_failed": other_issues_failed,
        "other_issues_vote_distribution": "{0}/{1}".format(issue_votes, n_models),
        "fail_reasons": fail_reasons,
        "fail_type": fail_type,
        "model_votes": model_results,
    }


# ---------------------------------------------------------------------------
# 4. Fix reverse（只读取当前轮综合诊断，返回完整修改后的指令）
# ---------------------------------------------------------------------------

def build_fix_prompt(instructions, instruction, judge_info):
    """沿用 06/03 的完整改写方式；不把历史审查传给 fix。"""
    if len(instructions) == 1:
        edit_text = instructions[0]
    else:
        edit_text = "(a sequence of {0} steps applied in order)\n{1}".format(
            len(instructions),
            "\n".join("     step {0}: {1}".format(j + 1, step)
                      for j, step in enumerate(instructions)))
    current_review = {key: judge_info[key] for key in (
        "verdict", "grounding", "other_issues", "other_issues_failed",
        "other_issues_vote_distribution", "fail_reasons", "model_votes")}
    return FIX_REVERSE_INSTRUCTION_PROMPT.format(
        forward_instruction=instruction, reverse_instruction=edit_text,
        targets=json.dumps(judge_info["restored_state"], ensure_ascii=False, indent=2),
        judge_text=json.dumps(current_review, ensure_ascii=False, indent=2))


def verify_fix_reverse_response(json_obj, n_steps=None, original_steps=None, **kwargs):
    """Validate reverse-fix JSON and calculate changed from the actual result."""
    if json_obj is None:
        return False, None, "response is None or unparseable"
    if not isinstance(json_obj, dict):
        return False, None, (
            "expected a JSON object, got {0}".format(type(json_obj).__name__))
    if n_steps is None or not isinstance(original_steps, list) or not original_steps:
        return False, None, "fix verifier requires n_steps and original_steps"

    ins = json_obj.get("instruction")
    if not isinstance(ins, str) or not ins.strip():
        return False, None, "'instruction' must be a non-empty string"

    ov = json_obj.get("overwritten_steps")
    if not isinstance(ov, list):
        return False, None, (
            "'overwritten_steps' must be a list (use [] when nothing was cancelled out)")
    for s in ov:
        if isinstance(s, bool) or not isinstance(s, int) or not 1 <= s <= n_steps:
            return False, None, (
                "'overwritten_steps' contains {0!r}; must be 1-based step "
                "numbers within 1..{1}".format(s, n_steps))
    if len(set(ov)) != len(ov):
        return False, None, "'overwritten_steps' must not contain duplicate step numbers"
    if n_steps == 1 and ov:
        return False, None, (
            "this edit has a single step, so 'overwritten_steps' must be []")

    dropped = json_obj.get("dropped")
    if not isinstance(dropped, list):
        return False, None, "'dropped' must be a list (empty if nothing dropped)"
    if any(not isinstance(item, str) or not item.strip() for item in dropped):
        return False, None, "each 'dropped' entry must be a non-empty string with its reason"

    reason = json_obj.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return False, None, "'reason' must be a non-empty string explaining the change"

    side_checks = json_obj.get("side_checks")
    if not isinstance(side_checks, list):
        return False, None, "'side_checks' must be a list (empty when no side needs checking)"
    side_fields = ("thing", "instruction_said", "judge_said", "you_see", "agrees")
    for i, check in enumerate(side_checks):
        if not isinstance(check, dict):
            return False, None, "side_checks[{0}] must be an object".format(i)
        for key in side_fields:
            if key not in check:
                return False, None, "side_checks[{0}] is missing '{1}'".format(i, key)
        for key in side_fields[:-1]:
            if not isinstance(check[key], str):
                return False, None, "side_checks[{0}].{1} must be a string".format(i, key)
        if not isinstance(check["agrees"], bool):
            return False, None, "side_checks[{0}].agrees must be true or false".format(i)
        for key in ("thing", "instruction_said", "you_see"):
            if not check[key].strip():
                return False, None, "side_checks[{0}].{1} must not be empty".format(i, key)

    # changed is computed in code, not accepted from the model.
    json_obj["changed"] = (
        n_steps > 1
        or ins.strip() != original_steps[0].strip()
        or bool(dropped)
    )
    return True, json_obj, None


def fix_reverse_instruction(instructions, instruction, image_paths, judge_info,
                            fix_model, interaction_logger, attempt, max_image_size=None):
    """用单个模型改写 reverse 指令。"""
    return call_mllm_refine(
        prompt=build_fix_prompt(instructions, instruction, judge_info),
        image_paths=image_paths,
        engine=fix_model,
        temperature=0.0,
        post_verification_func=verify_fix_reverse_response,
        kwargs={"n_steps": len(instructions), "original_steps": instructions},
        interaction_logger=interaction_logger,
        logger_stage="fix_reverse",
        logger_round_info={"attempt": attempt},
        max_image_size=max_image_size,
    )


# ---------------------------------------------------------------------------
# 5. 主流程：生成 reverse → review → fix（循环）
# ---------------------------------------------------------------------------

def process_one_record(uid, src_image_path, tgt_image_path, instruction,
                       generator_engine, review_models, fix_model, max_fix_retries,
                       existing_reverse_info=None, max_image_size=None):
    """
    处理单条记录：生成 reverse → 多模型 review → 单模型 fix（循环）

    参数：
      - uid: 记录 ID
      - instruction: 正向指令（src → tgt），仅供生成和审查参考，不会被修改
      - src_image_path: 原图，反向编辑希望得到的结果
      - tgt_image_path: best_qualified 选出的图片，反向编辑的输入
      - generator_engine: 反向初稿生成模型
      - review_models: review 模型列表
      - fix_model: fix 模型
      - max_fix_retries: 最大 fix 次数（不含原始 review）

    返回：reverse_info（失败抛异常）

    reverse_info 结构：
      {
        "summary": {
          "instruction": "最终指令",
          "reverse_verdict": "pass" | "fail",
          "fix_attempts": 0~N,
          "overwritten_steps": [...],  # 从 fix_info 提取
          "dropped": [...],            # 从 fix_info 提取
          "reason": "...",
          # fail 时额外字段：
          "fail_type": "...",
          "final_fail_reasons": [...]
        },
        "judge_info": {完整的 review 结果},
        "fix_info": {完整的 fix 结果, 如果 fix_attempts > 0},
        "generate_info": {反向初稿生成结果},
        "src_path": 原图路径,
        "tgt_path": 合格目标图路径,
        "forward_instruction": 正向指令,
        "interactions": [本样本的交互记录]
      }

    流程设计（max_fix_retries=3 的例子）：
      attempt=0:
        → review(原始指令) ← 唯一一次 review 原始指令
        → pass: fix_attempts=0, break ✓
        → fail: 继续

      attempt=1:
        → fix #1
        → review(fix #1 后的指令)
        → pass: fix_attempts=1, break ✓
        → fail: 检查是否达到上限（attempt >= max_fix_retries）
            → 是: fix_attempts=1, verdict=fail, break
            → 否: 继续

      attempt=2:
        → fix #2
        → review(fix #2 后的指令)
        → pass: fix_attempts=2, break ✓
        → fail: 检查是否达到上限（attempt >= max_fix_retries）
            → 是: fix_attempts=2, verdict=fail, break
            → 否: 继续

      attempt=3:
        → fix #3
        → review(fix #3 后的指令)
        → pass: fix_attempts=3, break ✓
        → fail: 检查是否达到上限（attempt >= max_fix_retries）
            → 是: fix_attempts=3, verdict=fail, break ✓
            → 否: 继续（但已经到上限了）

    注意：先根据 [tgt, src] 生成一次反向初稿，再沿用 06 的 review/fix 流程。
    review_history 保存在 judge_info 内；不修改输入参数，只返回新增字段。
    运行异常交给 main 捕获，原记录仍会写出。
    """
    log.info("→ %s", uid)

    prior_summary = (existing_reverse_info or {}).get("summary") or {}
    # A rerun starts a fresh review/fix attempt budget. Older calls remain in
    # interactions for traceability, while this summary counts only this run.
    prior_fix_attempts = 0
    review_history = []
    interaction_logger = InteractionLogger()  # 每条记录独立，交互随 reverse_info 一起返回
    image_paths = [tgt_image_path, src_image_path]

    # =========================================================================
    # 准备：根据两张实际图片和正向指令生成反向初稿
    # =========================================================================
    prior_summary = (existing_reverse_info or {}).get("summary") or {}
    prior_generate_info = (existing_reverse_info or {}).get("generate_info") or {}
    prior_instruction = prior_summary.get("instruction")
    prior_restored_state = prior_generate_info.get("restored_state")
    can_reuse_prior_instruction = isinstance(prior_instruction, str) and bool(prior_instruction.strip())
    if can_reuse_prior_instruction:
        if not isinstance(prior_restored_state, list) or not prior_restored_state:
            prior_restored_state = ((existing_reverse_info or {}).get("judge_info") or {}).get("restored_state")
        if not isinstance(prior_restored_state, list) or not prior_restored_state:
            for interaction in (existing_reverse_info or {}).get("interactions") or []:
                if not isinstance(interaction, dict):
                    continue
                parsed = interaction.get("parsed_result")
                if interaction.get("stage") == "generate_reverse" and isinstance(parsed, dict):
                    prior_restored_state = parsed.get("restored_state")
                    if isinstance(prior_restored_state, list) and prior_restored_state:
                        break
        can_reuse_prior_instruction = isinstance(prior_restored_state, list) and bool(prior_restored_state)

    if can_reuse_prior_instruction:
        log.info("  [%s] 复用已有 reverse instruction，跳过 generate，直接 review", uid)
        generate_info = prior_generate_info
        if not generate_info:
            generate_info = {"instruction": prior_instruction,
                             "reason": "reused existing reverse instruction",
                             "restored_state": prior_restored_state}
        else:
            generate_info = {**generate_info, "restored_state": prior_restored_state}
        instructions = [prior_instruction]
        restored_state = prior_restored_state
    else:
        if isinstance(prior_instruction, str) and prior_instruction.strip():
            log.warning("  [%s] Existing reverse instruction has no restored_state; regenerate reverse draft", uid)
        log.info("  [%s] generate reverse（用 %s）...", uid, generator_engine)
        generate_info = generate_reverse_instruction(
            instruction, image_paths, generator_engine, interaction_logger,
            max_image_size=max_image_size)
        instructions = [generate_info["instruction"]]
        restored_state = generate_info["restored_state"]

    def all_interactions():
        # A rerun keeps only this run's interactions.
        return interaction_logger.get_all_records()

    # =========================================================================
    # 阶段 0：review 原始指令
    # =========================================================================
    log.info("  [%s] review 原始指令（%d 个模型）...", uid, len(review_models))

    judge_info = judge_reverse_with_ensemble(
        instruction, instructions[0], restored_state, image_paths, review_models, interaction_logger, 0,
        max_image_size=max_image_size
    )

    # 记录第 0 轮历史
    review_history.append({
        "attempt": 0,
        "is_original": True,
        "instruction": instructions[0] if len(instructions) == 1 else " ".join(instructions),
        "ensemble_verdict": judge_info["verdict"],
        "ensemble_grounding": judge_info["grounding"],
        "ensemble_other_issues_failed": judge_info["other_issues_failed"],
        "ensemble_other_issues": judge_info["other_issues"],
        "model_votes": judge_info["model_votes"]
    })

    # 【情况一】不需要修改
    if judge_info["verdict"] == "pass":
        log.info("  [%s] 原始指令通过 review", uid)
        judge_info["review_history"] = review_history
        reverse_info = {
            "summary": {
                "instruction": instructions[0] if len(instructions) == 1 else " ".join(instructions),
                "reverse_verdict": "pass",
                "fix_attempts": prior_fix_attempts,
                "overwritten_steps": [],
                "dropped": [],
                "reason": "existing reverse instruction passed re-review"
            },
            "judge_info": judge_info,
            "fix_info": None  # 没有执行 fix
        }
        reverse_info.update(
            src_path=src_image_path, tgt_path=tgt_image_path,
            forward_instruction=instruction, generate_info=generate_info,
            interactions=all_interactions())
        return reverse_info

    # 不允许修改时，保留初次 review 的结论，避免返回未定义结果。
    if max_fix_retries <= prior_fix_attempts:
        judge_info["review_history"] = review_history
        reverse_info = {
            "summary": {
                "instruction": instructions[0],
                "reverse_verdict": "fail",
                "fix_attempts": prior_fix_attempts,
                "overwritten_steps": [],
                "dropped": [],
                "reason": "still failed after re-review; fix attempt limit=%d" % max_fix_retries,
                "fail_type": judge_info["fail_type"],
                "final_fail_reasons": judge_info["fail_reasons"],
            },
            "judge_info": judge_info,
            "fix_info": None,
        }
        reverse_info.update(
            src_path=src_image_path, tgt_path=tgt_image_path,
            forward_instruction=instruction, generate_info=generate_info,
            interactions=all_interactions())
        return reverse_info

    # =========================================================================
    # 阶段 1+：原始指令 fail，进入 fix 循环
    # =========================================================================
    log.info("  [%s] 原始指令未通过，进入 fix 循环...", uid)

    current_instructions = instructions

    for attempt in range(1, max_fix_retries + 1):
        # 1. 执行 fix
        log.info("  [%s] fix #%d（用 %s）...", uid, attempt, fix_model)
        fix_result = fix_reverse_instruction(
            current_instructions, instruction, image_paths, judge_info,
            fix_model, interaction_logger, attempt, max_image_size=max_image_size
        )

        log.info("  [%s] fix #%d 完成: %s", uid, attempt,
                 fix_result["instruction"][:80] + "..." if len(fix_result["instruction"]) > 80
                 else fix_result["instruction"])
        if fix_result.get("dropped"):
            log.info("    丢弃: %s", fix_result["dropped"])

        current_instructions = [fix_result["instruction"]]

        # 2. review fix 后的指令
        log.info("  [%s] review fix #%d 后的指令（%d 个模型）...", uid, attempt, len(review_models))
        judge_info = judge_reverse_with_ensemble(
            instruction, current_instructions[0], restored_state, image_paths,
            review_models, interaction_logger, attempt, max_image_size=max_image_size
        )

        # 记录这一轮的历史
        review_history.append({
            "attempt": attempt,
            "is_original": False,
            "instruction": current_instructions[0],
            "ensemble_verdict": judge_info["verdict"],
            "ensemble_grounding": judge_info["grounding"],
            "ensemble_other_issues_failed": judge_info["other_issues_failed"],
            "ensemble_other_issues": judge_info["other_issues"],
            "model_votes": judge_info["model_votes"]
        })

        # 3. 判断结果
        # 【情况二】需要修改 + 成功了
        if judge_info["verdict"] == "pass":
            log.info("  [%s] fix #%d 后通过 review", uid, attempt)
            judge_info["review_history"] = review_history
            reverse_info = {
                "summary": {
                    "instruction": current_instructions[0],
                    "reverse_verdict": "pass",
                    "fix_attempts": attempt,
                    "overwritten_steps": fix_result.get("overwritten_steps", []),
                    "dropped": fix_result.get("dropped", []),
                    "reason": "passed after {0} fix attempt(s)".format(attempt)
                },
                "judge_info": judge_info,
                "fix_info": fix_result
            }
            break
        else:
            log.info("  [%s] fix #%d 后仍未通过: %s", uid, attempt, judge_info["fail_reasons"])

            # 4. 检查是否达到上限
            # 【情况三】需要修改 + 失败了
            if attempt >= max_fix_retries:
                log.info("  [%s] 达到 fix 上限（%d 次），停止", uid, max_fix_retries)
                judge_info["review_history"] = review_history
                reverse_info = {
                    "summary": {
                        "instruction": current_instructions[0],
                        "reverse_verdict": "fail",
                        "fail_type": judge_info["fail_type"],
                        "fix_attempts": attempt,
                        "final_fail_reasons": judge_info["fail_reasons"],
                        "overwritten_steps": fix_result.get("overwritten_steps", []),
                        "dropped": fix_result.get("dropped", []),
                        "reason": "failed after {0} fix attempt(s)".format(attempt)
                    },
                    "judge_info": judge_info,
                    "fix_info": fix_result
                }
                break

    reverse_info.update(
        src_path=src_image_path, tgt_path=tgt_image_path,
        forward_instruction=instruction, generate_info=generate_info,
        interactions=all_interactions())
    return reverse_info


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def dataset_paths(dataset, subset):
    project = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit")
    stage07 = project / "src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/04_loop_generate_until_pass"
    stage08 = project / "src/dataset_collection/C_image_processing/08_generate_reverse_instruction/outputs/01_judge_and_fix_reverse"
    image_root = project / "data/source_image_download"
    if dataset == "pico":
        if subset not in {"sft", "preference", "multi-turn"}:
            raise ValueError("pico subset must be sft, preference, or multi-turn")
        rel = Path("pico-banana-400k") / "pico" / subset
        image_dir = image_root / "pico_download/outputs/source_images"
    elif dataset == "imgedit":
        rel = Path("imgedit") / "imgedit" / subset
        image_dir = image_root / "imgedit_download/outputs"
    elif dataset == "omniedit_original":
        rel = Path("omniedit_original") / subset
        image_dir = image_root / "omniedit_original_download"
    elif dataset == "gie":
        rel = Path("gpt-image-edit-1.5m") / subset
        if subset.startswith("omniedit/"):
            image_dir = image_root / "omniedit_original_download"
        else:
            image_dir = image_root / "gpt_image_1_5m_download/outputs/source_images" / subset.split("/")[0]
    else:
        raise ValueError(f"unknown dataset: {dataset}")
    return stage07 / rel / "hc_labeled.jsonl", stage08 / rel / "hc_labeled.jsonl", image_dir


def reverse_tgt_path(record):
    reverse = record.get("reverse_info")
    path = reverse.get("tgt_path") if isinstance(reverse, dict) else None
    return path if isinstance(path, str) and path.strip() else None


def main():
    ap = argparse.ArgumentParser(description="07/04 tgt-path delta rerun using the 08/01 pipeline")
    ap.add_argument("--dataset", required=True, choices=("pico", "imgedit", "omniedit_original", "gie"))
    ap.add_argument("--subset", required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--image_key", default="real_image_ref")
    # ap.add_argument("--generator_engine", default="gpt-6-sol-tiantoken")
    ap.add_argument("--generator_engine", default="deepseek-v4.1-flash-1214")
    ap.add_argument("--review_models", default="qwen3.8-flash,gemini-3.8-flash,gpt-6.2-sol-tiantoken")
    # ap.add_argument("--review_models", default="MiniMax-M3.1-Flash,gemini-3.8-flash,gpt-6.2-sol-tiantoken")
    # ap.add_argument("--review_models", default="qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6.2-sol-tiantoken")
    # ap.add_argument("--fix_model", default="gpt-6-sol-tiantoken")
    ap.add_argument("--fix_model", default="deepseek-v4.1-flash-1214")
    ap.add_argument("--max_fix_retries", type=int, default=4)
    ap.add_argument("--min_short_side", type=int, default=512)
    ap.add_argument("--min_aesthetic_clip", type=float, default=5.5)
    ap.add_argument("--min_aesthetic_portrait", type=int, default=7)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--max_shards", type=int, default=15,
                    help="长子数据集最多并行分片数；待处理量较小时自动使用单片")
    args = ap.parse_args()

    input_path, output_path, images_dir = dataset_paths(args.dataset, args.subset)
    if not input_path.is_file():
        raise FileNotFoundError(input_path)
    if not output_path.is_file():
        raise FileNotFoundError(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    review_models = [m.strip() for m in args.review_models.split(",") if m.strip()]
    if not review_models:
        raise ValueError("--review_models 不能为空")

    # Index existing 08 records by UID and byte offset, as in 08/01.
    existing_offsets = {}
    existing_file = output_path.open("rb")
    while True:
        offset = existing_file.tell()
        line = existing_file.readline()
        if not line:
            break
        if line.strip():
            record = json.loads(line)
            if "uid" in record:
                existing_offsets[record["uid"]] = offset
    log.info("输出文件已有 %d 条记录", len(existing_offsets))

    timestamp = int(time.time())
    out_path_tmp = Path(f"{output_path}.tmp_{timestamp}")
    input_count = filtered_count = reused_count = 0
    todo_records = []
    input_uids = set()

    # Scan authoritative 07/04. Filtered rows are copied exactly. Eligible rows
    # are reused only when the existing 08 tgt_path equals current best_qualified[0].
    with input_path.open("rb") as fin, out_path_tmp.open("w", encoding="utf-8") as fout:
        while True:
            line = fin.readline()
            if not line:
                break
            if not line.strip():
                continue
            record = json.loads(line)
            input_count += 1
            uid = record.get("uid")
            if uid is not None:
                input_uids.add(uid)
            _, filtered, _ = filter_records(
                [record], args.min_short_side, args.min_aesthetic_clip,
                args.min_aesthetic_portrait, log_stats=False)
            if filtered:
                filtered_count += 1
                fout.write(json.dumps(record, ensure_ascii=False) + "\n")
                continue

            current_tgt = get_best_qualified_target_image_path(record)
            previous = None
            previous_offset = existing_offsets.get(uid)
            if previous_offset is not None:
                existing_file.seek(previous_offset)
                previous = json.loads(existing_file.readline())
            previous_reverse = (previous or {}).get("reverse_info")
            previous_verdict = ((previous_reverse or {}).get("summary") or {}).get("reverse_verdict")
            if (previous is not None and isinstance(previous_reverse, dict)
                    and reverse_tgt_path(previous) == current_tgt
                    and previous_verdict == "pass"):
                output_record = dict(record)
                output_record["reverse_info"] = previous_reverse
                fout.write(json.dumps(output_record, ensure_ascii=False) + "\n")
                reused_count += 1
            else:
                prior_reverse_info = previous_reverse
                todo_records.append((record, prior_reverse_info if isinstance(prior_reverse_info, dict) else None))
        fout.flush()
        os.fsync(fout.fileno())
    existing_file.close()
    log.info("读入 %d 条记录；筛掉 %d，复用 %d，需要处理 %d",
             input_count, filtered_count, reused_count, len(todo_records))
    if args.workers < 1 or args.max_shards < 1:
        raise ValueError("--workers 和 --max_shards 必须为正整数")
    shard_count = 1 if len(todo_records) <= args.workers else min(
        args.max_shards, math.ceil(len(todo_records) / args.workers))
    log.info("分片计划：待处理 %d 条 -> %d 片；每片 workers=%d，最多并发约 %d 条",
             len(todo_records), shard_count, args.workers, shard_count * args.workers)

    if not args.execute:
        out_path_tmp.unlink(missing_ok=True)
        log.info("Dry run only; no output was changed. Add --execute to call models and write output.")
        return

    # Replace the temporary scan output before appending model results, matching
    # the two-phase write style of 08/01.
    os.replace(str(out_path_tmp), output_path)
    log.info("开始处理 %d 条记录...", len(todo_records))
    counters = {"reverse_pass": 0, "reverse_fail": 0, "reverse_fixed": 0, "error": 0}
    shards = [todo_records[index::shard_count] for index in range(shard_count)]
    log.info("分片：待处理 %d 条 -> %d 片；每片 workers=%d，最多并发约 %d 条",
             len(todo_records), shard_count, args.workers, shard_count * args.workers)
    write_lock = threading.Lock()
    progress_lock = threading.Lock()
    completed_total = [0]

    def run_shard(shard_index, shard_records):
        shard_counters = {"reverse_pass": 0, "reverse_fail": 0, "reverse_fixed": 0, "error": 0}
        log.info("[分片 %02d/%02d] 开始处理 %d 条", shard_index + 1, shard_count, len(shard_records))
        with output_path.open("a", encoding="utf-8") as fout:
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = {}

                def collect_done(done):
                    for fut in done:
                        original_r = futures.pop(fut)
                        try:
                            reverse_info = fut.result()
                            original_r["reverse_info"] = reverse_info
                            summary = reverse_info["summary"]
                            if summary["reverse_verdict"] == "pass":
                                shard_counters["reverse_pass" if summary["fix_attempts"] == 0 else "reverse_fixed"] += 1
                            else:
                                shard_counters["reverse_fail"] += 1
                            result = "reverse %s（fix %d 次）" % (summary["reverse_verdict"], summary["fix_attempts"])
                        except Exception as exc:
                            shard_counters["error"] += 1
                            result = "处理失败：%s" % exc
                        with progress_lock:
                            completed_total[0] += 1
                            completed = completed_total[0]
                        with write_lock:
                            fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                            fout.flush()
                        log.info("[%d/%d] [分片 %02d/%02d] %s: %s", completed, len(todo_records),
                                 shard_index + 1, shard_count, original_r.get("uid"), result)

                for record, prior_reverse_info in shard_records:
                    fut = pool.submit(
                        process_one_record,
                        uid=record["uid"],
                        src_image_path=str(resolve_image_path(images_dir, record[args.image_key])),
                        tgt_image_path=get_best_qualified_target_image_path(record),
                        instruction=get_revised_forward_instruction(record),
                        generator_engine=args.generator_engine,
                        review_models=review_models,
                        fix_model=args.fix_model,
                        max_fix_retries=args.max_fix_retries,
                        existing_reverse_info=prior_reverse_info,
                    )
                    futures[fut] = record
                    if len(futures) >= 2 * args.workers:
                        done, _ = wait(futures, return_when=FIRST_COMPLETED)
                        collect_done(done)
                while futures:
                    done, _ = wait(futures, return_when=FIRST_COMPLETED)
                    collect_done(done)
        log.info("[分片 %02d/%02d] 完成：初稿 pass %d，fix 后 pass %d，fail %d，错误 %d",
                 shard_index + 1, shard_count, shard_counters["reverse_pass"],
                 shard_counters["reverse_fixed"], shard_counters["reverse_fail"], shard_counters["error"])
        return shard_counters

    with ThreadPoolExecutor(max_workers=shard_count) as shard_pool:
        shard_futures = [shard_pool.submit(run_shard, index, shard) for index, shard in enumerate(shards)]
        for shard_future in shard_futures:
            shard_counters = shard_future.result()
            for key, value in shard_counters.items():
                counters[key] += value

    log.info("处理完成：reverse 初稿 pass %d，fix 后 pass %d，fix 后仍 fail %d，错误 %d",
             counters["reverse_pass"], counters["reverse_fixed"],
             counters["reverse_fail"], counters["error"])
    log.info("总计写出 %d 条：原样筛掉 %d + 复用 %d + 重跑 %d",
             filtered_count + reused_count + len(todo_records), filtered_count,
             reused_count, len(todo_records))


def file_signature(path):
    stat = Path(path).stat()
    return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


SHARD_FILTER_DEFAULTS = {
    "min_short_side": 512,
    "min_aesthetic_clip": 5.5,
    "min_aesthetic_portrait": 7,
}


def resolve_shard_run_config(args, prepared):
    for key in SHARD_FILTER_DEFAULTS:
        requested = getattr(args, key)
        if requested is not None and requested != prepared[key]:
            raise SystemExit(
                f"Filter --{key} differs from prepare: prepared={prepared[key]!r}, "
                f"requested={requested!r}; use the prepared filter or prepare a new work_id")
        setattr(args, key, prepared[key])
    return {key: getattr(args, key) for key in prepared}


def load_shard_checkpoint(path, expected):
    """Recover this batch's completed records; a fresh prepare queues prior fail results again."""
    completed = {}
    if not path.exists():
        return completed
    valid_lines = []
    truncated_tail = False
    with path.open("rb") as stream:
        for raw in stream:
            if not raw.endswith(b"\n"):
                truncated_tail = True
                break
            if not raw.strip():
                valid_lines.append(raw)
                continue
            try:
                record = json.loads(raw)
            except (ValueError, UnicodeDecodeError) as exc:
                raise SystemExit(f"Invalid checkpoint line in {path}: {exc}") from exc
            uid = record.get("uid")
            if uid not in expected:
                raise SystemExit(f"Checkpoint UID absent from shard input: {uid}")
            source = expected[uid]["record"]
            if ({k: v for k, v in record.items() if k != "reverse_info"}
                    != {k: v for k, v in source.items() if k != "reverse_info"}):
                raise SystemExit(f"Checkpoint record differs from shard input: {uid}")
            reverse = record.get("reverse_info")
            summary = reverse.get("summary") if isinstance(reverse, dict) else None
            if isinstance(summary, dict) and summary.get("reverse_verdict") in ("pass", "fail"):
                completed[uid] = record
            valid_lines.append(raw)
    if truncated_tail:
        repaired = path.with_name(path.name + ".repair")
        with repaired.open("wb") as stream:
            stream.writelines(valid_lines)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(repaired, path)
        log.warning("Discarded incomplete final checkpoint line: %s", path)
    return completed


def sharded_main():
    ap = argparse.ArgumentParser(description="Prepare, run independent 08 delta shards, then merge")
    ap.add_argument("--dataset", required=True, choices=("pico", "imgedit", "omniedit_original", "gie"))
    ap.add_argument("--subset", required=True)
    ap.add_argument("--action", required=True, choices=("prepare", "run", "status", "merge"))
    ap.add_argument("--work_id", default="batch1",
                    help="独立分片批次名；重新 prepare 时换一个名称")
    ap.add_argument("--part", type=int)
    ap.add_argument("--max_shards", type=int, default=15)
    ap.add_argument("--shard_size", type=int, default=1000,
                    help="目标每片待处理记录数；少于此数量时自动使用单片")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max_image_size", type=int, default=None,
                    help="可选：缩放请求图片，使宽高均不超过该值")
    ap.add_argument("--generator_engine", default="gpt-6.1-sol-tiantoken")
    # ap.add_argument("--generator_engine", default="deepseek-v4.1-flash-1214")
    # ap.add_argument("--review_models", default="qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6.2-sol-tiantoken")
    ap.add_argument("--review_models", default="qwen3.8-flash,gemini-3.8-flash,gpt-6.1-sol-tiantoken")
    # ap.add_argument("--review_models", default="gemini-3.8-flash,MiniMax-M3.1-Flash,gpt-6.2-sol-tiantoken")
    ap.add_argument("--fix_model", default="gpt-6.1-sol-tiantoken")
    # ap.add_argument("--fix_model", default="deepseek-v4.1-flash-1214")
    ap.add_argument("--max_fix_retries", type=int, default=4)
    ap.add_argument("--min_short_side", type=int, default=None,
                    help="prepare default: 512; run inherits the prepared filter")
    ap.add_argument("--min_aesthetic_clip", type=float, default=None,
                    help="prepare default: 5.5; run inherits the prepared filter")
    ap.add_argument("--min_aesthetic_portrait", type=int, default=None,
                    help="prepare default: 7; run inherits the prepared filter")
    args = ap.parse_args()
    if args.action == "prepare":
        for key, default in SHARD_FILTER_DEFAULTS.items():
            if getattr(args, key) is None:
                setattr(args, key, default)
    if args.workers < 1 or args.max_shards < 1 or args.shard_size < 1:
        ap.error("--workers, --max_shards, and --shard_size must be positive")
    input_path, output_path, images_dir = dataset_paths(args.dataset, args.subset)
    if not input_path.is_file() or not output_path.is_file():
        raise FileNotFoundError(f"Need both authoritative 07 input and current 08 output: {input_path}, {output_path}")
    if not args.work_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in args.work_id):
        ap.error("--work_id may contain only letters, numbers, underscore, and hyphen")
    work_root = (Path(__file__).resolve().parent / "work" / args.dataset /
                 args.subset.replace("/", "__") / args.work_id)
    manifest_path = work_root / "manifest.json"
    config = {k: getattr(args, k) for k in (
        "workers", "generator_engine", "review_models", "fix_model", "max_fix_retries",
        "min_short_side", "min_aesthetic_clip", "min_aesthetic_portrait")}

    if args.action == "prepare":
        if manifest_path.exists() or work_root.exists():
            raise SystemExit(f"Work directory already exists: {work_root}; use a new temporary work directory or remove/archive it first")
        work_root.mkdir(parents=True)
        old_offsets = {}
        with output_path.open("rb") as old_file:
            while True:
                off = old_file.tell(); raw = old_file.readline()
                if not raw: break
                if raw.strip():
                    old = json.loads(raw)
                    if old.get("uid") is not None: old_offsets[old["uid"]] = off
        todo = []
        rerun_fail_count = 0
        counts = {"input": 0, "filtered": 0, "reused": 0, "rerun": 0}
        base_path = work_root / "base.jsonl"
        with input_path.open("rb") as source, output_path.open("rb") as old_file, base_path.open("wb") as base:
            for raw in source:
                if not raw.strip(): continue
                record = json.loads(raw); counts["input"] += 1
                _, filtered, _ = filter_records([record], args.min_short_side,
                    args.min_aesthetic_clip, args.min_aesthetic_portrait, log_stats=False)
                if filtered:
                    counts["filtered"] += 1
                    base.write(raw if raw.endswith(b"\n") else raw+b"\n")
                    continue
                uid = record.get("uid"); previous = None
                off = old_offsets.get(uid)
                if off is not None:
                    old_file.seek(off); previous = json.loads(old_file.readline())
                previous_reverse = (previous or {}).get("reverse_info")
                current_tgt = get_best_qualified_target_image_path(record)
                old_verdict = ((previous_reverse or {}).get("summary") or {}).get("reverse_verdict")
                if (isinstance(previous_reverse, dict) and reverse_tgt_path(previous) == current_tgt
                        and old_verdict == "pass"):
                    out_record = dict(record); out_record["reverse_info"] = previous_reverse
                    base.write((json.dumps(out_record, ensure_ascii=False)+"\n").encode())
                    counts["reused"] += 1
                else:
                    base.write(raw if raw.endswith(b"\n") else raw+b"\n")
                    todo.append({"record": record,
                                 "existing_reverse_info": previous_reverse if isinstance(previous_reverse, dict) else None})
                    counts["rerun"] += 1
                    if old_verdict == "fail":
                        rerun_fail_count += 1
            base.flush(); os.fsync(base.fileno())
        shard_count = max(1, min(args.max_shards, math.ceil(counts["rerun"] / args.shard_size)))
        shard_inputs = [[] for _ in range(shard_count)]
        for i, item in enumerate(todo): shard_inputs[i % shard_count].append(item)
        for i, records in enumerate(shard_inputs):
            shard_dir = work_root / f"shard_{i:04d}"; shard_dir.mkdir()
            with (shard_dir / "input.jsonl").open("w", encoding="utf-8") as stream:
                for item in records: stream.write(json.dumps(item, ensure_ascii=False)+"\n")
        manifest = {"dataset": args.dataset, "subset": args.subset, "shard_count": shard_count,
                    "counts": counts, "input_file": str(input_path), "output_file": str(output_path),
                    "input_signature": file_signature(input_path), "output_signature": file_signature(output_path),
                    "config": config, "max_shards": args.max_shards,
                    "shard_size": args.shard_size}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
        log.info("Prepared %d independent shards (%d max); records per shard=%s; filtered=%d reused_pass=%d rerun=%d (previous_fail=%d)",
                 shard_count, args.max_shards, [len(x) for x in shard_inputs],
                 counts["filtered"], counts["reused"], counts["rerun"], rerun_fail_count)
        log.info("Work root: %s", work_root)
        return

    if not manifest_path.is_file(): raise SystemExit(f"No manifest; run --action prepare first: {work_root}")
    manifest = json.loads(manifest_path.read_text())
    if manifest["dataset"] != args.dataset or manifest["subset"] != args.subset:
        raise SystemExit("Dataset/subset does not match prepared shards")
    # A restored or moved input can have a new mtime while retaining the exact
    # prepared file size. Do not block checkpoint resume on that metadata change.
    if file_signature(input_path)["size"] != manifest["input_signature"]["size"]:
        raise SystemExit("07/04 input size changed after prepare; inspect the input before resuming")
    output_changed_since_prepare = file_signature(output_path) != manifest["output_signature"]
    if output_changed_since_prepare and args.action != "merge":
        raise SystemExit("08/01 output changed after prepare; inspect differences and prepare a fresh shard set")
    shard_count = manifest["shard_count"]

    if args.action == "status":
        done=[]
        for i in range(shard_count):
            d=work_root/f"shard_{i:04d}"
            if (d/"complete.ok").exists(): done.append(i+1)
        print(f"shards={shard_count} complete={done} pending={[i+1 for i in range(shard_count) if i+1 not in done]} merged={(work_root/'merged.ok').exists()}")
        return

    if args.action == "run":
        if args.part is None or not 1 <= args.part <= shard_count:
            raise SystemExit(f"--part must be between 1 and {shard_count}")
        config = resolve_shard_run_config(args, manifest["config"])
        config["max_image_size"] = args.max_image_size
        d=work_root/f"shard_{args.part-1:04d}"
        lock_fd=os.open(d/"run.lock", os.O_CREAT|os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(lock_fd)
            raise SystemExit(f"Shard {args.part} is already running; stop it before resuming")
        if (d/"complete.ok").exists(): raise SystemExit(f"Shard already complete: {args.part}")
        log.info("Shard %d/%d: generator=%s review=%s fix=%s workers=%d max_fix_retries=%d",
                 args.part, shard_count, args.generator_engine, args.review_models,
                 args.fix_model, args.workers, args.max_fix_retries)
        log.info("Prepared filters: min_short_side=%s min_aesthetic_clip=%s min_aesthetic_portrait=%s",
                 args.min_short_side, args.min_aesthetic_clip, args.min_aesthetic_portrait)
        shard_input=d/"input.jsonl"; shard_output=d/"results.jsonl"; tmp=Path(str(shard_output)+".tmp")
        items=[json.loads(line) for line in shard_input.open() if line.strip()]
        expected={}
        for item in items:
            uid=item["record"].get("uid")
            if uid is None or uid in expected:
                raise SystemExit(f"Missing or duplicate shard input UID: {uid}")
            expected[uid]=item
        if shard_output.exists() and tmp.exists():
            finished=load_shard_checkpoint(shard_output, expected)
            if len(finished)!=len(items):
                raise SystemExit(f"Final result is incomplete in {d}; inspect before resuming")
            (d/"complete.ok").write_text(str(len(items))+"\n")
            log.info("Shard %d/%d already has all %d results; restored completion marker",
                     args.part, shard_count, len(items))
            os.close(lock_fd)
            return
        if shard_output.exists():
            os.replace(shard_output, tmp)
        saved=load_shard_checkpoint(tmp, expected)
        remaining=[item for item in items if item["record"]["uid"] not in saved]
        log.info("Shard %d/%d: recovered %d completed records, remaining %d",
                 args.part, shard_count, len(saved), len(remaining))
        (d/"run_config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2)+"\n")
        errors=0; completed=len(saved)
        with tmp.open("a",encoding="utf-8") as out, ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures={}
            def collect(done):
                nonlocal completed,errors
                for future in done:
                    item=futures.pop(future); record=item["record"]; completed+=1
                    try:
                        record["reverse_info"]=future.result()
                        sm=record["reverse_info"]["summary"]
                        if sm["reverse_verdict"] not in ("pass", "fail"):
                            raise ValueError(f"Incomplete reverse verdict: {sm['reverse_verdict']}")
                        saved[record["uid"]]=record
                        log.info("[%d/%d] %s: reverse %s（fix %d 次）",completed,len(items),record.get("uid"),sm["reverse_verdict"],sm["fix_attempts"])
                    except Exception as exc:
                        errors+=1; log.error("[%d/%d] %s 处理失败：%s",completed,len(items),record.get("uid"),exc)
                    out.write(json.dumps(record,ensure_ascii=False)+"\n")
                    out.flush();os.fsync(out.fileno())
            for item in remaining:
                r=item["record"]
                fut=pool.submit(process_one_record,uid=r["uid"],
                    src_image_path=str(resolve_image_path(images_dir,r["real_image_ref"])),
                    tgt_image_path=get_best_qualified_target_image_path(r),
                    instruction=get_revised_forward_instruction(r),
                    generator_engine=args.generator_engine,
                    review_models=[x.strip() for x in args.review_models.split(",") if x.strip()],
                    fix_model=args.fix_model,max_fix_retries=args.max_fix_retries,
                    existing_reverse_info=item.get("existing_reverse_info"),
                    max_image_size=args.max_image_size)
                futures[fut]=item
                if len(futures)>=2*args.workers:
                    done,_=wait(futures,return_when=FIRST_COMPLETED);collect(done)
            while futures:
                done,_=wait(futures,return_when=FIRST_COMPLETED);collect(done)
            out.flush();os.fsync(out.fileno())
        if errors:
            raise SystemExit(
                f"Shard had {errors} model errors; completed records are saved. "
                "Re-run this work_id to retry incomplete/error records; prepare a new work_id "
                "to rerun records whose reverse_verdict is fail.")
        if len(saved)!=len(items):
            raise SystemExit(f"Shard incomplete: saved {len(saved)} of {len(items)}")
        finalizing=Path(str(shard_output)+".finalizing")
        with finalizing.open("w",encoding="utf-8") as out:
            for item in items:
                out.write(json.dumps(saved[item["record"]["uid"]],ensure_ascii=False)+"\n")
            out.flush();os.fsync(out.fileno())
        os.replace(finalizing,shard_output)
        (d/"complete.ok").write_text(str(len(items))+"\n")
        log.info("Shard %d/%d complete: %d records",args.part,shard_count,len(items))
        os.close(lock_fd)
        return

    if args.action == "merge":
        results={}
        for i in range(shard_count):
            d=work_root/f"shard_{i:04d}"
            if not (d/"complete.ok").is_file(): raise SystemExit(f"Shard {i+1} is incomplete")
            expected_uids={json.loads(line)["record"].get("uid") for line in (d/"input.jsonl").open() if line.strip()}
            shard_uids=set()
            for line in (d/"results.jsonl").open():
                if line.strip():
                    record=json.loads(line);uid=record.get("uid")
                    if uid in results: raise SystemExit(f"Duplicate shard result UID: {uid}")
                    shard_uids.add(uid)
                    results[uid]=record
            if shard_uids != expected_uids:
                raise SystemExit(f"Shard {i+1} result UIDs differ from its input: missing={len(expected_uids-shard_uids)} unexpected={len(shard_uids-expected_uids)}")
        expected=manifest["counts"]["rerun"]
        if len(results)!=expected: raise SystemExit(f"Shard results mismatch: expected {expected}, got {len(results)}")
        if output_changed_since_prepare:
            # Allow a changed formal output only when its differences from the
            # prepared base are confined to UIDs completed by these shards.
            base=work_root/"base.jsonl"
            base_offsets={};base_uids=set()
            with base.open("rb") as stream:
                while True:
                    offset=stream.tell();raw=stream.readline()
                    if not raw:break
                    if raw.strip():
                        row=json.loads(raw);uid=row.get("uid")
                        if uid is None or uid in base_offsets:raise SystemExit(f"Invalid/duplicate UID in prepared base: {uid}")
                        base_offsets[uid]=offset;base_uids.add(uid)
            seen=set();changed_reverse=0
            with output_path.open("rb") as current,base.open("rb") as base_stream:
                for raw in current:
                    if not raw.strip():continue
                    row=json.loads(raw);uid=row.get("uid")
                    if uid not in base_offsets:raise SystemExit(f"Current 08 output has UID absent from prepared base: {uid}")
                    if uid in seen:raise SystemExit(f"Duplicate UID in current 08 output: {uid}")
                    seen.add(uid)
                    base_stream.seek(base_offsets[uid]);prepared=json.loads(base_stream.readline())
                    current_without_reverse=dict(row);current_reverse=current_without_reverse.pop("reverse_info",None)
                    prepared_without_reverse=dict(prepared);prepared_reverse=prepared_without_reverse.pop("reverse_info",None)
                    if current_without_reverse!=prepared_without_reverse:
                        raise SystemExit(f"Non-reverse fields changed after prepare for UID {uid}; merge stopped")
                    if current_reverse!=prepared_reverse:
                        if uid not in results:raise SystemExit(f"Reverse data changed after prepare outside this shard batch: {uid}")
                        changed_reverse+=1
            missing=base_uids-seen
            if not missing.issubset(results):
                raise SystemExit(f"Current 08 output is missing UIDs outside completed shards: {len(missing-results)}")
            log.info("08 输出变化已核验：仅待处理 UID 发生 reverse_info 变化/缺行（变化 %d，缺行 %d）",
                     changed_reverse,len(missing))
        tmp=Path(str(output_path)+f".tmp_merge_{int(time.time())}")
        with (work_root/"base.jsonl").open() as base,tmp.open("w",encoding="utf-8") as out:
            for line in base:
                record=json.loads(line)
                result=results.get(record.get("uid"))
                if result is not None: record=result
                out.write(json.dumps(record,ensure_ascii=False)+"\n")
            out.flush();os.fsync(out.fileno())
        os.replace(tmp,output_path)
        (work_root/"merged.ok").write_text(str(len(results))+"\n")
        log.info("Merged %d shard records into %s",len(results),output_path)


if __name__ == "__main__":
    sharded_main()
