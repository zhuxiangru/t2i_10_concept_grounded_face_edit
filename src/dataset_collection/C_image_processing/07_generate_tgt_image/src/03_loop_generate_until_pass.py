# encoding=utf-8
"""读 02 的 select_edited_image_info，如果最高分 < 阈值，再生成 M 张，循环直到 pass 或达到上限。

这是附加功能，用于扩展候选图池。策略是"问题 B 选项 3"：
  - 原始指令、生成提示词模板、模型和参数在各轮保持一致
  - 只依赖生成 API 的随机性
  - 每轮生成 M 张 → 判定 → 追加到 target_image_info.candidates
  - 更新 select_edited_image_info（重新选最高分）
  - 最多 N 轮

生成走的是和 01 完全一样的路径（call_image_edit_refine + _verify_generated_image +
盘上缓存 + 原子写图），端点由 --model 经 model_registry 解析，不单独传 base_url / api_key。

新图落在 --gen_pool_dir，这个目录**必须和 01 的 --output_image_dir 分开**：
两边都按 gen<N>.png 编号，混在一个目录里 01 下次跑会把 03 生成的图当成自己的候选收走。

输入：02 的产物（含 select_edited_image_info）
输出：原记录 + 更新后的 target_image_info + select_edited_image_info + loop_edited_image_info

    python3 -m src.03_loop_generate_until_pass \\
        --input_file  .../02_.../hc_labeled.jsonl \\
        --input_image_dir .../images \\
        --gen_pool_dir .../loop/png \\
        --min_short_side 1024 --min_aesthetic_clip 5.5 --min_aesthetic_portrait 6 \\
        --output_scan_root outputs/03_loop_generate_until_pass/<source_name> \\
        --output_file outputs/03_loop_generate_until_pass/.../hc_labeled.jsonl \\
        --max_rounds 3 --num_gen_per_round 5 --min_score 7
"""
import argparse
import io
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

try:
    from .llm_client.image_model_client import call_image_edit_refine
    from .generation_prompts import (
        build_generation_metadata, read_generation_metadata, write_generation_metadata,
    )
except ImportError:
    from llm_client.image_model_client import call_image_edit_refine
    from generation_prompts import (
        build_generation_metadata, read_generation_metadata, write_generation_metadata,
    )

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 图像生成模型配置（与 01 保持一致）
DEFAULT_EDIT_MODEL = "gpt-image-2"

# judge 那套代码在另一个项目下，import 得先把它的根加进 sys.path
DEFAULT_JUDGE_ROOT = ("/home/featurize/work/t2i_10_concept_grounded_face_edit/"
                      "src/verifier_skill_refinement/sampling_and_filter")

