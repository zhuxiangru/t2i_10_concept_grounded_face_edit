#!/usr/bin/env python3
"""
MLLM 模型选择测试脚本
=====================

目的：
    测试不同 MLLM 在图像编辑指令 grounding 判断中的准确性，特别是空间方向判断（left/right）。
    用于验证 review 模型和 fix 模型的选择是否合理。

测试 Case 列表：
    Case 1: pico_sft_206205_v0 - 空间方向错误
    - 原始指令："under the subject's left eye (viewer's right)"
    - 实际位置：viewer's left（方向错误）
    - 预期行为：review 模型应该识别出方向错误，fix 模型改写后能通过
    - 测试目标：验证模型的空间方向判断能力（left/right）

    Case 2: pico_sft_237277_v0 - 动作-结果因果矛盾
    - 原始指令："rotate the woman's head approximately 5-10 degrees to her right,
                  causing her gaze to drift just past the camera"
    - 问题：头向右转（远离镜头）→ 视线应该远离镜头，不是"just past camera"
    - 预期行为：review 模型应该识别出动作和结果的逻辑矛盾
    - 测试目标：验证模型的因果推理能力（action → result consistency）

测试过的模型总结：
    ✓ 准确的模型（推荐用于 review）：
      - gpt-5.6-sol:       空间方向判断准确，输出稳定
      - gemini-3.8-flash:  准确识别方向错误，成本效益好
      - claude-opus-5:     判断最详细，能区分"真正的方向错误"vs"参考系混淆"

    ✗ 不准确的模型（不推荐）：
      - MiniMax-M3:        把错误的"viewer's right"判断为正确
      - qwen3.5-flash:     同样把方向错误判断为正确
      - glm-5.3-flash:     判断不准确，降低投票准确性
      - gpt-5.4:           不如 gpt-5.6-sol 稳定
      - claude-sonnet-5:   不如 claude-opus-5 准确

实测对比结果：
    5 模型投票（gpt-5.6-sol, gemini-3.8-flash, MiniMax-M3, qwen3.5-flash, glm-5.3-flash）：
      → grounded 3/5 → pass（错误放行！）
      → 3 个国产模型把错误判断为正确，拉低了整体准确率

    3 模型投票（gpt-5.6-sol, gemini-3.8-flash, claude-opus-5）：
      → grounded 0/3 → fail（正确识别错误）
      → 触发 fix 流程，成功修复为"man's right eye (the eye on the left side of the frame)"
      → 第 2 轮 review：grounded 3/3 → pass

结论：
    1. **Review 用强模型，Fix 用中等模型**
       - Review 是判断题，需要高准确性，错判成本高 → 用 3 个强模型投票
       - Fix 是生成题，有反馈循环（review 会重新验证）→ 中等模型 + 多次重试即可

    2. **准确性 > 数量**
       - 3 个强模型一致判断 > 5 个模型（其中 3 个不靠谱）投票
       - 不准确的模型会"拉低"整体质量，不是"人多力量大"

    3. **空间判断能力差异大**
       - 某些模型在 NLP 任务上表现不错，但在空间理解（left/right/viewer's perspective）上很弱
       - 不要随便换模型，需要实测验证

    4. **符合学术界/工业界最佳实践**
       - Constitutional AI: Critic 用强模型
       - LLM-as-a-Judge: 评估用强模型
       - OpenAI 数据清洗: 识别问题用强模型，执行修复用弱模型

最终采用配置：
    review_models = ["gpt-5.6-sol", "gemini-3.8-flash", "claude-opus-5"]
    fix_model = "gemini-3.8-flash"
    max_fix_retries = 3

为什么选择 gemini-3.8-flash 作为 Fix 模型（而不是 MiniMax-M3）：
    pico all 数据集实测（29 条需要 review 的记录）：

    gemini-3.8-flash:
      ✓ 修复效率 100%（9 条需修复，全部 1 次成功）
      ✓ 关键 case（pico_sft_237277_v0 因果矛盾）1 次修复成功
      ✓ 第 1 轮识别问题更全面（9/29 需修复）
      ✓ 价格便宜（flash 级别）

    MiniMax-M3:
      ✗ 修复效率 85.7%（7 条需修复，1 条需要 2 次）
      ✗ 关键 case 需要 2 次修复（第 1 次改得不彻底）
      ✗ 第 1 轮判断较宽松（7/29 需修复，可能漏掉问题）
      ✗ 价格相同但质量略差

    gpt-5.6-luna:
      ✗ 倾向于"换措辞"而非"真正改动作或结果"
      ✗ 看到 FIX OPTIONS 但不执行

    差异 Case 详情（3 条不同结果）：
      - pico_sft_232482_v0:  gemini 需修复，MiniMax 直接过（MiniMax 可能漏判）
      - pico_sft_237277_v0:  gemini 1 次修复成功，MiniMax 需要 2 次（MiniMax 质量差）
      - pico_pref_49863_v0:  gemini 需修复，MiniMax 直接过（MiniMax 可能漏判）

    结论：gemini-3.8-flash 在修复质量、效率、严格度上都优于 MiniMax-M3。
"""
import json
import sys
from pathlib import Path

