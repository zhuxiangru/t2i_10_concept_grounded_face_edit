"""Atomic Check Manager - Phase 0 and Phase C for v8 Architecture

This module implements:
1. Phase 0: determine_atomic_checks() - Generate atomic check items from instruction
2. Phase C: judge_atomic_checks_batch() - Score all atomic checks

Key concepts:
- Atomic check = scoring unit (e.g., "Is skin tone preserved?")
- ROI = evidence (not a scoring unit)
- Tool results = evidence (not a scoring unit)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from src.tools.llm_client.llm_client import call_mllm_refine


_DETERMINE_CHECKS_PROMPT = """You are analyzing an image edit instruction to determine atomic check items.

**Instruction**: {instruction}

**Task**: List ALL atomic check items needed to verify this edit.

An atomic check item answers ONE specific question, such as:
- "Did the target person achieve a slight smile?"
- "Is the skin tone preserved?"
- "Is the background unchanged?"

**Check Dimension Framework** (ensure coverage of relevant aspects):

1. Instruction Execution - Did the required modifications happen?
2. Person Attributes - Skin tone, facial features, expression, body structure
3. Other Entities - Clothing, accessories, objects, background elements
4. Spatial & Composition - Position, scale, occlusion, perspective
5. Image Quality & Blending - Fusion, clarity, lighting, artifacts
6. Output Specifications - File readability, dimensions, aspect ratio (if relevant)

**Coverage Strategy**:
- MUST include: Instruction execution checks (at least 1)
- MUST include: Preservation checks for non-target areas (at least 1)
- RECOMMENDED: Image quality checks for blending/fusion (at least 1)
- Select 3-10 atomic checks based on instruction complexity
- Only cover dimensions relevant to this specific instruction

For EACH check item, specify:
1. check_id: unique identifier (format: ac_<short_name>, e.g., "ac_smile_execution")
2. description: the question being checked (clear, specific)
3. requirement_mode: "modify" (M), "keep" (K), or "flexible" (F)
   - modify: this must change in the target
   - keep: this must stay the same in the target
   - flexible: either changed or unchanged is acceptable
4. hep_usage: which dimensions this check contributes to
   - hard_gate (bool): must pass for sample to qualify (H dimension)
   - edit_quality (bool): contributes to edit quality score (E dimension)
   - preserve_quality (bool): contributes to preservation score (P dimension)

**Guidelines**:
- Decompose the instruction into independent atomic checks
- For "modify" items: check execution success → set edit_quality=true
- For "keep" items: check preservation → set preserve_quality=true
- Set hard_gate=true for core requirements and critical preservation
- Balance thoroughness vs. redundancy (3-10 checks total)

