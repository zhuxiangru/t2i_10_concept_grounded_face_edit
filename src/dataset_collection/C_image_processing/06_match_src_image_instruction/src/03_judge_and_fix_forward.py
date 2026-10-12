# encoding=utf-8
"""多模型投票式 review + 单模型 fix，循环直到 forward 指令在源图 A 上能落地。

两个阶段，一次调用里完成：

  1. **多模型 review forward**（投票式）—— 用 3 个强模型各自独立判定
     forward 指令在 A 上的 grounding + workability，逐点投票决定 pass/fail，
     并合并所有模型的 note，给 fix 阶段提供最全面的诊断。

  2. **单模型 fix forward**（循环）—— 用 1 个中等模型按综合诊断改写
     forward 指令，改完后重新跑多模型 review 验证，最多循环 N 轮。

**注意**：reverse 指令的生成移到编辑后（需要看到真实的编辑结果 A'），
不在本步骤生成。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，
    不调 VLM 直接原样写出（不加 forward_info）
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过

输出到 --output_file：原记录 + forward_info（最终 forward 指令的完整状态）。
**不删记录**，forward 改没改成功看 forward_info.summary.forward_verdict。

forward_info 结构：
  {
    "summary": {
      "instruction": "最终指令",
      "forward_verdict": "pass" | "fail",
      "fix_attempts": 0~N,
      "overwritten_steps": [...],
      "dropped": [...],
      "reason": "...",
      # fail 时额外字段：
      "fail_type": "...",
      "final_fail_reasons": [...]
    },
    "judge_info": {完整的 review 结果，包含 review_history},
    "fix_info": {完整的 fix 结果, 如果 fix_attempts > 0}
  }

    python3 -m src.03_judge_and_fix_forward \\
        --input_file       outputs/02_judge_image_quality/.../hc_labeled.jsonl \\
        --image_key        real_image_ref \\
        --input_image_dir  .../pico_download/outputs/source_images \\
        --review_models    gpt-5.4,claude-opus-5,gemini-2.0 \\
        --fix_model        gpt-4o \\
        --max_fix_retries  3 \\
        --min_short_side 512 \\
        --min_aesthetic_clip 5.0 \\
        --min_aesthetic_portrait 6 \\
        --output_file      outputs/03_judge_and_fix_forward/.../hc_labeled.jsonl
"""
import argparse
import copy
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import os
import time

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import (
    JUDGE_VALID_INSTRUCTION_PROMPT,
    FIX_INVALID_INSTRUCTION_PROMPT,
    TAXONOMY
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 默认模型配置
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
DEFAULT_REVIEW_MODELS = ["gpt-5.6-sol", "claude-opus-5", "gemini-3.8-flash"]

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


# ---------------------------------------------------------------------------
# JSONL 工具函数（复用 03 的约定）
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
    existing_records = load_jsonl_records(filepath)
    existing_values = {}
    for item in existing_records:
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
    """检查记录是否有完整的 forward_info 字段

    完整的定义：
      - 有 forward_info 且结构正确
      - forward_info.summary.forward_verdict == "pass"（只有 pass 才算完成，fail 的需要重新处理）
    """
    if not isinstance(r, dict):
        return False

    # 必须有 forward_info（最终 forward 指令的完整状态）
    if "forward_info" not in r:
        return False
    forward_info = r["forward_info"]
    if not forward_info or not isinstance(forward_info, dict):
        return False

    # 必须有 summary 字段
    if "summary" not in forward_info:
        return False
    summary = forward_info["summary"]
    if not summary or not isinstance(summary, dict):
        return False
    if not ("instruction" in summary and "forward_verdict" in summary):
        return False

    # 只有 pass 才算完成
    if summary.get("forward_verdict") != "pass":
        return False

    return True


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）

    修复逻辑：
      - 如果 existing 存在但不完整，检查是否已被标记为终态失败：
        1. in_taxonomy=False（Pre-check 失败）
        2. forward_verdict="fail"（fix 达到上限后的终态失败）
      - 若是终态失败，将其作为"已完成"处理（使用输出文件版本），避免重复调用
    """
    has_complete = []
    to_process = []

    for r in input_records:
        uid = r.get(uid_key)
        if not uid:
            to_process.append(r)
            continue

        existing = completed_uid2info_dict.get(uid)
        if existing and has_complete_field(existing):
            # 已有且完整（forward_verdict == "pass"），用输出文件中的版本
            has_complete.append(existing)
        elif existing and existing.get("classify_info", {}).get("in_taxonomy") is False:
            # Pre-check 失败的终态记录（in_taxonomy=False），不应重新处理
            # 使用输出文件中的版本（保留失败标记），避免重复调用 Pre-check
            has_complete.append(existing)
        elif existing and existing.get("forward_info", {}).get("summary", {}).get("forward_verdict") == "fail":
            # fix 达到上限后的终态失败（forward_verdict="fail"），不应重新处理
            # 使用输出文件中的版本（保留失败状态），避免重复调用 review + fix 循环
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整且非终态失败）
            to_process.append(r)

    return has_complete, to_process


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

def load_subset_seen_uid2info_map(own_path, scan_root):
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
                # 冗余过滤（复制自 01，在 03 里不影响正确性但也不必要）：
                # filter_records 已经把 in_taxonomy=false 的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 judge_info 而把它们重新打回差集。
                if not (r.get("classify_info") or {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1

        log.info("  读整个subset 产出 %s（收下 %d 条，跳过判 fail 的 %d 条，累计 %d 个键）",
                 p, n, n_skip, len(seen_map))

    return seen_map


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
# 筛选工具函数（复用 03 的逻辑）
# ---------------------------------------------------------------------------

def pre_check_image_suitability(records, image_dir, image_key, precheck_engine):
    """Pre-check: 对需要特定身体部位的类别，提前用 VLM 检查图片是否包含要求的身体部位。

    不合格的记录标记 classify_info.in_taxonomy = False，下次重跑时会被 filter_records 直接筛掉。

    Args:
        records: 待检查的记录列表
        image_dir: 图片目录
        image_key: 记录中存图片文件名的字段
        precheck_engine: pre-check 使用的模型（独立配置，可以和 review/fix 模型不同）

    Returns:
        suitable_records: 通过 pre-check 的记录
        unsuitable_records: 未通过 pre-check 的记录（已修改 classify_info.in_taxonomy = False）
    """
    # 从 TAXONOMY 提取每个类别的 input_requirements
    CATEGORY_REQUIREMENTS = {
        cat: info.get("input_requirements", "")
        for cat, info in TAXONOMY.items()
        if isinstance(info, dict) and "input_requirements" in info
    }

    suitable = []
    unsuitable = []

    log.info("Pre-check: 使用模型 %s", precheck_engine)
    log.info("Pre-check: 共 %d 条记录", len(records))

    for idx, r in enumerate(records, 1):
        categories = r.get("classify_info", {}).get("categories", [])
        if not categories:
            suitable.append(r)
            continue

        # 收集这条记录涉及的所有类别的要求
        requirements_to_check = []
        for cat_info in categories:
            cat = cat_info.get("category")
            if cat in CATEGORY_REQUIREMENTS:
                requirements_to_check.append((cat, CATEGORY_REQUIREMENTS[cat]))

        if not requirements_to_check:
            # 这条记录的类别都不需要 pre-check
            suitable.append(r)
            continue

        # 执行 pre-check（检查所有相关类别的要求）
        image_path = Path(image_dir) / r[image_key]
        uid = r.get("uid", "unknown")

        log.info(f"[{idx}/{len(records)}] Pre-check: {uid}")

        # 构建 prompt：列出所有要检查的类别要求
        requirement_lines = []
        for i, (cat, req) in enumerate(requirements_to_check, 1):
            requirement_lines.append(f"{i}. {cat}: {req}")
        requirements_text = "\n".join(requirement_lines)

        prompt = f"""Does this photo meet ALL of the following requirements?

REQUIREMENTS
{requirements_text}

Answer 'yes' ONLY if the photo meets EVERY requirement listed above.
Answer 'no' if ANY requirement is not met.

Return JSON:
{{
  "meets_all_requirements": true/false,
  "reason": "brief explanation of what is met or what is missing"
}}"""

        try:
            result = call_mllm_refine(
                prompt=prompt,
                image_paths=[str(image_path)],
                engine=precheck_engine,
                temperature=0.0,
                post_verification_func=lambda json_obj, **kw: (
                    isinstance(json_obj, dict) and "meets_all_requirements" in json_obj,
                    json_obj,
                    "missing 'meets_all_requirements' field"
                )
            )

            if not result.get("meets_all_requirements"):
                # Pre-check fail: 修改 classify_info，踢出体系
                r["classify_info"]["in_taxonomy"] = False
                r["classify_info"]["pre_check_fail_reason"] = result.get("reason", "requirements not met")
                unsuitable.append(r)
            else:
                suitable.append(r)

        except Exception as e:
            log.error(f"Pre-check failed for {r.get('uid')}: {e}")
            # 出错时保守处理：放行，让后续 review 去判
            suitable.append(r)

    return suitable, unsuitable


def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_aesthetic_portrait):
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
      - filtered_out_records: 不满足条件的记录（原样）
      - filter_stats: 统计信息 dict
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
        elif r.get("real_image_ref_info", {}).get("aesthetic_score", 0) < min_aesthetic_clip:
            stats["fail_aesthetic_clip"] += 1
            filtered_out_records.append(r)
        # 检查 in_taxonomy（01 的分类结果）
        elif not (r.get("classify_info") or {}).get("in_taxonomy"):
            stats["fail_in_taxonomy"] += 1
            filtered_out_records.append(r)
        # 检查 is_portrait（02 的判断）
        elif not (r.get("image_info") or {}).get("is_portrait"):
            stats["fail_is_portrait"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_portrait（02 的美感分）
        elif r.get("image_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            stats["fail_aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美学 %d，分类 %d，肖像判断 %d，VLM美感 %d）",
             stats["passed"], len(filtered_out_records), stats["fail_human_centric"],
             stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
             stats["fail_is_portrait"], stats["fail_aesthetic_portrait"])

    return passed_records, filtered_out_records, stats


# ===========================================================================
# 业务逻辑：多模型 review + 单模型 fix + 单模型 generate reverse
# ===========================================================================

# ---------------------------------------------------------------------------
# 1. 多模型 review forward（投票式）
# ---------------------------------------------------------------------------

def build_judge_prompt(instructions, categories):
    """构建 judge prompt（复用原 03 的逻辑）"""
    steps = instructions
    if len(steps) == 1:
        edit_text = steps[0]
    else:
        edit_text = "(a sequence of {0} steps applied in order)\n{1}".format(
            len(steps),
            "\n".join("  step {0}: {1}".format(j + 1, s)
                      for j, s in enumerate(steps)))

    cats = categories
    target_lines = []
    for c in cats:
        cat, sub = c["category"], c["subcategory"]
        details = ""
        for s in TAXONOMY.get(cat, {}).get("subcategories", []):
            if isinstance(s, dict) and s.get("label") == sub:
                details = s.get("details", "")
                break
        target_lines.append("  - {0} / {1}{2}".format(
            cat, sub, " ({0})".format(details) if details else ""))
        req = TAXONOMY.get(cat, {}).get("input_requirements")
        if req:
            target_lines.append("      requires: {0}".format(req))
    targets = "\n".join(target_lines)

    return JUDGE_VALID_INSTRUCTION_PROMPT.format(
        edit_text=edit_text, targets=targets)


def make_judge_verifier(expected_points):
    """校验 judge 回包（复用原 03 的逻辑）"""
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        g = json_obj.get("grounding")
        # 单点编辑时模型偶尔回一个 dict 而不是 1-element list —— 归一化掉。
        if isinstance(g, dict):
            g = [g]
            json_obj["grounding"] = g
        if not isinstance(g, list):
            return False, None, "'grounding' must be a list, one entry per target point"
        if len(g) != expected_points:
            return False, None, (
                "'grounding' has {0} entries but there are {1} target points; "
                "report every point separately".format(len(g), expected_points))

        for i, e in enumerate(g):
            if not isinstance(e, dict):
                return False, None, "grounding[{0}] must be an object".format(i)
            for k in ("category", "subcategory", "looked_for", "present",
                      "grounded", "where", "how_big", "workable"):
                if k not in e:
                    return False, None, (
                        "grounding[{0}] is missing '{1}'".format(i, k))
            for k in ("present", "grounded", "workable"):
                if not isinstance(e[k], bool):
                    return False, None, (
                        "grounding[{0}]: '{1}' must be true or false".format(i, k))
            if not str(e.get("looked_for", "")).strip():
                return False, None, (
                    "grounding[{0}]: 'looked_for' must name the concrete thing you "
                    "searched the photo for".format(i))
            # where / how_big only make sense when the region is actually there.
            if e["present"] and e["grounded"]:
                for k in ("where", "how_big"):
                    if not str(e.get(k, "")).strip():
                        return False, None, (
                            "grounding[{0}]: '{1}' must be filled in, in words — where "
                            "the region sits / how much of the picture it takes up"
                            .format(i, k))
            if not (e["present"] and e["grounded"] and e["workable"]) \
                    and not str(e.get("note", "")).strip():
                return False, None, (
                    "grounding[{0}]: not usable — 'note' must say what you see "
                    "instead".format(i))

        verdict = json_obj.get("verdict")
        if verdict not in ("pass", "fail"):
            return False, None, "'verdict' must be exactly 'pass' or 'fail'"

        reasons = json_obj.get("fail_reasons")
        if not isinstance(reasons, list):
            return False, None, "'fail_reasons' must be a list (empty when passing)"

        # verdict 和逐点结果必须自洽
        all_ok = all(e["present"] and e["grounded"] and e["workable"] for e in g)
        if all_ok and verdict != "pass":
            return False, None, (
                "every point is present, grounded and workable, but verdict is 'fail'")
        if not all_ok and verdict != "fail":
            return False, None, (
                "at least one point is missing, not grounded, or not workable, "
                "but verdict is 'pass'")
        if verdict == "fail" and not reasons:
            return False, None, (
                "verdict is 'fail' but 'fail_reasons' is empty; name what is absent, "
                "what mismatches, or what is unclear for each failing point")

        return True, json_obj, None

    return _verify


def judge_single_model(instructions, categories, image_path, model):
    """用单个模型判定 forward 指令"""
    n_points = len(categories)

    return call_mllm_refine(
        prompt=build_judge_prompt(instructions, categories),
        image_paths=[str(image_path)],
        engine=model,
        temperature=0.0,
        post_verification_func=make_judge_verifier(n_points),
    )


def judge_forward_with_ensemble(instructions, categories, image_path, review_models):
    """
    多模型投票式 review，逐点汇总

    返回：
      - verdict: "pass" / "fail"（overall）
      - grounding: 每个编辑点的综合结果（投票 + 合并 note）
      - fail_reasons: fail 的原因列表
      - model_votes: 每个模型的原始判定（用于 debug）
    """
    # 1. 并发调用多个 review 模型
    model_results = []
    for model in review_models:
        judge_info = judge_single_model(instructions, categories, image_path, model)
        model_results.append({
            "model": model,
            "verdict": judge_info["verdict"],
            "grounding": judge_info["grounding"]
        })

    # 2. 逐点投票
    n_points = len(categories)
    merged_grounding = []

    for i in range(n_points):
        # 收集这个点在各模型的判定
        point_votes = {
            "present": [],
            "grounded": [],
            "workable": [],
            "notes": [],
            "where": [],
            "how_big": [],
            "looked_for": []
        }

        for result in model_results:
            g = result["grounding"][i]
            point_votes["present"].append(g["present"])
            point_votes["grounded"].append(g["grounded"])
            point_votes["workable"].append(g["workable"])
            point_votes["looked_for"].append(g.get("looked_for", ""))
            if g.get("note"):
                point_votes["notes"].append("[{0}] {1}".format(result["model"], g["note"]))
            if g.get("where"):
                point_votes["where"].append("[{0}] {1}".format(result["model"], g["where"]))
            if g.get("how_big"):
                point_votes["how_big"].append("[{0}] {1}".format(result["model"], g["how_big"]))

        # 投票决定（majority）
        present = sum(point_votes["present"]) > len(review_models) / 2
        grounded = sum(point_votes["grounded"]) > len(review_models) / 2
        workable = sum(point_votes["workable"]) > len(review_models) / 2

        # 合并所有模型的描述（给 fix 阶段最全面的信息）
        merged_note = "\n".join(point_votes["notes"]) if point_votes["notes"] else ""
        merged_where = "\n".join(point_votes["where"]) if point_votes["where"] else ""
        merged_how_big = "\n".join(point_votes["how_big"]) if point_votes["how_big"] else ""
        # looked_for 取第一个模型的（通常各模型一致）
        looked_for = point_votes["looked_for"][0] if point_votes["looked_for"] else ""

        merged_grounding.append({
            "category": categories[i]["category"],
            "subcategory": categories[i]["subcategory"],
            "looked_for": looked_for,
            "present": present,
            "grounded": grounded,
            "workable": workable,
            "where": merged_where,
            "how_big": merged_how_big,
            "note": merged_note,
            # 记录投票分布（用于分析模型分歧）
            "vote_distribution": {
                "present": "{0}/{1}".format(sum(point_votes["present"]), len(review_models)),
                "grounded": "{0}/{1}".format(sum(point_votes["grounded"]), len(review_models)),
                "workable": "{0}/{1}".format(sum(point_votes["workable"]), len(review_models))
            }
        })

    # 3. Overall verdict
    all_ok = all(g["present"] and g["grounded"] and g["workable"] for g in merged_grounding)
    final_verdict = "pass" if all_ok else "fail"

    # 4. 生成 fail_reasons 和 fail_type（从 merged_grounding 里提取）
    # fail_type:
    #   "instruction_problem" —— 指令说的对象图里没有，或描述与图不符（改写可以救）
    #   "ambiguous"           —— 指令语义不清（改写可能可以救）
    #   None                  —— verdict = pass
    fail_reasons = []
    fail_type = None
    for g in merged_grounding:
        if not (g["present"] and g["grounded"] and g["workable"]):
            reason = "{0}/{1}: ".format(g["category"], g["subcategory"])
            if not g["present"]:
                reason += "subject not found in image"
                if fail_type is None:
                    fail_type = "instruction_problem"
            elif not g["grounded"]:
                reason += "instruction description does not match the photo"
                if fail_type is None:
                    fail_type = "instruction_problem"
            elif not g["workable"]:
                reason += "instruction is unclear or ambiguous"
                if fail_type is None:
                    fail_type = "ambiguous"
            fail_reasons.append(reason)

    return {
        "verdict": final_verdict,
        "grounding": merged_grounding,
        "fail_reasons": fail_reasons,
        "fail_type": fail_type,       # None / "image_problem" / "instruction_problem"
        "model_votes": model_results  # 保留原始投票，便于分析
    }


# ---------------------------------------------------------------------------
# 2. 单模型 fix forward（按多模型诊断改写）
# ---------------------------------------------------------------------------

def build_fix_prompt(instructions, categories, judge_info):
    """构建 fix prompt，摊开多模型投票后的综合诊断"""
    steps = instructions
    if len(steps) == 1:
        edit_text = steps[0]
    else:
        edit_text = "(a sequence of {0} steps applied in order)\n{1}".format(
            len(steps),
            "\n".join("     step {0}: {1}".format(j + 1, s) for j, s in enumerate(steps)))

    # 目标点带 details
    cats = categories
    target_lines = []
    for c in cats:
        cat, sub = c["category"], c["subcategory"]
        details = ""
        for s in TAXONOMY.get(cat, {}).get("subcategories", []):
            if isinstance(s, dict) and s.get("label") == sub:
                details = s.get("details", "")
                break
        target_lines.append("  - {0} / {1}{2}".format(
            cat, sub, " ({0})".format(details) if details else ""))
    targets = "\n".join(target_lines)

    # 把多模型投票后的综合判定摊给 fix 模型
    lines = ["verdict: {0} (from ensemble of {1} expert models)".format(
        judge_info["verdict"], len(judge_info.get("model_votes", [])))]
    for g in judge_info["grounding"]:
        lines.append(
            "  - {0} / {1}: looked for \"{2}\" -> present={3} ({4}), grounded={5} ({6}), "
            "workable={7} ({8})"
            .format(g["category"], g["subcategory"], g["looked_for"],
                    g["present"], g["vote_distribution"]["present"],
                    g["grounded"], g["vote_distribution"]["grounded"],
                    g["workable"], g["vote_distribution"]["workable"]))
        if g.get("where") or g.get("how_big"):
            lines.append("      where: {0}".format(g.get("where", "")))
            lines.append("      how big: {0}".format(g.get("how_big", "")))
        if g.get("note"):
            lines.append("      what the models see:\n{0}".format(g["note"]))
    for reason in judge_info.get("fail_reasons") or []:
        lines.append("  - FAILED: {0}".format(reason))
    judge_text = "\n".join(lines)

    return FIX_INVALID_INSTRUCTION_PROMPT.format(
        edit_text=edit_text, targets=targets, judge_text=judge_text)


def make_fix_verifier(n_steps, original_steps, expected_points):
    """校验 fix 回包（复用原 04 的逻辑，只要 forward 部分，不要 reverse）"""
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        ins = json_obj.get("instruction")
        if not isinstance(ins, str) or not ins.strip():
            return False, None, "'instruction' must be a non-empty string"

        ov = json_obj.get("overwritten_steps")
        if not isinstance(ov, list):
            return False, None, (
                "'overwritten_steps' must be a list (use [] when nothing was "
                "cancelled out)")
        for s in ov:
            if not isinstance(s, int) or not 1 <= s <= n_steps:
                return False, None, (
                    "'overwritten_steps' contains {0!r}; must be 1-based step "
                    "numbers within 1..{1}".format(s, n_steps))
        if n_steps == 1 and ov:
            return False, None, (
                "this edit has a single step, so 'overwritten_steps' must be []")

        if not isinstance(json_obj.get("dropped"), list):
            return False, None, "'dropped' must be a list (empty if nothing dropped)"
        if not str(json_obj.get("reason", "")).strip():
            return False, None, "'reason' must say what you changed and why"

        # changed 不问模型 —— Python 比一下就知道
        json_obj["changed"] = (
            n_steps > 1
            or json_obj["instruction"].strip() != original_steps[0].strip()
            or bool(json_obj["dropped"])
        )

        return True, json_obj, None

    return _verify


def fix_forward_instruction(instructions, categories, image_path, judge_info, fix_model):
    """用单个模型改写 forward 指令"""
    n_steps = len(instructions)
    n_points = len(categories)

    return call_mllm_refine(
        prompt=build_fix_prompt(instructions, categories, judge_info),
        image_paths=[str(image_path)],
        engine=fix_model,
        temperature=0.0,
        post_verification_func=make_fix_verifier(n_steps, instructions, n_points),
    )


# ---------------------------------------------------------------------------
# 3. 主流程：review → fix（循环）
# ---------------------------------------------------------------------------

def process_one_record(uid, instructions, categories, image_path,
                       review_models, fix_model, max_fix_retries):
    """
    处理单条记录：多模型 review → 单模型 fix（循环）

    参数：
      - uid: 记录 ID
      - instructions: 原始指令列表（不会被修改）
      - categories: classify_info["categories"]（编辑点列表）
      - image_path: 图片路径
      - review_models: review 模型列表
      - fix_model: fix 模型
      - max_fix_retries: 最大 fix 次数（不含原始 review）

    返回：forward_info（失败抛异常）

    forward_info 结构：
      {
        "summary": {
          "instruction": "最终指令",
          "forward_verdict": "pass" | "fail",
          "fix_attempts": 0~N,
          "overwritten_steps": [...],  # 从 fix_info 提取
          "dropped": [...],            # 从 fix_info 提取
          "reason": "...",
          # fail 时额外字段：
          "fail_type": "...",
          "final_fail_reasons": [...]
        },
        "judge_info": {完整的 review 结果},
        "fix_info": {完整的 fix 结果, 如果 fix_attempts > 0}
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

    注意：不修改任何输入参数，只返回新字段的内容
    """
    log.info("→ %s", uid)

    review_history = []  # 收集每轮的判定历史

    # =========================================================================
    # 阶段 0：review 原始指令
    # =========================================================================
    log.info("  [%s] review 原始指令（%d 个模型）...", uid, len(review_models))

    judge_info = judge_forward_with_ensemble(
        instructions, categories, image_path, review_models
    )

    # 记录第 0 轮历史
    review_history.append({
        "attempt": 0,
        "is_original": True,
        "instruction": instructions[0] if len(instructions) == 1 else " ".join(instructions),
        "ensemble_verdict": judge_info["verdict"],
        "ensemble_grounding": judge_info["grounding"],
        "model_votes": judge_info["model_votes"]
    })

    # 【情况一】不需要修改
    if judge_info["verdict"] == "pass":
        log.info("  [%s] 原始指令通过 review", uid)
        judge_info["review_history"] = review_history
        forward_info = {
            "summary": {
                "instruction": instructions[0] if len(instructions) == 1 else " ".join(instructions),
                "forward_verdict": "pass",
                "fix_attempts": 0,
                "overwritten_steps": [],
                "dropped": [],
                "reason": "original instruction passed"
            },
            "judge_info": judge_info,
            "fix_info": None  # 没有执行 fix
        }
        return forward_info

    # =========================================================================
    # 阶段 1+：原始指令 fail，进入 fix 循环
    # =========================================================================
    log.info("  [%s] 原始指令未通过，进入 fix 循环...", uid)

    current_instructions = instructions

    for attempt in range(1, max_fix_retries + 1):
        # 1. 执行 fix
        log.info("  [%s] fix #%d（用 %s）...", uid, attempt, fix_model)
        fix_result = fix_forward_instruction(
            current_instructions, categories, image_path, judge_info, fix_model
        )

        log.info("  [%s] fix #%d 完成: %s", uid, attempt,
                 fix_result["instruction"][:80] + "..." if len(fix_result["instruction"]) > 80
                 else fix_result["instruction"])
        if fix_result.get("dropped"):
            log.info("    丢弃: %s", fix_result["dropped"])

        current_instructions = [fix_result["instruction"]]

        # 2. review fix 后的指令
        log.info("  [%s] review fix #%d 后的指令（%d 个模型）...", uid, attempt, len(review_models))
        judge_info = judge_forward_with_ensemble(
            current_instructions, categories, image_path, review_models
        )

        # 记录这一轮的历史
        review_history.append({
            "attempt": attempt,
            "is_original": False,
            "instruction": current_instructions[0],
            "ensemble_verdict": judge_info["verdict"],
            "ensemble_grounding": judge_info["grounding"],
            "model_votes": judge_info["model_votes"]
        })

        # 3. 判断结果
        # 【情况二】需要修改 + 成功了
        if judge_info["verdict"] == "pass":
            log.info("  [%s] fix #%d 后通过 review", uid, attempt)
            judge_info["review_history"] = review_history
            forward_info = {
                "summary": {
                    "instruction": current_instructions[0],
                    "forward_verdict": "pass",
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
                forward_info = {
                    "summary": {
                        "instruction": current_instructions[0],
                        "forward_verdict": "fail",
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

    return forward_info


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="多模型 review + 单模型 fix forward（循环）")
    # 输入
    ap.add_argument("--input_file", required=True,
                    help="02 判图的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")
    ap.add_argument("--output_scan_root",
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，跨 subset 去重。不传则不去重")
    # 输出
    ap.add_argument("--output_file", required=True)
    # 模型配置
    ap.add_argument("--review_models", default=",".join(DEFAULT_REVIEW_MODELS),
                    help="Review 模型列表（逗号分隔），默认 {0}".format(",".join(DEFAULT_REVIEW_MODELS)))
    ap.add_argument("--fix_model", default=DEFAULT_FIX_MODEL,
                    help="Fix 模型，默认 {0}".format(DEFAULT_FIX_MODEL))
    ap.add_argument("--precheck_engine", type=str, default="gemini-3.8-flash",
                    help="Pre-check 模型：检查图片是否包含类别要求的身体部位（快速拦截）")
    ap.add_argument("--max_fix_retries", type=int, default=3,
                    help="Fix 最大次数（不含原始 review），默认 3")
    # 阈值参数
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="短边 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美感分 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_portrait", type=int, required=True,
                    help="02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑")
    # 并发
    ap.add_argument("--workers", type=int, default=4,
                    help="并发线程数。IO 密集型，4-8 合适；太高容易触发 429")
    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 解析模型列表
    review_models = [m.strip() for m in args.review_models.split(",") if m.strip()]
    if not review_models:
        log.error("--review_models 不能为空")
        raise ValueError("--review_models 不能为空")

    log.info("Review 模型: %s", review_models)
    log.info("Fix 模型: %s", args.fix_model)
    log.info("Fix 最大次数: %d", args.max_fix_retries)

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录", len(input_records))

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    log.info("读取输出文件已有记录...")
    existing_output_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file)
    log.info("输出文件已有 %d 条记录", len(existing_output_uid2info_dict.keys()))
    # 2.2 读取跨 subset 已有记录
    log.info("读取输出文件跨 subset 已有记录...")
    subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    log.info("输出文件跨 subset 已有 %d 条记录", len(subset_seen_uid2info_dict.keys()))
    # 2.3 合并
    merged_output_uid2info_dict = merge_and_deduplicate_uid_dicts(
        first_class_dict=existing_output_uid2info_dict,
        second_class_dict=subset_seen_uid2info_dict)
    # 2.4 拆分交集/差集
    has_complete_results, to_process_records = split_has_complete_and_todo(
        input_records, merged_output_uid2info_dict)
    log.info("需要处理 %d 条记录", len(to_process_records))
    # 2.5 【写文件】写入交集
    log.info("写入交集（已有且完整的记录）...")
    write_new_jsonl_file(out_path_tmp, has_complete_results)
    log.info("已写入交集 %d 条", len(has_complete_results))

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足的原样写出
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process_records,
        args.min_short_side,
        args.min_aesthetic_clip,
        args.min_aesthetic_portrait,
    )
    # 3.2 【写文件】筛掉的原样写出
    log.info("写入没有通过筛选的记录 ...")
    append_new_jsonl_file(out_path_tmp, filtered_out_records)
    log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))

    # 3.3 Pre-check: 检查图片是否包含类别要求的身体部位
    log.info("Pre-check: 检查图片是否包含类别要求的身体部位...")
    suitable_records, unsuitable_records = pre_check_image_suitability(
        passed_records, args.input_image_dir, args.image_key, args.precheck_engine
    )
    log.info("Pre-check 通过 %d 条，不合格 %d 条", len(suitable_records), len(unsuitable_records))

    # 3.4 【写文件】Pre-check 不合格的原样写出（已标记 in_taxonomy=False）
    append_new_jsonl_file(out_path_tmp, unsuitable_records)
    log.info("已写入 pre-check 不合格的记录 %d 条", len(unsuitable_records))

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)

    # 3.5 处理真-差集（suitable_records 替代原来的 passed_records）
    # 统计计数器
    counters = {
        "forward_pass": 0,
        "forward_fail": 0,
        "forward_fixed": 0,
        "error": 0,
    }
    lock = threading.Lock()

    images_dir = Path(args.input_image_dir)
    log.info("开始处理 %d 条记录...", len(suitable_records))
    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(
                            process_one_record,
                            r.get("uid"),
                            r["instructions"],
                            r["classify_info"]["categories"],
                            images_dir / r[args.image_key],
                            review_models, args.fix_model,
                            args.max_fix_retries): r
                      for r in suitable_records}
            for i, fut in enumerate(as_completed(futures), 1):
                original_r = futures[fut]
                try:
                    forward_info = fut.result()

                    # 新增字段：r["forward_info"]
                    original_r["forward_info"] = forward_info

                    # 统计
                    with lock:
                        summary = forward_info["summary"]
                        if summary["forward_verdict"] == "pass":
                            if summary["fix_attempts"] == 0:
                                counters["forward_pass"] += 1
                            else:
                                counters["forward_fixed"] += 1
                        else:
                            counters["forward_fail"] += 1

                        log.info("[%d/%d] %s: forward %s（fix %d 次）",
                                 i, len(suitable_records), original_r.get("uid"),
                                 summary["forward_verdict"], summary["fix_attempts"])

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, len(suitable_records), original_r.get("uid"), e)

                with lock:
                    # 【写文件】不论成功失败都写，保证「不删记录」；
                    # 失败的记录没有 forward_info，续跑时 has_complete_field 会把它打回差集重新处理
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()

    log.info("→ %s", args.output_file)
    log.info("处理完成：forward 原本就 pass %d，fix 后 pass %d，fix 后仍 fail %d，错误 %d",
             counters["forward_pass"], counters["forward_fixed"], counters["forward_fail"],
             counters["error"])
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + pre-check 不合格 %d + 差集 %d",
             len(has_complete_results) + len(filtered_out_records) + len(unsuitable_records) + len(suitable_records),
             len(has_complete_results), len(filtered_out_records), len(unsuitable_records), len(suitable_records))
    if len(input_records) == len(has_complete_results) + len(filtered_out_records) + len(unsuitable_records) + len(suitable_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")
        


if __name__ == "__main__":
    main()
