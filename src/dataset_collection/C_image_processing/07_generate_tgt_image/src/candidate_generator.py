# encoding=utf-8
"""02/04 共用的候选生成器，支持单模型或逐张随机选择模型池。"""
import io
import logging
import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor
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

log = logging.getLogger(__name__)
DEFAULT_EDIT_MODELS = ("gpt-image-2",)


def parse_model_pool(value):
    """解析逗号分隔的模型池，去重后各模型被抽中的概率相同。"""
    models = tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    if not models:
        raise ValueError("模型池不能为空，请提供逗号分隔的图像编辑模型名称")
    return models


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

    def __init__(self, output_image_dir, num_gen, models, concurrent_per_worker):
        self.output_image_dir = Path(output_image_dir)
        self.num = num_gen
        self.models = parse_model_pool(models) if isinstance(models, str) else tuple(models)
        if not self.models:
            raise ValueError("模型池不能为空")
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

    @staticmethod
    def _verify_generated_image(image_bytes, **kwargs):
        """验证生成的图片是否合法可用

        签名: (image_bytes: bytes, **kwargs) -> (bool, result, error_msg)

        检查项：
          1. 图片格式是否正确（可以被 PIL 打开）
          2. 图片宽高比相对目标宽高比的偏差是否在容差内

        Args:
            image_bytes: 生成的图片字节流
            **kwargs: 额外参数，包含：
                - expected_size: 目标尺寸字符串（如 "1024x1024"）
                - size_tolerance: 宽高比相对容差（默认 0.05，即 5%）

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

            # 2. 只检查宽高比，允许模型使用不同的输出分辨率。
            if expected_size and expected_size != "auto":
                try:
                    target_width, target_height = map(int, expected_size.split("x"))

                    target_ratio = target_width / target_height
                    actual_ratio = actual_width / actual_height
                    # 交叉相乘避免恰好 5% 时浮点除法误差导致误拒绝。
                    difference = abs(actual_width * target_height - target_width * actual_height)
                    reference = target_width * actual_height
                    if difference > size_tolerance * reference:
                        return (False, None, f"Image aspect ratio mismatch: expected {target_ratio:.6f} ({expected_size}, ±{size_tolerance*100:.0f}%), got {actual_ratio:.6f} ({actual_width}x{actual_height}); relative deviation={difference/reference:.2%}.")
                except ValueError as e:
                    log.warning(f"Invalid expected_size format '{expected_size}': {e}, skipping aspect ratio check")

            log.info(f"✓ Image verified: {actual_width}x{actual_height}, {len(image_bytes)} bytes")
            return True, image_bytes, None

        except Exception as e:
            return False, None, f"Invalid image format: {type(e).__name__}: {e}"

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
            # 每张缺失图片独立、有放回抽样；客户端内部重试沿用这次选中的模型。
            selected_model = random.choice(self.models)
            log.info("%s ← %s: generation model=%s", uid, target_image_id, selected_model)
            prompt_metadata = build_generation_metadata(instruction)
            prompt_metadata["generation_model"] = selected_model
            image_bytes = call_image_edit_refine(
                src_image_path=str(src_image_path),
                instruction=prompt_metadata["generation_prompt"],
                engine=selected_model,
                size="same_ratio",
                post_verification_func=self._verify_generated_image,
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
        """收集一条记录的候选图，供 07/02 main 写入 target_image_info。

        参数：uid 为记录 ID，src_image_path 为原图路径，instruction 为正向指令，
        pools 为上游 reuse_info.pools；生成数量和模型由实例配置。
        返回：{"candidates": [{"image_id": str, "image_path": str,
                              ...图片生成元数据}, ...]}。

        先收集存在的池子图，再按 gen 编号并发生成或复用盘上图片；单张模型调用
        失败时记录日志且不加入候选列表。图片由 edit_one_image 保存，结果由 main 写盘。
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