Output JSON only:
{{
  "atomic_checks": [
    {{
      "check_id": "ac_smile_execution",
      "description": "目标人物是否实现轻微微笑",
      "requirement_mode": "modify",
      "hep_usage": {{
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }}
    }},
    {{
      "check_id": "ac_skin_tone_preserve",
      "description": "肤色是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {{
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }}
    }},
    {{
      "check_id": "ac_blending_quality",
      "description": "编辑区域是否融合自然无接缝",
      "requirement_mode": "flexible",
      "hep_usage": {{
        "hard_gate": false,
        "edit_quality": true,
        "preserve_quality": false
      }}
    }}
  ]
}}
"""


def _validate_atomic_checks(json_obj=None, **_kwargs):
    """Validate atomic checks structure"""
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"

    checks = obj.get("atomic_checks")
    if not isinstance(checks, list):
        return False, None, "atomic_checks must be a list"

    if len(checks) == 0:
        return False, None, "atomic_checks cannot be empty"

    for i, check in enumerate(checks):
        if not isinstance(check, dict):
            return False, None, f"check[{i}] not a dict"

        required_fields = ["check_id", "description", "requirement_mode", "hep_usage"]
        for field in required_fields:
            if field not in check:
                return False, None, f"check[{i}] missing '{field}'"

        if check["requirement_mode"] not in ("modify", "keep", "flexible"):
            return False, None, f"check[{i}] invalid requirement_mode: {check['requirement_mode']}"

        hep = check["hep_usage"]
        if not isinstance(hep, dict):
            return False, None, f"check[{i}] hep_usage must be a dict"

        for hep_field in ["hard_gate", "edit_quality", "preserve_quality"]:
            if hep_field not in hep:
                return False, None, f"check[{i}] hep_usage missing '{hep_field}'"
            if not isinstance(hep[hep_field], bool):
                return False, None, f"check[{i}] hep_usage.{hep_field} must be boolean"

    return True, obj, None


def determine_atomic_checks(
    instruction: str,
    src_path: str,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Phase 0: Determine atomic check items from instruction and source image.

    Args:
        instruction: Edit instruction
        src_path: Path to source image
        engine: Optional LLM engine override
        interaction_logger: Optional logger for tracking LLM calls

    Returns:
        List of atomic check item dicts, each with:
        - check_id: unique identifier
        - description: human-readable check question
        - requirement_mode: "modify" | "keep" | "flexible"
        - hep_usage: dict with hard_gate/edit_quality/preserve_quality bools

    Example:
        >>> checks = determine_atomic_checks("让目标人物轻微微笑", "src.jpg")
        >>> checks[0]
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "requirement_mode": "modify",
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False}
        }
    """
    prompt = _DETERMINE_CHECKS_PROMPT.format(instruction=instruction)

    call_kwargs = {
        "prompt": prompt,
        "image_paths": [str(src_path)],
        "post_verification_func": _validate_atomic_checks,
        "kwargs": {},
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v8_determine_atomic_checks",
    }
    if engine:
        call_kwargs["engine"] = engine

    try:
        result = call_mllm_refine(**call_kwargs)
        return result.get("atomic_checks", [])
    except Exception as e:
        # Fallback: return minimal check set
        return [
            {
                "check_id": "ac_fallback_general",
                "description": f"General edit check for: {instruction[:50]}",
                "requirement_mode": "modify",
                "hep_usage": {
                    "hard_gate": True,
                    "edit_quality": True,
                    "preserve_quality": False,
                },
                "_error": str(e),
            }
        ]


