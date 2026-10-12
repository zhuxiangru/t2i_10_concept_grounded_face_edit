# encoding=utf-8
"""收集池子图 + 生成 N 张候选图，写进 target_image_info。

两个池子（edited_ref + source_hash，从上游 reuse_info 读）+ 生成 N 张。
所有候选图路径写进 `target_image_info.candidates` 列表，02 按这个列表去判。

输出到 --output_file：原记录 + target_image_info。**不删记录**

    python3 -m src.01_collect_and_generate_candidates \\
        --input_file  .../upstream/hc_labeled.jsonl \\
        --input_image_dir .../images \\
        --output_image_dir .../generated_image_pool/.../png \\
        --output_scan_root outputs/01_collect_and_generate_candidates/<source_name> \\
        --output_file outputs/01_collect_and_generate_candidates/.../hc_labeled.jsonl \\
        --num_gen 10
"""

import argparse
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import time 

from PIL import Image
import io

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

# 图像生成模型配置
DEFAULT_EDIT_MODEL = "gpt-image-2"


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


def has_complete_field(r, num_gen):
    """检查记录是否有完整的 target_image_info

    完整 = candidates 是 list 且长度 >= num_gen，且每个元素都有 image_id / image_path
    """
    if not isinstance(r, dict):
        return False
    target_image_info = r.get("target_image_info", {})
    candidates = target_image_info.get("candidates")
    if not isinstance(candidates, list) or len(candidates) < num_gen:
        return False
    for candidate in candidates:
        if not isinstance(candidate, dict):
            return False
        if not candidate.get("image_id") or not candidate.get("image_path"):
            return False
    return True