TASK_CONTEXT = "precision_edit"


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
    """检查记录是否有完整的 loop_edited_image_info 字段"""
    if not isinstance(r, dict):
        return False
    if "loop_edited_image_info" not in r:
        return False
    loop_edited_image_info = r["loop_edited_image_info"]
    if not isinstance(loop_edited_image_info, dict):
        return False
    # loop_edited_image_info 必须有 final_status 和 rounds 字段
    return ("final_status" in loop_edited_image_info and
            "rounds" in loop_edited_image_info and
            isinstance(loop_edited_image_info["rounds"], list))


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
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
            # 已有且完整，用输出文件中的版本
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整）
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
                # 冗余过滤（复制自 06/01-03 和 07/01，保持代码风格一致）：
                # filter_records 已经把不符合条件的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 loop_edited_image_info 而把它们重新打回差集。
                # 但为了与其他步骤保持一致，这里仍然主动跳过 in_taxonomy=false 的记录。
                if not r.get("classify_info", {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1

        log.info("  读整个subset 产出 %s（收下 %d 条，跳过不在体系内的 %d 条，累计 %d 个键）",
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
# 筛选工具函数
# ---------------------------------------------------------------------------

def filter_records(input_records, min_short_side, min_aesthetic_clip, min_aesthetic_portrait):
    """按阈值筛选记录，返回 (满足条件的列表, 不满足条件的列表, 各类筛除统计)。
    不满足条件的记录原样保留，由调用方直接写出——输入多少条，输出就多少条。

    级联过滤：沿用 07/01 的 7 级（06 的 6 级 + forward_verdict != "pass"），
    07/03 再加自己的两级——没有 02 判定结果的不 loop，02 已经选中的不 loop。
    """
    passed_records = []
    filtered_out_records = []
    filter_stats = {
        "non_human": 0, "short_side": 0, "aesthetic_clip": 0,
        "not_in_taxonomy": 0, "not_portrait": 0, "aesthetic_portrait": 0,
        "forward_fail": 0, "no_select_info": 0, "already_accepted": 0
    }
    for r in input_records:
        select_info = r.get("select_edited_image_info") or {}
        if not r.get("label", {}).get("is_human_centric"):
            filter_stats["non_human"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            filter_stats["short_side"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("aesthetic_score", 0) < min_aesthetic_clip:
            filter_stats["aesthetic_clip"] += 1
            filtered_out_records.append(r)
        elif not r.get("classify_info", {}).get("in_taxonomy"):
            filter_stats["not_in_taxonomy"] += 1
            filtered_out_records.append(r)
        elif not r.get("image_info", {}).get("is_portrait"):
            filter_stats["not_portrait"] += 1
            filtered_out_records.append(r)
        elif r.get("image_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            filter_stats["aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        elif r.get("forward_info", {}).get("summary", {}).get("forward_verdict") != "pass":
            filter_stats["forward_fail"] += 1
            filtered_out_records.append(r)
        elif not select_info:
            filter_stats["no_select_info"] += 1
            filtered_out_records.append(r)
        elif select_info.get("status") == "accepted":
            filter_stats["already_accepted"] += 1
            filtered_out_records.append(r)
        else:
            passed_records.append(r)

    log.info("阈值筛选：读入 %d 条", len(input_records))
    log.info("  非人像               砍 %6d", filter_stats["non_human"])
    log.info("  短边 < %-5d         砍 %6d", min_short_side, filter_stats["short_side"])
    log.info("  CLIP美学 < %-5.2f     砍 %6d", min_aesthetic_clip, filter_stats["aesthetic_clip"])
    log.info("  不在taxonomy体系内     砍 %6d", filter_stats["not_in_taxonomy"])
    log.info("  不是人像               砍 %6d", filter_stats["not_portrait"])
    log.info("  VLM美感 < %-5d        砍 %6d", min_aesthetic_portrait, filter_stats["aesthetic_portrait"])
    log.info("  forward判定fail        砍 %6d", filter_stats["forward_fail"])
    log.info("  没有02的判定结果       砍 %6d", filter_stats["no_select_info"])
    log.info("  02已经选中             砍 %6d", filter_stats["already_accepted"])
    log.info("  保留                 %6d (%.2f%%)", len(passed_records), len(passed_records) / max(len(input_records), 1) * 100)

    return passed_records, filtered_out_records, filter_stats


# ---------------------------------------------------------------------------
# 生成 + 判定逻辑
# ---------------------------------------------------------------------------

def extract_candidates(rec):
    """取候选图列表。

    形状由 01 定：target_image_info = {"candidates": [{"image_id", "image_path"}, ...]}。
    """
    target_image_info = rec.get("target_image_info") or {}
    if not isinstance(target_image_info, dict):
        return []
    candidates = target_image_info.get("candidates")
    if not isinstance(candidates, list):
        return []
    return [c for c in candidates if isinstance(c, dict)]


def _verify_generated_image(image_bytes, **kwargs):
    """验证生成的图片是否合法可用（与 01 的同名函数一致）

    签名: (image_bytes: bytes, **kwargs) -> (bool, result, error_msg)
    """
    expected_size = kwargs.get("expected_size")
    size_tolerance = kwargs.get("size_tolerance", 0.05)  # 默认 5% 容差

    try:
        # 1. 验证图片格式
        with io.BytesIO(image_bytes) as bio, Image.open(bio) as img:
            img.verify()  # 校验文件完整性

        # verify() 后重新打开一次获取属性
        with io.BytesIO(image_bytes) as bio, Image.open(bio) as img:
            actual_width, actual_height = img.size

        # 2. 检查尺寸（如果指定了具体的预期大小）
        if expected_size and expected_size != "auto":
            try:
                target_width, target_height = map(int, expected_size.split("x"))

                w_min, w_max = int(target_width * (1 - size_tolerance)), int(target_width * (1 + size_tolerance))
                h_min, h_max = int(target_height * (1 - size_tolerance)), int(target_height * (1 + size_tolerance))

                if not (w_min <= actual_width <= w_max and h_min <= actual_height <= h_max):
                    return (False, None, f"Image size mismatch: expected {expected_size} (±{size_tolerance*100:.0f}%), got {actual_width}x{actual_height}. Expected range: {w_min}-{w_max} x {h_min}-{h_max}.")
            except ValueError as e:
                log.warning(f"Invalid expected_size format '{expected_size}': {e}, skipping size check")

        log.info(f"✓ Image verified: {actual_width}x{actual_height}, {len(image_bytes)} bytes")
        return True, image_bytes, None

    except Exception as e:
        return False, None, f"Invalid image format: {type(e).__name__}: {e}"


def _extract_instruction(rec):
    """提取指令字段：从 forward_info.summary.instruction 提取"""
    forward_info = rec.get("forward_info", {})
    summary = forward_info.get("summary", {})
    instruction = summary.get("instruction")

    if instruction and str(instruction).strip():
        return str(instruction).strip()

    return None


def load_judge(judge_root):
    """把 rubric_learning_v6 的 judge_one 拉进来，顺手把它的开关打出来。"""
    if judge_root not in sys.path:
        sys.path.insert(0, judge_root)
    from rubric_learning_v6.orchestrator.judge_one import judge_one
    from rubric_learning_v6.tools.llm_client import config as jcfg
    log.info("judge: engine=%s detector=%s arbiter=%s spatial=%s",
             jcfg.ENGINE, getattr(jcfg, "DETECTOR_ENGINE", None),
             jcfg.ENABLE_ARBITER, jcfg.ENABLE_SPATIAL_VERIFIER)
    return judge_one


class LoopGenerator:
    """loop 生成 + 判定，直到 pass 或达到上限"""

    def __init__(self, args, judge_one, gen_pool_dir):
        self.a = args
        self.judge_one = judge_one
        self.gen_pool_dir = Path(gen_pool_dir)
        self.gen_gate = threading.Semaphore(args.gen_concurrency)
        self.lock = threading.Lock()
        self.n_gen_calls = 0
        self.counts = {}

    def bump(self, key):
        with self.lock:
            self.counts[key] = self.counts.get(key, 0) + 1

    def scan_existing_gen_indices(self, uid):
        """扫 gen_pool_dir 下已有的 gen<N>.png，返回编号集合（与 01 的同名方法一致）。

        用来接着上次的编号往下生成，别把上次的图覆盖掉。
        """
        uid_dir = self.gen_pool_dir / uid
        if not uid_dir.is_dir():
            return set()

        indices = set()
        for p in uid_dir.glob("gen*.png"):
            if p.stat().st_size <= 0:
                continue
            try:
                indices.add(int(p.stem[len("gen"):]))
            except ValueError:
                log.warning("%s: 文件名对不上 gen<N>.png，跳过: %s", uid, p.name)
        return indices

    def edit_one_image(self, uid, src_image_path, instruction, target_image_id):
        """生成 <gen_pool_dir>/<uid>/<target_image_id>.png。盘上已经有了就不重新花钱。

        和 01 的 edit_one_image 同一套逻辑，只是多了一道 gen_concurrency 闸门。

        Returns:
            (output_image_path, None) - 成功时返回文件路径
            (None, error_string) - 失败时返回错误信息字符串
        """
        output_image_path = self.gen_pool_dir / uid / "{0}.png".format(target_image_id)

        # 如果已存在，直接返回（st_size > 0 确保不是一个 0 字节的空文件）
        if output_image_path.exists() and output_image_path.stat().st_size > 0:
            return str(output_image_path), None
        # 创建目录
        output_image_path.parent.mkdir(parents=True, exist_ok=True)

        # 调用生成 API（计数放在调用前，成功失败都算一次）
        with self.lock:
            self.n_gen_calls += 1

        try:
            prompt_metadata = build_generation_metadata(instruction)
            with self.gen_gate:
                image_bytes = call_image_edit_refine(
                    src_image_path=str(src_image_path),
                    instruction=prompt_metadata["generation_prompt"],
                    engine=self.a.model,
                    size="same_ratio",
                    post_verification_func=_verify_generated_image,
                    kwargs={"size_tolerance": 0.05},
                )
        except Exception as e:                                   # noqa: BLE001
            return None, f"{type(e).__name__}: {e}"

        # 写入文件（原子写入）
        tmp_file_path = output_image_path.with_suffix(output_image_path.suffix + ".tmp")
        with open(tmp_file_path, "wb") as f:
            f.write(image_bytes)
        write_generation_metadata(output_image_path, prompt_metadata)
        os.replace(tmp_file_path, output_image_path)

        return str(output_image_path), None

    def do_judge(self, uid, op, instruction, src_path, cand):
        """判一张。返回 {"image_id": ..., "status": ..., "min_score": ... 或 "error": ...}。"""
        t0 = time.time()
        image_id = cand["image_id"]
        img_path = cand["image_path"]

        try:
            res = self.judge_one(uid=uid, op=op,
                                 instruction=instruction,
                                 src_path=src_path, tgt_path=img_path,
                                 task_context=TASK_CONTEXT, verbose=False)
        except Exception as e:                                   # noqa: BLE001
            return {"image_id": image_id, "image_path": img_path, "status": "judge_crash",
                    "error": "{0}: {1}".format(type(e).__name__, e),
                    "elapsed_s": round(time.time() - t0, 1)}

        if res.get("error"):
            return {"image_id": image_id, "image_path": img_path, "status": "judge_error",
                    "error": str(res["error"])[:300],
                    "elapsed_s": round(time.time() - t0, 1)}

        agg = res.get("aggregated") or {}
        ms = agg.get("min_score")

        if ms is None or agg.get("verdict") == "errored":
            errs = agg.get("errored_rois") or []
            return {"image_id": image_id, "image_path": img_path, "status": "judge_error",
                    "error": "case not scored: {0}".format(
                        agg.get("notes") or agg.get("verdict") or "min_score is None"),
                    "n_errored_rois": len(errs),
                    "elapsed_s": round(time.time() - t0, 1)}

        return {"image_id": image_id, "image_path": img_path, "status": "judged",
                "verdict": agg.get("verdict"), "severity": agg.get("severity"),
                "min_score": ms, "min_score_dp": agg.get("min_score_dp"),
                "elapsed_s": round(time.time() - t0, 1)}

    def write_back_candidates(self, rec, all_candidates):
        """把候选列表写回 rec，形状保持 01 定的 target_image_info = {"candidates": [...]}。

        原地改 candidates 这个键，不整体替换 target_image_info——
        万一以后 01 在同一层加了别的键，不至于被这里抹掉。
        """
        target_image_info = rec.get("target_image_info")
        if not isinstance(target_image_info, dict):
            target_image_info = {}
            rec["target_image_info"] = target_image_info
        target_image_info["candidates"] = all_candidates

    def loop_one(self, rec, image_key, input_image_dir):
        """loop 生成 + 判定，直到 pass 或达到上限

        返回：loop_edited_image_info = {
            "final_status": "accepted" / "exhausted" / "skip" / "no_src" / "error",
            "rounds": [{"round": 1, "new_candidates": [{"image_id", "image_path", "judge"}, ...],
                        "best_score": ..., "selected": ...}, ...],
            "n_rounds_run": ...,
        }

        同时更新 rec 的 target_image_info（追加新候选图，形状仍是 {"candidates": [...]}）
        和 select_edited_image_info（重新选最高分）
        """
        uid = rec.get("uid")
        image_key_val = rec.get(image_key)
        instruction = _extract_instruction(rec)
        op = rec.get("hc_pre_operation_type") or ""

        # 检查必要字段
        if not uid or not image_key_val or not instruction:
            log.warning("跳过记录 %s：缺 uid / %s / instruction", uid, image_key)
            self.bump("missing_field")
            return {
                "final_status": "error",
                "error": "缺必要字段",
                "rounds": [],
                "n_rounds_run": 0,
            }

        src_path = str(Path(input_image_dir) / image_key_val) if input_image_dir else image_key_val

        # 检查源图
        if not Path(src_path).exists():
            self.bump("no_src")
            return {
                "final_status": "no_src",
                "error": "自然图 A 不在：{0}".format(src_path),
                "rounds": [],
                "n_rounds_run": 0,
            }

        # 读 02 的 select_edited_image_info
        select_edited_image_info = rec.get("select_edited_image_info") or {}
        if select_edited_image_info.get("status") == "accepted":
            # 02 已经选中了，不需要 loop
            self.bump("skip_already_accepted")
            return {
                "final_status": "skip",
                "reason": "02 已经选中，不需要 loop",
                "rounds": [],
                "n_rounds_run": 0,
            }

        # 读 target_image_info.candidates（形状由 01 定，可能已被 02 读过但不会被改）
        all_candidates = list(extract_candidates(rec))

        # 编号接着盘上和记录里已有的 gen<N> 往下走，别覆盖旧图。
        # 盘上那份也要扫：gen_pool_dir 里可能有上次跑到一半留下的图，记录里却还没有。
        existing_gen_nums = set(self.scan_existing_gen_indices(uid))
        for c in all_candidates:
            image_id = c.get("image_id") or ""
            if image_id.startswith("gen") and image_id[3:].isdigit():
                existing_gen_nums.add(int(image_id[3:]))
        next_gen_num = max(existing_gen_nums) + 1 if existing_gen_nums else 1

        # loop
        rounds = []
        for round_i in range(1, self.a.max_rounds + 1):
            log.info("%s round %d/%d 开始", uid, round_i, self.a.max_rounds)

            # 1. 生成 M 张
            new_candidates = []
            for i in range(self.a.num_gen_per_round):
                image_id = "gen{0}".format(next_gen_num)
                next_gen_num += 1

                img_path, gen_err = self.edit_one_image(uid, src_path, instruction, image_id)
                if img_path is None:
                    # 生成失败，只记录日志和计数，不进候选列表。
                    # 和 01 一样不区分永久/临时失败：失败的记录 loop_edited_image_info 照样写出，
                    # 想重试就把输出文件里那条挖掉再跑。
                    log.warning("%s ← %s: generation failed - %s", uid, image_id, gen_err)
                    self.bump("gen_error")
                else:
                    new_candidates.append({
                        "image_id": image_id,
                        "image_path": img_path,
                        **read_generation_metadata(img_path),
                    })
                    self.bump("generated")
                    log.info("%s ← newly generate:%s: %s", uid, image_id, Path(img_path).name)

            # 2. 判定新生成的图
            for cand in new_candidates:
                judge_result = self.do_judge(uid, op, instruction, src_path, cand)
                cand["judge"] = judge_result
                if judge_result["status"] == "judged":
                    self.bump("judged:{0}".format(cand["image_id"]))
                else:
                    self.bump("judge_error:{0}".format(cand["image_id"]))

            # 3. 追加到 all_candidates
            all_candidates.extend(new_candidates)

            # 4. 重新选最高分（从所有候选图中选）
            all_judged = []
            for c in all_candidates:
                if "judge" in c and c["judge"].get("status") == "judged":
                    all_judged.append(c)

            best_score = None
            selected = None
            if all_judged:
                all_judged.sort(key=lambda x: x["judge"]["min_score"], reverse=True)
                best = all_judged[0]
                best_score = best["judge"]["min_score"]

                if best_score >= self.a.min_score:
                    selected = {
                        "image_id": best["image_id"],
                        "image_path": best["image_path"],
                        "min_score": best_score,
                        "verdict": best["judge"]["verdict"],
                        "severity": best["judge"].get("severity"),
                    }

            rounds.append({
                "round": round_i,
                "new_candidates": new_candidates,
                "best_score": best_score,
                "selected": selected,
            })

            # 5. 如果已经 pass，结束 loop
            if selected:
                log.info("%s ✓ round %d 选中 %s (min_score=%.1f)",
                         uid, round_i, selected["image_id"], best_score)
                self.bump("accepted_round{0}".format(round_i))

                # 更新 target_image_info 和 select_edited_image_info
                # 形状保持 01 定的 {"candidates": [...]}，只换 candidates，其他键原样留着
                self.write_back_candidates(rec, all_candidates)
                rec["select_edited_image_info"] = {
                    "status": "accepted",
                    "judged_candidates": [c for c in all_candidates if "judge" in c],
                    "selected": selected,
                }

                return {
                    "final_status": "accepted",
                    "rounds": rounds,
                    "n_rounds_run": round_i,
                }

        # 达到上限仍未 pass
        log.info("%s ✗ 达到 %d 轮上限仍未 pass (最高 %.1f < %d)",
                 uid, self.a.max_rounds, best_score or 0, self.a.min_score)
        self.bump("exhausted")

        # 更新 target_image_info 和 select_edited_image_info
        # 形状保持 01 定的 {"candidates": [...]}，只换 candidates，其他键原样留着
        self.write_back_candidates(rec, all_candidates)
        rec["select_edited_image_info"] = {
            "status": "exhausted",
            "judged_candidates": [c for c in all_candidates if "judge" in c],
            "selected": None,
        }

        return {
            "final_status": "exhausted",
            "rounds": rounds,
            "n_rounds_run": len(rounds),
        }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="loop 生成 + 判定，直到 pass 或达到上限（附加功能）")
    ap.add_argument("--input_file", required=True, help="02 的产物 hc_labeled.jsonl（含 select_edited_image_info）")
    ap.add_argument("--input_image_dir", default=None,
                    help="自然图 A 的目录；不给则把 --image_key 那个字段当完整路径")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--output_scan_root", default=None,
                    help="扫描其他 subset 的产出，跨 subset 去重")
    ap.add_argument("--output_file", required=True,
                    help="产出文件，原记录 + 更新后的 target_image_info + select_edited_image_info + loop_edited_image_info")

    # 生成
    ap.add_argument("--gen_pool_dir", required=True,
                    help="loop 新生成图落盘的 png 目录。"
                         "**必须和 01 的 --output_image_dir 分开**：两边都按 gen<N>.png 编号，"
                         "混在一个目录里 01 下次跑会把 03 生成的图当成自己的候选收走")
    ap.add_argument("--max_rounds", type=int, default=3,
                    help="最多循环几轮")
    ap.add_argument("--num_gen_per_round", type=int, default=5,
                    help="每轮生成几张")
    ap.add_argument("--gen_concurrency", type=int, default=1,
                    help="同时生成几张")
    ap.add_argument("--model", default=DEFAULT_EDIT_MODEL,
                    help="图像编辑模型，端点由 llm_client/model_registry 按这个名字解析")

    # 阈值参数（级联过滤，必须与 06 / 07-01 / 07-02 跑的时候一致）
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="图片短边下限（像素）。来自 05 步 real_image_ref_info.size.short_side")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美学分下限（1-10）。来自 05 步 real_image_ref_info.aesthetic_score")
    ap.add_argument("--min_aesthetic_portrait", type=int, required=True,
                    help="06/02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑。来自 image_info.aesthetic_score")

    # 判定
    ap.add_argument("--judge_root", default=DEFAULT_JUDGE_ROOT,
                    help="sampling_and_filter 的根，import rubric_learning_v6 用")
    ap.add_argument("--min_score", type=int, default=7,
                    help="min-of-DP 分数线")

    # 并发控制
    ap.add_argument("--workers", type=int, default=12,
                    help="外层：同时处理几条记录")

    args = ap.parse_args()

    gen_pool_dir = Path(args.gen_pool_dir)

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录 ← %s", len(input_records), args.input_file)

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    log.info("读取输出文件已有记录...")
    completed_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file, "uid")
    log.info("输出文件已有 %d 条记录", len(completed_uid2info_dict.keys()))
    # 2.2 读取跨 subset 已有记录
    log.info("读取输出文件跨 subset 已有记录...")
    subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    log.info("输出文件跨 subset 已有 %d 条记录", len(subset_seen_uid2info_dict.keys()))
    # 2.3 合并
    all_seen_uid2info_dict = merge_and_deduplicate_uid_dicts(
        first_class_dict=completed_uid2info_dict,
        second_class_dict=subset_seen_uid2info_dict)
    # 2.4 拆分交集/差集
    has_complete, to_process = split_has_complete_and_todo(input_records, all_seen_uid2info_dict, "uid")
    log.info("需要处理 %d 条记录", len(to_process))
    # 2.5 【写文件】写入交集
    log.info("写入交集（已有且完整的记录）...")
    write_new_jsonl_file(out_path_tmp, has_complete)
    log.info("已写入交集 %d 条", len(has_complete))

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足的原样写出
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process,
        args.min_short_side,
        args.min_aesthetic_clip,
        args.min_aesthetic_portrait,
    )
    # 3.2 【写文件】筛掉的原样写出
    log.info("写入没有通过筛选的记录 ...")
    append_new_jsonl_file(out_path_tmp, filtered_out_records)
    log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)

    # 3.3 处理真-差集（边生成边追加写入，防止中途中断丢失数据）
    # 初始化 judge
    judge_one = load_judge(args.judge_root)
    looper = LoopGenerator(args, judge_one, gen_pool_dir)

    n_error = 0

    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(looper.loop_one, r, args.image_key, args.input_image_dir): r
                       for r in passed_records}
            for i, fut in enumerate(as_completed(futures), 1):
                r = futures[fut]
                try:
                    loop_edited_image_info = fut.result()
                except Exception as e:                                   # noqa: BLE001
                    n_error += 1
                    log.error("[%d/%d] %s 处理失败：%s", i, len(passed_records), r["uid"], e)
                    loop_edited_image_info = {
                        "final_status": "error",
                        "error": "{0}: {1}".format(type(e).__name__, e),
                        "rounds": [],
                        "n_rounds_run": 0,
                    }
                    looper.bump("error")

                # 新增字段：r["loop_edited_image_info"]
                r["loop_edited_image_info"] = loop_edited_image_info

                # 【写文件】不论成功失败都写，保证「不删记录」
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                fout.flush()

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v)
                                     for k, v in sorted(looper.counts.items())))
    log.info("共调用生成 API %d 次", looper.n_gen_calls)
    log.info("失败 %d 条", n_error)
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             len(has_complete) + len(filtered_out_records) + len(passed_records),
             len(has_complete), len(filtered_out_records), len(passed_records))
    if len(input_records) == len(has_complete) + len(filtered_out_records) + len(passed_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