_JUDGE_CHECKS_PROMPT = """You are scoring atomic check items for an image edit.

**Instruction**: {instruction}

**Atomic Check Items** ({n} total):
{check_list}

**Available Evidence**:
- Tool results: {tool_summary}

**Detected ROIs** ({n_rois} regions, 归一化坐标 [0-1000]):
{roi_list}

注意：bbox格式为 [x_min, y_min, x_max, y_max]，坐标已归一化到[0, 1000]范围。
ROI 位置请结合下方"图像清单"中的差异热力图/边缘图判断，编辑区域在差异热力图上呈红色。

**图像清单**（按顺序附在下方，每张图的用途见下表）:
{image_manifest}

**可视化分析工具** (请参考这些图像辅助判断):
{viz_summary}

**这些工具是"线索"，不是"判决"**

这是本次判断最重要的一点，请务必遵守：

1. **工具图只用来定位，不用来定罪。** 差异热力图/色度变化图等会把差异放大显示（
   热力图按画面内的最大差值做归一化），因此图上"看起来有颜色"不等于"差异严重"。
2. **定位之后，回到图像2（Target）和图像1（Source）上用眼睛确认。**
   即：工具告诉你"看这里"，然后你自己看原图判断"这里的变化到底明不明显"。
3. **判据是"人眼是否容易察觉"，不是"像素是否有差异"。**
   任何图像经过生成/重编码都会有像素级差异（噪声、纹理重采样、轻微色彩漂移），
   这些属于**可接受的技术性差异**，不应扣分。只有当变化**人眼一看就能察觉**
   （颜色明显不同、纹理明显改变、结构明显变形、物体明显增减）时，才算不可接受的差异。
4. **背景保持类检查**尤其适用此原则：背景有轻微重采样噪声是正常的；
   只有当背景出现**肉眼可见的**改动（如天空颜色变了、岩石纹理被重绘、出现原本没有的物体）才算失败。
   请结合图像1和图像2直接对比，不要仅凭差异热力图上"有颜色"就判断背景被大范围改动。

**如何使用可视化工具** (根据检查项灵活选择，不必全部使用):

1. 🎨 **50%叠图 (Color Overlay)**
   - 用途: 检查错位(重影)和色彩偏移
   - 适用场景:
     * 判断对齐质量 (错位会产生明显重影)
     * 判断色彩保持 (颜色偏移会很明显)
     * 判断编辑融合自然性

2. 💡 **亮度变化图 (Brightness Change)**
   - 用途: 红色=变亮区域，蓝色=变暗区域，灰色=不变
   - 适用场景:
     * 判断光照变化是否自然
     * 判断皮肤色调保持 (面部不应有大面积亮度变化)
     * 判断整体曝光一致性

3. 🌈 **色度变化图 (Chroma Change)**
   - 用途: 热力图显示颜色饱和度变化，暖色=变化大
   - 适用场景:
     * 判断颜色保持质量
     * 判断是否引入不自然的色彩偏移
     * 判断饱和度调整是否合理

4. 🔥 **差异热力图 (Difference Heatmap)**
   - 用途: 定位"哪里有差异"，暖色=差异相对大，冷色=差异相对小
   - ⚠️ 注意: 此图按画面内最大差值归一化显示。若画面某处存在极端差异
     （如编辑目标边缘），其余位置的相对小差异也会被显示成暖色。
     **暖色 ≠ 差异严重，它只表示"这里比最平的地方有差异"。**
   - 适用场景:
     * 快速定位主要变化区域在哪 (定位用)
     * 定位后，回到图像1/图像2 确认该处变化是否人眼明显

5. 📐 **Canny边缘叠加 (Edge Overlay)**
   - 用途: 绿色=源图边缘，红色=目标图边缘
   - 适用场景:
     * 判断结构/轮廓保持 (两者应高度重合)
     * 判断编辑是否破坏了原有结构
     * 判断五官/物体形状是否改变

6. ⚫ **Canny边缘对比 (Edge Comparison on Black)**
   - 用途: 白色=共享边缘，红色=仅目标有(新增)，青色=仅源图有(丢失)
   - 适用场景:
     * 判断哪些边缘被添加或移除
     * 判断编辑对结构的影响
     * 识别不应该改变但改变了的边缘

7. 🔍 **SIFT特征点匹配 (Feature Matching)**
   - 用途: 显示源图和目标图之间的特征点对应关系
   - 适用场景:
     * 判断几何对应关系是否合理 (线条应连接对应位置)
     * 判断是否有不合理的变形
     * 判断全局几何一致性

**使用建议**: 不同检查项可能需要参考不同的工具。例如:
- 检查"表情是否自然": 主要看原图对比和差异热力图
- 检查"背景保持": 先在差异热力图上定位，再回到原图对比确认是否肉眼可见
- 检查"皮肤色调保持": 主要看亮度变化图、色度变化图
- 检查"结构保持": 主要看Canny边缘对比
根据具体检查项的要求，选择最相关的工具进行判断。

**Task**: Score EACH atomic check item from 0 to 10.

**评分总原则 —— 看"人眼是否容易察觉"，不看"像素是否有差异"**:
- 图像经过生成/重编码必然产生像素级差异（噪声、纹理重采样、轻微色彩漂移、
  热力图归一化放大）。这些**技术性差异**不算问题，不扣分。
- 只有当变化**人眼直接看就能察觉**时，才按严重程度扣分。
- 自问: "把图像1和图像2并排放在普通人面前，不提示、不放大，他能看出这里变了吗？"
  看不出 → 不扣分；一眼看出 → 按可见程度扣分。

Scoring guide:
- 10: Perfect execution/preservation
- 9: Excellent, minor imperfections
- 8: Good, noticeable but acceptable issues
- 7: Acceptable threshold (minimum for hard_gate)
- 6: Below acceptable, clear issues
- 0-5: Poor to failed

For each check, provide:
1. quality_score: 0-10 integer
2. status: "pass" (≥7), "fail" (<7), "unknown", or "error"
3. confidence: "certain" or "plausible"
4. visual_observation: what you observe **in the original images (图像1 和 图像2)** —
   用眼睛在原图上看到的、人眼可察觉的现象，不要只复述工具图上的颜色分布
5. reasoning: why you gave this score — 说明该变化是否人眼可察觉、影响范围多大

Output JSON only with EXACTLY {n} entries in the SAME ORDER:
{{
  "results": [
    {{
      "check_id": "{first_check_id}",
      "quality_score": 9,
      "status": "pass",
      "confidence": "certain",
      "visual_observation": "目标人物嘴角上扬，呈现轻微微笑",
      "reasoning": "微笑自然、程度适中，符合指令要求"
    }},
    ...
  ]
}}
"""


