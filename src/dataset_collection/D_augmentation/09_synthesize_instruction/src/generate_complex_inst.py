# encoding=utf-8
"""用 multimodal LLM 看图生成复杂编辑指令（至少 3 处改动）。

支持断点续跑：
  - 读取 generated_instructions.jsonl，跳过已生成的 uid
  - 失败的记录标记 _error，可单独重试

Usage:
    python3 -m src.generate_complex_inst \\
        --input ../outputs/ffhq/sampled_uids.jsonl \\
        --images ../outputs/ffhq/images/ \\
        --output ../outputs/ffhq/generated_instructions.jsonl \\
        --model gemini-3.6-flash

    # 批量处理三个数据集
    for ds in ffhq sfhq celebamask-hq; do
        python3 -m src.generate_complex_inst \\
            --input ../outputs/$ds/sampled_uids.jsonl \\
            --images ../outputs/$ds/images/ \\
            --output ../outputs/$ds/generated_instructions.jsonl \\
            --model gemini-3.6-flash
    done
"""

import argparse
import base64
import json
import logging
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# 复用 04 的 LLM 客户端
_repo_root = Path(__file__).resolve().parents[5]  # 本文件 -> src/ -> 09_synthesize_instruction/ -> D_augmentation/ -> dataset_collection/ -> src/ -> repo_root
_phase04_src = _repo_root / "src/dataset_collection/B_instruction_processing/04_filter_instruction_llm/src"
if str(_phase04_src) not in sys.path:
    sys.path.insert(0, str(_phase04_src))

from llm_client.llm_client import call_mllm_refine  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

PROMPT_TEMPLATE = """You are an expert in image editing. Look at this face image and generate ONE complex editing instruction.

Requirements:
1. The instruction must include AT LEAST 3 different edits on different parts/attributes
2. Each edit should be specific and concrete (not vague like "beautify")
3. Use English
4. Cover diverse categories: face (makeup/skin/expression), hair (color/style), body (pose), clothing, accessories, etc.
5. Make it realistic and achievable via image editing
6. Separate the individual edits with commas

Examples of good instructions:
- "Change hair to blonde with loose curls, add smoky eye makeup, and make the expression more cheerful"
- "Add red lipstick, change eyebrow shape to arched, darken hair color to black, and add subtle blush"
- "Transform hairstyle to bob cut, apply natural makeup with mascara, and change clothing to formal suit"

Examples of BAD instructions (too simple):
- "Make the person look better" (vague, only 1 edit)
- "Change hair color" (only 1 edit)

Now generate ONE complex instruction for this image.

You may reason about the image first, then give the final answer as a JSON object:

```json
{"instruction": "<the instruction>"}
```

Two hard rules on the output format:
- The JSON object must be the LAST thing in your reply (nothing after it).
- The instruction string must not contain any curly braces."""


def _verify_instruction(json_obj, min_len=20):
    """校验模型输出，供 call_mllm_refine 的 post_verification_func 使用。

    签名: (json_obj, **kwargs) -> (success, result, error_msg)
    返回 False 时客户端会带 error hint 重试，所以这里不 raise。
    json_obj 为 None 表示解析失败（模型没给出合法 JSON）。
    """
    if not isinstance(json_obj, dict):
        return False, None, '输出不是 JSON 对象，需要 {"instruction": "..."}'

    instruction = json_obj.get("instruction")
    if not isinstance(instruction, str):
        return False, None, "缺少 instruction 字段（或不是字符串）"

    instruction = instruction.strip()
    if len(instruction) < min_len:
        return False, None, f"instruction 过短（{len(instruction)} < {min_len}）: {instruction}"

    return True, instruction, None