def split_has_complete_and_todo(input_records, completed_uid2info_dict, num_gen, uid_key="uid"):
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
        if existing and has_complete_field(existing, num_gen):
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
                # 冗余过滤（复制自 06/01-03，保持代码风格一致）：
                # filter_records 已经把不符合条件的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为 candidates 数量不够而把它们重新打回差集。
                # 但为了与 06 步骤保持一致，这里仍然主动跳过 in_taxonomy=false 的记录。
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

    07/01 在 06/03 的基础上额外过滤 forward_verdict != "pass" 的记录（指令在源图上落不了地的不生成）。
    """
    passed_records = []
    filtered_out_records = []
    filter_stats = {
        "non_human": 0, "short_side": 0, "aesthetic_clip": 0,
        "not_in_taxonomy": 0, "not_portrait": 0, "aesthetic_portrait": 0,
        "forward_fail": 0
    }
    for r in input_records:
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
    log.info("  保留                 %6d (%.2f%%)", len(passed_records), len(passed_records) / max(len(input_records), 1) * 100)

    return passed_records, filtered_out_records, filter_stats


# ---------------------------------------------------------------------------
# 图像生成函数
# ---------------------------------------------------------------------------

def _verify_generated_image(image_bytes, **kwargs):
    """验证生成的图片是否合法可用

    签名: (image_bytes: bytes, **kwargs) -> (bool, result, error_msg)

    检查项：
      1. 图片格式是否正确（可以被 PIL 打开）
      2. 图片尺寸是否符合目标尺寸（在一定误差范围内）

    Args:
        image_bytes: 生成的图片字节流
        **kwargs: 额外参数，包含：
            - expected_size: 目标尺寸字符串（如 "1024x1024"）
            - size_tolerance: 尺寸容差比例（默认 0.05，即 5%）

    Returns:
        (success, result, error_msg)
        - success: bool，是否通过验证
        - result: 成功时返回 image_bytes（原样返回），失败时为 None
        - error_msg: 失败时的错误信息，成功时为 None
    """
    expected_size = kwargs.get("expected_size")
    size_tolerance = kwargs.get("size_tolerance", 0.05)  # 默认 5% 容差

    try:
        # 1. 验证图片格式并直接获取尺寸（合并为一次打开）
        with io.BytesIO(image_bytes) as bio, Image.open(bio) as img:
            img.verify()  # 校验文件完整性

        # verify() 后安全起见重新打开一次获取属性（或者直接在上面拿，但 verify 后推荐重新打开）
        with io.BytesIO(image_bytes) as bio, Image.open(bio) as img:
            actual_width, actual_height = img.size

        # 2. 检查尺寸（如果指定了具体的预期大小）
        if expected_size and expected_size != "auto":
            try:
                target_width, target_height = map(int, expected_size.split("x"))

                # 计算容差范围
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

# ---------------------------------------------------------------------------
# 生成逻辑
# ---------------------------------------------------------------------------

def extract_instruction(rec):
    """提取指令字段：从 forward_info.summary.instruction 提取

    注意：只有 forward_verdict="pass" 的记录才会进入生成流程（filter_records 已筛选），
    所以这里提取的一定是通过 review 的指令。
    """
    forward_info = rec.get("forward_info", {})
    summary = forward_info.get("summary", {})
    instruction = summary.get("instruction")

    if instruction and str(instruction).strip():
        return str(instruction).strip()

    return None


class EditTargetImageGenerator:
    """凑出一条记录的 target_image_info：复用池子图 + 生成 N 张"""

    def __init__(self, output_image_dir, num_gen, model, concurrent_per_worker):
        self.output_image_dir = Path(output_image_dir)
        self.num = num_gen
        self.model = model
        self.concurrent_per_worker = concurrent_per_worker
        self.lock = threading.Lock()
        self.n_gen_calls = 0
        self.counts = {}

    def increment_counter(self, key):
        with self.lock:
            self.counts[key] = self.counts.get(key, 0) + 1

    def scan_existing_gen_indices(self, uid):
        """扫盘上已有的 gen<N>.png，返回编号集合。

        编号可能超过这次的 num_gen（上次跑的 num_gen 更大），这些图也得收进候选，别丢了。
        """
        uid_dir = self.output_image_dir / uid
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
        """生成 <output_image_dir>/<uid>/gen<N>.png。盘上已经有了就不重新花钱。

        Returns:
            (output_image_path, None) - 成功时返回文件路径
            (None, error_string) - 失败时返回错误信息字符串
        """
        output_image_path = self.output_image_dir / uid / "{0}.png".format(target_image_id)

        # 如果已存在，直接返回（path.stat().st_size > 0确保不是一个大小为 0 字节的空文件）
        if output_image_path.exists() and output_image_path.stat().st_size > 0:
            return str(output_image_path), None
        # 创建目录
        output_image_path.parent.mkdir(parents=True, exist_ok=True)

        # 调用生成 API（计数放在调用前，成功失败都算一次）
        with self.lock:
            self.n_gen_calls += 1

        try:
            prompt_metadata = build_generation_metadata(instruction)
            image_bytes = call_image_edit_refine(
                src_image_path=str(src_image_path),
                instruction=prompt_metadata["generation_prompt"],
                engine=self.model,
                size="same_ratio",
                post_verification_func=_verify_generated_image,
                kwargs={"size_tolerance": 0.05},
            )
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

        # 写入文件（原子写入）
        tmp_file_path = output_image_path.with_suffix(output_image_path.suffix + ".tmp")
        with open(tmp_file_path, "wb") as f:
            f.write(image_bytes)
        write_generation_metadata(output_image_path, prompt_metadata)
        os.replace(tmp_file_path, output_image_path)

        return str(output_image_path), None

    def process_one_record(self, uid, src_image_path, instruction, pools):
        """凑一条记录的 target_image_info：池子图 + 生成 N 张

        返回：{"candidates": [{"image_id": ..., "image_path": ...}, ...]}
        """
        targets_image_candidates = []

        # 1. 收集池子里的图（上游 reuse_info.pools）
        n_pool = 0

        for pool_name in ["edited_ref", "source_hash"]:
            pool_result = pools.get(pool_name)
            if not pool_result:
                continue  # 上游没生成这个池子的信息，跳过

            # 检查池子图是否找到
            if pool_result.get("status") != "found":
                continue  # 上游查了但没找到匹配的池子图，跳过

            # status=found 时必须有 pool_path（否则是上游 bug）
            pool_path = pool_result.get("pool_path")
            if not pool_path:
                log.warning("%s: %s 标记为 found 但缺少 pool_path，跳过", uid, pool_name)
                continue

            # 检查文件是否存在（如果不存在，可能是文件被删或路径错误）
            if not Path(pool_path).exists():
                log.warning("%s: %s 池子图不存在: %s", uid, pool_name, pool_path)
                continue

            # 收集这张池子图
            targets_image_candidates.append({
                "image_id": pool_name,
                "image_path": pool_path,
                **read_generation_metadata(pool_path),
            })
            self.increment_counter("from_pool")
            n_pool += 1
            log.info("%s ← pool:%s: %s", uid, pool_name, Path(pool_path).name)

        # 2. 生成 N 张（本条记录内并发，额度是这个 worker 独享的）
        # 编号不能写死 1..num_gen：盘上可能有上次跑的 gen*.png，编号还可能超过这次的 num_gen。
        # 已有的一并收下（edit_one_image 里有盘上缓存，不重新花钱），只有缺号的才真去调 API。
        gen_indices = sorted(set(range(1, self.num + 1)) | self.scan_existing_gen_indices(uid))
        n_generated = 0
        n_gen_error = 0
        with ThreadPoolExecutor(max_workers=self.concurrent_per_worker) as gen_pool:
            gen_futures = []
            for i in gen_indices:
                target_image_id = "gen{0}".format(i)
                fut = gen_pool.submit(self.edit_one_image, uid, src_image_path, instruction, target_image_id)
                gen_futures.append((target_image_id, fut))

            # 按编号顺序取结果，候选列表的顺序不受完成先后影响
            for target_image_id, fut in gen_futures:
                target_image_path, gen_err = fut.result()
                if target_image_path is None:
                    # 生成失败，只记录日志和计数
                    log.warning("%s ← %s: generation failed - %s", uid, target_image_id, gen_err)
                    self.increment_counter("gen_error")
                    n_gen_error += 1
                else:
                    targets_image_candidates.append({
                        "image_id": target_image_id,
                        "image_path": target_image_path,
                        **read_generation_metadata(target_image_path),
                    })
                    self.increment_counter("generated")
                    n_generated += 1
                    log.info("%s ← newly generate:%s: %s", uid, target_image_id, Path(target_image_path).name)

        log.info("%s 收集完成：池子图 %d 张 + 生成 %d 张（失败 %d 次）= 共 %d 张候选图",
                 uid, n_pool, n_generated, n_gen_error, len(targets_image_candidates))
        self.increment_counter("collected")

        return {"candidates": targets_image_candidates}

# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="收集池子图 + 生成 N 张候选图，写进 target_image_info")
    # 输入
    ap.add_argument("--input_file", required=True, help="上游的产物 hc_labeled.jsonl（含 reuse_info）")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 的目录，和 --image_key 那个字段拼成完整路径")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--output_scan_root", 
                    help="扫描其他 subset 的产出，跨 subset 去重")
    # 输出
    ap.add_argument("--output_image_dir", required=True,
                    help="新生成图落盘的 png 目录")
    ap.add_argument("--output_file", required=True,
                    help="产出文件，原记录 + target_image_info")
    # 阈值参数
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="图片短边下限（像素）。来自 05 步 real_image_ref_info.size.short_side")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美学分下限（1-10）。来自 05 步 real_image_ref_info.aesthetic_score")
    ap.add_argument("--min_aesthetic_portrait", type=int, required=True,
                    help="02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑。来自05 步 image_info.aesthetic_score")
    # 生成模型配置
    ap.add_argument("--num_gen", type=int, default=10,
                    help="候选图总数下限（含池子图）。凑够这个数就算完整，续跑时不再处理")
    ap.add_argument("--concurrent_per_worker", type=int, default=1,
                    help="内层：一个 uid 内同时生成几张图。"
                         "全局在飞的生成请求最多 workers × 这个值")
    ap.add_argument("--model", default=DEFAULT_EDIT_MODEL)
    # 并发控制
    ap.add_argument("--workers", type=int, default=12,
                    help="外层：同时处理几条记录")
    args = ap.parse_args()

    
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
        input_records, merged_output_uid2info_dict, args.num_gen)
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
        
    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)
    
    # 3.3 处理真-差集（边生成边追加写入，防止中途中断丢失数据）
    output_image_dir = Path(args.output_image_dir)
    editor = EditTargetImageGenerator(output_image_dir, args.num_gen, args.model, args.concurrent_per_worker)

    n_error = 0

    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(
                            editor.process_one_record,
                            uid=r["uid"],
                            src_image_path=str(Path(args.input_image_dir) / r[args.image_key]),
                            instruction=extract_instruction(r),
                            pools=r.get("reuse_info", {}).get("pools", {})
                        ): r for r in passed_records}
            for i, fut in enumerate(as_completed(futures), 1):
                original_r = futures[fut]
                try:
                    target_image_info = fut.result()

                    # 新增字段：target_image_info
                    original_r["target_image_info"] = target_image_info

                except Exception as e:                                   # noqa: BLE001
                    n_error += 1
                    log.error("[%d/%d] %s 处理失败：%s", i, len(passed_records), original_r["uid"], e)

                # 【写文件】不论成功失败都写，保证「不删记录」；
                # 失败的记录字段不完整（candidates 不够，或异常时连字段都没有），
                # 续跑时 has_complete_field 会把它打回差集重新处理
                fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                fout.flush()

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v) for k, v in sorted(editor.counts.items())))
    log.info("共调用生成 API %d 次", editor.n_gen_calls)
    log.info("失败 %d 条", n_error)
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             len(has_complete_results) + len(filtered_out_records) + len(passed_records),
             len(has_complete_results), len(filtered_out_records), len(passed_records))
    if len(input_records) == len(has_complete_results) + len(filtered_out_records) + len(passed_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")

    


if __name__ == "__main__":
    main()