def _validate_judge_results(json_obj=None, **kwargs):
    """Validate judge results structure"""
    n = kwargs.get("n_expected")
    obj = json_obj

    if not isinstance(obj, dict):
        return False, None, "not a dict"

    results = obj.get("results")
    if not isinstance(results, list):
        return False, None, "results must be a list"

    if n is not None and len(results) != n:
        return False, None, f"expected {n} results, got {len(results)}"

    for i, result in enumerate(results):
        if not isinstance(result, dict):
            return False, None, f"results[{i}] not a dict"

        required = ["check_id", "quality_score", "status", "confidence"]
        for field in required:
            if field not in result:
                return False, None, f"results[{i}] missing '{field}'"

        score = result["quality_score"]
        if not isinstance(score, (int, float)) or not (0 <= score <= 10):
            return False, None, f"results[{i}] quality_score must be 0-10, got {score}"

        if result["status"] not in ("pass", "fail", "unknown", "error"):
            return False, None, f"results[{i}] invalid status: {result['status']}"

        if result["confidence"] not in ("certain", "plausible"):
            return False, None, f"results[{i}] invalid confidence: {result['confidence']}"

    return True, obj, None


def judge_atomic_checks_batch(
    atomic_checks: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    rois: List[Dict],
    tool_results: Dict,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> List[Dict]:
    """Phase C: Score all atomic checks in one batch call.

    Args:
        atomic_checks: List from determine_atomic_checks() (Phase 0)
        src_path: Source image path
        tgt_path: Target image path
        instruction: Edit instruction
        rois: ROIs from Phase A (evidence)
        tool_results: Tool outputs from Phase B (evidence)
        engine: Optional LLM engine override
        interaction_logger: Optional logger

    Returns:
        List of atomic check results, each combining the input check definition
        with the scoring result:
        - check_id, description, requirement_mode, hep_usage (from input)
        - quality_score, status, confidence (from scoring)
        - evidence: relevant_rois, tool_results, visual_observation, reasoning
    """
    if not atomic_checks:
        return []

    # Format check list for prompt
    check_lines = []
    for i, check in enumerate(atomic_checks):
        check_lines.append(
            f"  [{i}] {check['check_id']}\n"
            f"      Question: {check['description']}\n"
            f"      Mode: {check['requirement_mode']}"
        )
    check_list_str = "\n".join(check_lines)

    # Format ROI list for prompt
    roi_lines = []
    for i, roi in enumerate(rois):
        bbox = roi.get('bbox', [])
        label = roi.get('label', 'unknown')
        hypothesis = roi.get('hypothesis', '')
        roi_lines.append(
            f"  [{i+1}] {label}: {hypothesis}\n"
            f"      bbox: {bbox}"
        )
    roi_list_str = "\n".join(roi_lines) if roi_lines else "  (无检测到的ROI)"

    # Prepare visualization images for LLM.
    #
    # Images 1-2 are the raw source/target. The ROI-annotated pair is NOT sent:
    # the detector emits many overlapping boxes (18 in a typical case, several
    # of them near-duplicates), so red rectangles on the picture are unreadable
    # and add weight for no gain. The bbox list above plus the diff heatmap give
    # the judge the same spatial information.
    import cv2
    import tempfile
    from pathlib import Path

    viz_paths = []
    viz_descriptions = []
    image_manifest = []      # (image_number, label) for the prompt
    temp_dirs = []           # every tmpdir we create, so all get cleaned up

    # JPEG keeps the same visual token count as PNG (the API rescales by
    # resolution) while cutting the base64 payload by roughly an order of
    # magnitude. Quality 85 is well past the point a judge can tell.
    JPEG_QUALITY = 85

    def write_image_for_llm(img_bgr, output_path):
        """Write a BGR image as JPEG, keeping the judge payload small."""
        cv2.imwrite(
            str(output_path), img_bgr,
            [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY],
        )
        return output_path

    def add_source_pair(src_file, tgt_file):
        """Copy the original source/target in, recompressed as JPEG."""
        tmpdir = Path(tempfile.mkdtemp(prefix='v9_judge_pair_'))
        temp_dirs.append(tmpdir)

        for source_file, label, stem in (
            (src_file, 'Source image (原图)', 'source'),
            (tgt_file, 'Target image (生成图)', 'target'),
        ):
            img = cv2.imread(str(source_file))
            if img is None:
                continue
            out = tmpdir / f'{stem}.jpg'
            write_image_for_llm(img, out)
            viz_paths.append(str(out))
            image_manifest.append((len(viz_paths), label))

    add_source_pair(src_path, tgt_path)

    visualization_results = tool_results.get('visualization', {})
    if visualization_results:
        tmpdir = Path(tempfile.mkdtemp(prefix='v9_judge_viz_'))
        temp_dirs.append(tmpdir)

        # Define the order and descriptions for visualization tools
        viz_tools = [
            ('overlay_color', '🎨 50%叠图 (Color Overlay): 源图和目标图50%混合，用于观察色彩变化和错位(重影)'),
            ('overlay_brightness', '💡 亮度变化图 (Brightness Change): 显示亮度增加(红)和减少(蓝)的区域'),
            ('chroma_change', '🌈 色度变化图 (Chroma Change): 显示颜色饱和度变化的热力图(暖色=饱和度变化大)'),
            ('diff_heatmap', '🔥 差异热力图 (Difference Heatmap): 红色=变化大，蓝色=变化小'),
            ('canny_overlay', '📐 Canny边缘叠加 (Edge Overlay): 源图(绿)和目标图(红)的边缘对比，判断结构保持'),
            ('canny_black', '⚫ Canny边缘对比 (Edge Comparison): 黑底上显示边缘，红色=仅源图有，青色=仅目标图有，白色=共享边缘'),
            ('sift_keypoints_overlay', '🔍 SIFT特征点匹配 (Feature Matching): 显示源图和目标图之间的特征点对应关系'),
        ]

        for tool_name, description in viz_tools:
            viz_result = visualization_results.get(tool_name)
            if viz_result and viz_result.get('status') == 'success':
                img_array = viz_result.get('image')
                if img_array is not None:
                    viz_path = tmpdir / f"{tool_name}.jpg"
                    # run_visualization_tools returns RGB; cv2 writes BGR
                    img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                    write_image_for_llm(img_bgr, viz_path)
                    viz_paths.append(str(viz_path))
                    viz_descriptions.append(description)
                    # Short label for the manifest, e.g. "50%叠图 (Color Overlay)"
                    short = description.split(':')[0].strip()
                    image_manifest.append((len(viz_paths), short))

    # Build visualization summary for prompt
    if viz_descriptions:
        viz_summary = "\n".join(f"  - {desc}" for desc in viz_descriptions)
    else:
        viz_summary = "  (无可视化工具)"

    # Build the ordered image manifest so the judge can map each picture to a
    # purpose. Order here MUST match the order images are appended below.
    if image_manifest:
        image_manifest_str = "\n".join(
            f"  图像{n}: {label}" for n, label in image_manifest
        )
    else:
        image_manifest_str = "  (无图像)"

    # Summarize tool results
    tool_summary = ", ".join(tool_results.keys()) if tool_results else "none"

    prompt = _JUDGE_CHECKS_PROMPT.format(
        instruction=instruction,
        n=len(atomic_checks),
        check_list=check_list_str,
        n_rois=len(rois),
        roi_list=roi_list_str,
        tool_summary=tool_summary,
        image_manifest=image_manifest_str,
        viz_summary=viz_summary,
        first_check_id=atomic_checks[0]["check_id"],
    )

    # Every picture the judge sees, in the same order as image_manifest.
    all_image_paths = viz_paths

    call_kwargs = {
        "prompt": prompt,
        "image_paths": all_image_paths,
        "post_verification_func": _validate_judge_results,
        "kwargs": {"n_expected": len(atomic_checks)},
        "response_format": {"type": "json_object"},
        "interaction_logger": interaction_logger,
        "logger_stage": "v8_judge_atomic_checks",
    }
    if engine:
        call_kwargs["engine"] = engine

    try:
        result = call_mllm_refine(**call_kwargs)
        judge_results = result.get("results", [])
    except Exception as e:
        # Fallback: return error results
        judge_results = [
            {
                "check_id": check["check_id"],
                "quality_score": 0,
                "status": "error",
                "confidence": "plausible",
                "visual_observation": "",
                "reasoning": f"Judge error: {e}",
            }
            for check in atomic_checks
        ]
    finally:
        # Clean up every temporary directory. Previously only temp_files[0]'s
        # parent was removed, which leaked the visualization tmpdir on each run.
        import shutil
        for tmp in temp_dirs:
            shutil.rmtree(tmp, ignore_errors=True)

    # Merge check definitions with judge results
    merged = []
    for check, judge_res in zip(atomic_checks, judge_results):
        merged_item = {
            # From Phase 0
            "check_id": check["check_id"],
            "description": check["description"],
            "requirement_mode": check["requirement_mode"],
            "hep_usage": check["hep_usage"],

            # From Phase C
            "quality_score": judge_res.get("quality_score", 0),
            "status": judge_res.get("status", "error"),
            "confidence": judge_res.get("confidence", "plausible"),

            # Evidence. tool_results lives on the parent record (see
            # judge_one), not duplicated here: copying it into every check
            # multiplied the same blob by the number of checks.
            "evidence": {
                "relevant_rois": _find_relevant_rois(check, rois),
                "visual_observation": judge_res.get("visual_observation", ""),
                "reasoning": judge_res.get("reasoning", ""),
            },
        }
        merged.append(merged_item)

    return merged


def _find_relevant_rois(check: Dict, rois: List[Dict]) -> List[Dict]:
    """Find ROIs relevant to this atomic check (simple keyword matching).

    This is a simplified version. A more sophisticated implementation could:
    - Use semantic similarity between check description and ROI labels
    - Let the LLM explicitly tag which ROIs are relevant during judging
    - Pre-map check types to ROI categories
    """
    description = check.get("description", "").lower()
    keywords = _extract_keywords(description)

    relevant = []
    for roi in rois:
        roi_label = roi.get("label", "").lower()
        if any(kw in roi_label or kw in description for kw in keywords):
            relevant.append({
                "bbox": roi.get("bbox"),
                "label": roi.get("label"),
                "dp_category": roi.get("dp_category"),
            })

    return relevant


def _extract_keywords(text: str) -> List[str]:
    """Extract check-relevant keywords from description.

    Very simple implementation - just looks for common entity words.
    """
    # Common check targets
    targets = [
        "smile", "微笑", "face", "脸", "eye", "眼", "mouth", "嘴",
        "skin", "肤", "hair", "发", "background", "背景",
        "color", "颜色", "light", "光", "position", "位置",
    ]

    return [t for t in targets if t in text.lower()]