def encode_image_base64(image_path):
    """将图片编码为 base64."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def generate_instruction_for_one(uid, image_path, model, max_retries=3):
    """为单张图生成复杂指令.

    Returns:
        (uid, instruction, error_msg)
        如果成功，error_msg=None; 如果失败，instruction=None
    """
    if not Path(image_path).exists():
        return uid, None, f"Image not found: {image_path}"

    try:
        # 调用 MLLM（使用正确的 multimodal 函数）
        for attempt in range(max_retries):
            try:
                # post_verification_func 返回校验过的 instruction 字符串。
                # 校验失败时客户端会带 error hint 重试，不会静默返回 None。
                instruction = call_mllm_refine(
                    prompt=PROMPT_TEMPLATE,
                    image_paths=str(image_path),  # 传入图片路径，不需要手动编码
                    engine=model,
                    temperature=0.8,  # 提高随机性，增加多样性
                    max_tokens=1000,  # 留出思考过程的空间
                    mode="local",     # 本地图片，自动编码为 base64
                    post_verification_func=_verify_instruction,
                    max_web_retries=3,     # 外层已有 max_retries，这里不叠太多
                    max_parse_retries=2,
                )

                return uid, instruction, None

            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)  # 指数退避
                    continue
                else:
                    return uid, None, str(e)

    except Exception as e:
        return uid, None, str(e)


def load_existing_instructions(output_path):
    """加载已生成的指令，返回 uid -> record 字典."""
    if not Path(output_path).exists():
        return {}

    existing = {}
    with open(output_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            existing[rec["uid"]] = rec

    return existing


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    ap.add_argument("--input", required=True, help="sampled_uids.jsonl 路径")
    ap.add_argument("--images", required=True, help="图片目录")
    ap.add_argument("--output", required=True, help="输出 JSONL 路径（追加模式）")
    ap.add_argument("--model", default="gemini-3.6-flash", help="LLM 模型")
    ap.add_argument("--concurrency", type=int, default=4, help="并发数")
    ap.add_argument("--limit", type=int, help="限制处理数量（用于测试）")

    args = ap.parse_args()

    input_path = Path(args.input)
    images_dir = Path(args.images)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    log.info(f"输入: {input_path}")
    log.info(f"图片: {images_dir}")
    log.info(f"输出: {output_path}")
    log.info(f"模型: {args.model}")
    log.info(f"并发: {args.concurrency}")
    log.info("")

    # 1. 加载已生成的指令
    existing = load_existing_instructions(output_path)
    log.info(f"已生成: {len(existing)} 条")

    # 2. 加载待处理记录
    records = []
    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec["uid"] not in existing:
                records.append(rec)

    if args.limit:
        records = records[:args.limit]

    log.info(f"待处理: {len(records)} 条")

    if len(records) == 0:
        log.info("无需生成")
        return 0

    # 3. 并发生成
    log.info("\n开始生成指令...")
    tasks = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        for rec in records:
            uid = rec["uid"]
            # 查找图片（支持 .jpg 和 .png）
            image_path = None
            for ext in [".jpg", ".jpeg", ".png"]:
                candidate = images_dir / f"{uid}{ext}"
                if candidate.exists():
                    image_path = candidate
                    break

            if not image_path:
                log.warning(f"图片不存在: {uid}，跳过")
                continue

            future = executor.submit(
                generate_instruction_for_one,
                uid,
                image_path,
                args.model
            )
            tasks.append((future, rec))

        # 4. 收集结果并实时追加
        ok_count = 0
        error_count = 0

        with open(output_path, "a", encoding="utf-8") as out_f:
            for i, (future, rec) in enumerate(tasks, 1):
                uid, instruction, error_msg = future.result()

                output_rec = {
                    "uid": uid,
                    "source_subset": rec.get("source_subset"),
                    "src_image_ref": rec.get("src_image_ref"),
                }

                if error_msg:
                    output_rec["_error"] = error_msg
                    error_count += 1
                else:
                    output_rec["instruction"] = instruction
                    ok_count += 1

                # 实时写入
                out_f.write(json.dumps(output_rec, ensure_ascii=False) + "\n")
                out_f.flush()

                if i % 10 == 0 or i == len(tasks):
                    log.info(f"  进度 {i}/{len(tasks)} | 成功 {ok_count} | 失败 {error_count}")

    log.info(f"\n完成: 成功 {ok_count} / 失败 {error_count}")
    log.info(f"输出 → {output_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