# Add project root to sys.path so we can import as "src.xxx"
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 动态导入以数字开头的模块
import importlib
judge_module = importlib.import_module("src.04_judge_and_fix_forward")
process_one_record = judge_module.process_one_record


# ---------------------------------------------------------------------------
# 测试用例列表（真实数据，从 03 的产出里挑出来的问题 case）
# 加新 case 就往这个 list 里追加，别删旧的 —— 旧 case 是回归测试。
# ---------------------------------------------------------------------------
TEST_CASES = [
    {
        # Case 1: 空间方向错误 —— 瑕疵实际在 viewer's left，指令说 viewer's right
        "uid": "pico_sft_206205_v0",
        "issue": "spatial direction (left/right) mismatch",
        "expect": "review 应判 fail(grounded=false)，fix 后改成 viewer's left 再 pass",
        "instructions": [
            "Seamlessly remove the small, tear-like mark or blemish located under the subject's left eye (viewer's right) in the original image, ensuring the surrounding skin texture, tone, and lighting are perfectly matched to maintain a natural and unblemished appearance."
        ],
        "real_image_ref": "1c8080d7317306b2.jpg",
        "classify_info": {
            "categories": [
                {"category": "face_editing", "subcategory": "blemish_wrinkle"},
            ]
        },
    },
    {
        # Case 2: 动作-结果因果矛盾 —— 头向她自己的右边转是转离镜头，
        # 视线只会更远离镜头，不可能 "drift just past the camera"。
        # 单看每个分句都通顺，合起来才矛盾，所以必须结合图里当前姿态推理。
        "uid": "pico_sft_237277_v0",
        "issue": "action-result causality contradiction",
        "expect": "review 应判 fail(grounded=false)，note 里指出动作与结果矛盾",
        "instructions": [
            "Slightly rotate the woman's head approximately 5-10 degrees to her right, causing her gaze to drift just past the camera with a subtle shift in her expression towards thoughtful introspection, while maintaining the overall black and white aesthetic, dramatic lighting, and texture of her suit and skin."
        ],
        "real_image_ref": "01cf2d6bccd95ef7.jpg",
        "classify_info": {
            "categories": [
                {"category": "face_editing", "subcategory": "head_pose"},
                {"category": "face_editing", "subcategory": "micro_expression"},
            ]
        },
    },
]

# review 用强模型投票，fix 用中等模型 + 多轮重试（理由见文件头注释）
REVIEW_MODELS = ["gpt-5.6-sol", "gemini-3.8-flash", "claude-opus-5"]
FIX_MODEL = "gemini-3.8-flash"
MAX_FIX_RETRIES = 3

IMAGE_DIR = Path(
    "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/"
    "source_image_download/pico_download/outputs/source_images"
)


def run_case(case):
    print("\n" + "=" * 80)
    print(f"Testing case: {case['uid']}")
    print(f"  issue:  {case['issue']}")
    print(f"  expect: {case['expect']}")
    print("=" * 80)

    result = process_one_record(
        uid=case["uid"],
        instructions=case["instructions"],
        categories=case["classify_info"]["categories"],
        image_path=IMAGE_DIR / case["real_image_ref"],
        review_models=REVIEW_MODELS,
        fix_model=FIX_MODEL,
        max_fix_retries=MAX_FIX_RETRIES,
    )

    print("\n" + "=" * 80)
    print(f"RESULT: {case['uid']}")
    print("=" * 80)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    # 传 uid 只跑指定 case，不传就全跑
    wanted = sys.argv[1:]
    cases = [c for c in TEST_CASES if c["uid"] in wanted] if wanted else TEST_CASES
    if not cases:
        print(f"No case matched {wanted}. Available: {[c['uid'] for c in TEST_CASES]}")
        sys.exit(1)
    for case in cases:
        run_case(case)

