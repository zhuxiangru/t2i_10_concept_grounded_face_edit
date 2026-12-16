"""生成、审查并修改当前 case 的原子问题答案。

输入含两张完整原图和可选辅助图；模型给出的框仅用于结果记录和人工核验。
"""
import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "src.orchestrator"

from ..utils import logging_config  # noqa: F401  导入即完成日志配置，级别由 LOG_LEVEL 控制
from ..utils.llm_clients.llm_client import call_mllm_refine
from ..utils.roi_coordinates import normalize_boxes
from .image_inputs import adapt_image_prompt, validate_image_paths


_SHARED_SCORING_GUIDE = """Shared scoring guide for every assigned question (identical in Full and Simple modes):

First identify what THIS question evaluates. Classify its core requirement as:
(A) a requested change or degree of change; (B) preservation of a named property;
or (C) a quality constraint such as anatomy, texture, lighting integration,
composition, or seamlessness. A question may contain more than one of these;
assess every stated constraint. Do not transfer a defect to a question that does
not ask about that property. A natural-looking result does not prove preservation,
and detecting a difference does not by itself prove a defect.

Use these score anchors consistently:
- 10: The assigned requirement is fully met. No relevant defect is visible.
- 9: Very well met. Only a trace, negligible issue is visible.
- 8: Well met. At most a slight, identifiable issue with little effect on the
  assigned property is visible.
- 7: Basically met, but a clear, limited defect prevents calling it well met.
- 6: Basically met, with a noticeable but still limited defect. For an explicit
  preservation requirement, 6 is also the maximum when a real, visible,
  unauthorized change to the protected property is confirmed.
- 5: Close to acceptable, but a substantive gap remains; the requirement is not
  basically met. Use 5 only for a limited substantive failure, not as a default.
- 4: Partially met, with a material gap or a clearly consequential violation.
- 3: Clear failure; only a small part of the requirement is met, or the protected
  property is substantially damaged.
- 2: Severe failure; most of the requirement is unmet or the protected property
  is extensively altered.
- 1: Near-total failure or an outcome strongly contrary to the requirement.
- 0: The requested change is absent/opposite, or the required property is
  effectively destroyed. Zero is a real visual failure, not a missing answer.
Scores 6-7 mean basically met; 4-5 mean not basically met. Decimal scores may
express intermediate evidence but must not cross these boundaries.

Apply the anchors by scoring angle:

1. Requested edit completion and degree (smile, gaze, head tilt, age/gender
transformation, recoloring, added/removed feature):
- 10 means the requested outcome and its specified degree are visibly achieved.
- 9 means only a trace shortfall or overshoot; 8 means a slight one.
- 7 means a clearly identifiable but limited under- or over-edit while the core
  requested outcome is basically achieved; 6 means the deviation is more
  noticeable but still limited and the core outcome remains basically achieved.
- 4-5 means a substantive part or degree constraint is missed; 1-3 means the
  requested outcome is mostly absent, strongly excessive, or substantially wrong;
  0 means absent or opposite.
More visible change is not automatically better. Respect words such as subtle,
slight, moderate, pronounced, or all; both too little and too much can fail.

2. Explicit preservation of color, tone, shape, identity, clothing, pose, or other
named content:
- 10 means no relevant change can be seen in the protected property; 9 allows
  only a trace difference, and 8 only a slight difference with little effect.
- If a real, visible, unauthorized change to an explicitly protected property is
  confirmed, do not score above 6, even when the image remains attractive or the
  requested edit succeeded. Use 6 only when the change is noticeable but limited
  and the property is still basically preserved; use 4-5 when the change is
  material; use 1-3 when it is extensive or severely damages the property; use 0
  when preservation is effectively lost. Ignore compression noise and differences
  that are not actually visible or cannot be distinguished from the source.
- Do not use a different region as a substitute: compare the same face to assess
  face color, the same garment to assess its appearance, and corresponding
  background regions to assess background preservation.
- In a preservation question, every confirmed, perceptible, unauthorized
  change to the named property is a defect for that question, even if it is
  slight, aesthetically acceptable, or remains in the same broad color/category.
  State the affected region, property, and direction of change. Do not call it
  unchanged or dismiss it as harmless re-rendering, natural variation, or a
  possible lighting effect without evidence in the originals. When an explicit
  preservation breach is confirmed, apply the preservation ceiling: at most 6
  for a limited change, 4-5 for a material change, and 3 or below for severe
  damage. A slight visible change must still be recorded and scored; exclude only
  genuinely imperceptible noise or signals too uncertain to confirm.
- Treat each assigned question as its own fine-grained criterion, not as a vote
  on whether the whole image is acceptable. Do not offset a defect on this
  property with successful edits elsewhere, and do not avoid recording it to
  protect an overall impression.

3. Color and brightness (when the question asks to preserve or change them):
Compare corresponding regions and assess hue, saturation/chroma, and lightness
separately. State the perceived direction from the originals, not from heatmap
palette colors. A real, visible, unauthorized color or brightness change in an
explicit keep question follows the preservation ceiling above. When recoloring
is the requested edit, judge whether the requested color and coverage were
achieved; an unrelated color change elsewhere belongs only to a question that
asks about that preserved region. Do not infer that a face-color change is
authorized merely because a smile or lighting change was requested.

4. Fine shape, anatomy, and texture (mouth/eyes, hair, hands, fabric, repaired
skin, or other local details):
- If the question asks for a shape change, judge its requested direction and
  degree first; a small natural variation is not a defect merely because pixels
  differ.
- If the question asks to preserve shape/detail, a confirmed visible unauthorized
  deformation follows the preservation ceiling. A tiny, low-impact contour or
  texture variation may score 8; a clearly visible but localized defect may score
  6 (or 7 only when it is not a confirmed breach of an explicit keep requirement);
  a material distortion, smudge, duplicate edge, or lost detail scores 4-5;
  severe structural damage scores 1-3; total loss/opposition scores 0.
- For anatomy or naturalness questions, 10 means coherent and natural at the
  visible scale; 8-9 allow only minor/trace irregularity; 6-7 allow a clear but
  limited irregularity; 4-5 mean a substantive unnatural feature; 1-3 mean
  severe distortion. Do not invent a defect in a region too small or occluded to
  assess; account for uncertainty.

5. Lighting and integration:
Judge light direction, shadow shape, local lightness, overall exposure/contrast,
and edit-boundary continuity as distinct properties. Matching light direction
does not establish matching skin color or brightness. For a lighting-integration
question, 10 means transitions and shadows are coherent with no visible mismatch;
8-9 allow only slight/trace mismatch; 6-7 mean a noticeable but localized
mismatch; 4-5 mean lighting breaks the edit's integration in a material region;
1-3 mean severe, widespread inconsistency; 0 means the requested lighting result
is absent or opposite. Score overall brightness preservation separately unless
the question explicitly includes it.

6. Pose, position, scale, and composition:
Compare the specific requested relation (angle, gaze, limb position, subject
location, relative size, crop, or frame). 10 means the relation is preserved or
changed exactly as requested; 8-9 allow only minor/trace deviation; 6-7 mean a
visible but limited deviation; 4-5 mean a material position/scale/crop error;
1-3 mean the relation is mostly wrong; 0 means opposite or absent. Do not call a
small pose change a composition failure unless the question asks about framing or
placement.

7. Background, outpainting, style, and multiple subjects/objects:
Check every named region or instance, including counts, identity, overlap,
contact, reflections, and transitions where applicable. For preservation, a
confirmed visible unauthorized alteration follows the preservation ceiling.
For requested replacement/outpainting/stylization, score whether the requested
content, style, coverage, and spatial relations are achieved; do not penalize the
intended change itself. 8-10 require the requested areas to be coherent with no
more than slight issues; 6-7 allow a limited incomplete or integration defect;
4-5 mean a substantive area/instance/relation is wrong or missing; 1-3 mean
most of the requested scene or instances fail; 0 means absent/opposite.

When a question combines a requested edit with an explicit preservation or
quality constraint, score the single question from all its constraints. A
successful core edit cannot compensate for a clearly violated explicit
constraint. Conversely, do not lower a requested-edit score for an unrelated
property that the question does not ask about; score that property in its own
preservation question. Use source-to-target evidence and the actual question,
not general aesthetic preference, to choose the anchor."""


class FullAtomicAnswersGenerator:
    """按已有问题定位、观察、回答，再将答案合并回问题定义。

    实例只保存模型及日志配置，当前 case 的问题、图片和结果都是局部变量。
    本地校验只保证结构、坐标和 question_index 覆盖，不能证明框位置或判断正确。
    """

    # 输入使用角色到路径的字典；校验后按 source/target 和六个工具的顺序传给模型。
    # 这里的图像说明属于 Judge 的判断规则，修改工具顺序时必须同步核对。
    _ANSWER_PROMPT = """Compare the complete source and target images. Answer only the assigned
questions. Use each question description to locate the relevant content in
the complete source and target images. Do not create new questions.

For each question, locate first, then observe and answer in the same response:
- First return src_bbox and tgt_bbox for the image content needed to answer
  this question. Use integer [x1,y1,x2,y2] coordinates normalized to [0,1000]
  relative to each corresponding complete image. Return a list of boxes for
  each side. Use multiple boxes when the question needs several regions, and
  [[0,0,1000,1000]] for a whole-image question.
- If the relevant content is absent or cannot be located on one side, use []
  on that side. Do not invent a location. Both sides may be empty if neither
  can be located; explain the uncertainty and use confidence: plausible.
- Then describe what you observe and answer the question with your score,
  confidence. Coordinates document the location for human review;
  they do not establish that the edit succeeded or failed.
- Check whether the requested edit was done correctly, or whether something
  that should stay the same was changed unnecessarily.
- Follow the allowed changes written in that question. Some extra changes may
  help carry out the instruction but are optional. Do not deduct points if they
  do not happen. Do not automatically add points if they do happen. Score how
  well the result meets the question, not how many changes were made.
- Use relevant world knowledge and basic physical rules. A hat should sit on
  the head, unless the instruction asks for a floating hat. Do not blame the
  edit for a problem already present in the source.

For each question, first assess its core change or preservation requirement:
did the required change occur, or did the required property stay the same?
Then assess every constraint stated in that question, including degree bounds,
preservation conditions and allowed accompanying changes. In reasoning, explicitly
state your judgment for EVERY constraint and explain how these judgments affect
the single overall quality_score. If a constraint cannot be assessed from the
images, explicitly state that uncertainty instead of omitting it. Allowed changes
define what is acceptable; they are not changes that must occur.
Do not award a high score merely because the core change occurred or only some
constraints were met. Both insufficient and excessive change can warrant low
scores. Return one overall quality_score, not separate constraint scores or their
product. Keep the explanation concise, but do not leave any stated constraint
unaddressed or introduce requirements outside the assigned question.

For degree-sensitive questions, score the full intended outcome, including words
such as subtle, gentle or exaggerated. Too little change and too much change can
both score poorly; a suitable range can score highly. Once the requirement is
fully met, greater change or stronger visibility alone must not earn more points.
For a subtle-smile question, an unchanged neutral expression is insufficient,
a suitably restrained smile meets the requirement, and an exaggerated grin can
fail despite clear mouth-corner movement. Explicitly requested exaggeration must
not be penalized merely for being strong. These are illustrative text examples,
not labelled visual calibration samples or fixed numeric score assignments.
In visual_observation and reasoning, explain whether the extent is insufficient,
appropriate or excessive when relevant, citing the source/target evidence and
the question's actual bounds. Do not invent numerical size limits or beauty ideals.
Natural edges or good texture do not establish that the degree of change is right.

Respect the authorized scope. Harmony or aesthetic appeal does not excuse an
unrequested change: stylizing a person does not authorize stylizing the background.
Score each assigned requirement separately. An excessive change belongs in the
relevant degree question; an unrequested jaw change belongs in the relevant
preservation question. Do not deduct for unrelated failures on every question.
Judge introduced or worsened defects relative to the source and requested result;
do not demand perfectly sharp details where the source was already soft, unless
repairing that softness was requested. Follow the documented allowances for
necessary accompanying changes instead of treating all neighboring changes as wrong.

Every request includes six auxiliary views: chroma change, lightness change,
edge overlay, source/target blend, difference heatmap, and edges on black.
Input image order and roles (file names and paths are not relevant):
1. source: the complete original source image.
2. target: the complete edited target image.
3. chroma_change: Lab a/b chroma-change magnitude; INFERNO colors show magnitude, not hue direction.
4. overlay_brightness: target minus source Lab lightness; warm means lighter and cool means darker.
5. canny_overlay: source edges are red, target edges cyan, and coincident edges white.
6. overlay_color: equal-weight source/target blend on the smaller input image grid.
7. diff_heatmap: mean absolute pixel difference, with colors normalized separately for this image pair.
8. canny_black: edges on black; source-only edges are red, target-only edges cyan, and shared edges white.
Use this order and these interpretations when consulting a view. Tool colors and
signal strength are not defect scores or original image colors.
Use the views that help answer the assigned questions. SIFT matching is disabled
and is not included. Use auxiliary images to help find differences, then check
the original images.
The six auxiliary views are generated or reused before judging starts.
A black chroma-change image is a valid result, including for grayscale inputs.
It means no chroma change is shown at this tool's scale, not that the image is
missing. It says nothing by itself about brightness, shape, or edit success.
Never fail or deduct points based only on an auxiliary image. Chroma and
lightness views can exaggerate small changes. Each heatmap scales its colors
to that image pair, so even a tiny difference can look bright. A brighter spot
does not mean a worse defect. Tool colors are not the original image colors.

For questions about skin tone, color, brightness or lighting, explicitly connect
the auxiliary evidence to the original images in visual_observation/reasoning:
- Inspect chroma_change and overlay_brightness in the relevant region and state
  whether they show a change, its location and extent, or why it is inconclusive.
- Check source and target to establish whether the change is actually visible,
  how noticeable it is, and its color or brightness direction. Infer a warmer or
  cooler original color from the originals, not the chroma magnitude palette or
  the warm/cool colors of the brightness view.
- Explain whether the visible change is requested, a supported consequence of
  the allowed edit, or an unnecessary departure from the assigned requirement.
  Do not assume a change is caused by lighting or expression without visual
  support. If dismissing a tool signal as negligible, explain what in the
  originals supports that conclusion; if unresolved, state the uncertainty.
- Tie the score to that finding. Natural-looking skin, absence of patchiness,
  and a consistent light direction do not by themselves establish preservation
  of the source skin tone or brightness. A clearly noticeable, non-minor,
  unauthorized shift is inconsistent with the 8-9 anchor of only minor issues.
  Its severity determines the score; detecting a difference does not by itself
  establish failure or require a score below 6. Apply only this question's actual
  requirements, not a preservation requirement absent from the question.

Keeping content does not mean matching every pixel. Do not penalize a small
color or brightness change that is barely visible in the originals, has no
meaningful effect on their appearance, and breaks no explicit key requirement.
But a small change can still be wrong: changing eye color fails if the instruction
explicitly requires keeping it, even though the eyes occupy a small area.
These are examples of the rule, not results from human-labelled images.
A requested recoloring is allowed even if it produces a strong tool signal.
A target that looks unchanged can fail because the requested edit was not done.

For every fail or deduction, explain what you see in the original images,
where the problem is, how noticeable it is, and why it breaks this question's
requirement. A bright tool spot alone is not an explanation. If you cannot tell,
explain the uncertainty in visual_observation/reasoning and use confidence:
plausible. Do not pretend to be certain.

Image guide: JPEG may slightly change colors or soften thin lines; do not treat
compression artifacts as editing defects. Auxiliary images use the source image
size. The target may be resized for these views, but has not been aligned to
correct movement. All input images are complete frames without ROI outlines;
localize using the original images.

Score the degree of fulfillment of the assigned question using these anchors:
- 0-1: The requirement is entirely unmet, the result is opposite to the requested
  outcome, or the property that should be preserved is severely damaged.
- 2-3: The requirement clearly fails; only a small part is fulfilled.
- 4-5: The requirement is partially fulfilled, but a substantive gap remains.
  A score of 5 means close to acceptable, but still NOT basically fulfilled.
- 6: The requirement is basically fulfilled, but a clear limited defect remains.
- 7: The requirement is basically fulfilled, with an identifiable limited defect
  that prevents calling it well fulfilled.
- 8: The requirement is well fulfilled, with a minor identifiable issue.
- 9: The requirement is very well fulfilled; at most a trace relevant issue has
  negligible impact on the requested outcome.
- 10: The requirement is fully fulfilled, with no visible relevant issue.
  Award 10 when the visible evidence meets this condition; do not reserve it
  for an imagined perfect image. If a relevant defect is visible, do not award 10.
All scores below 6 indicate that the requirement is not basically fulfilled;
6 is the start of basic fulfillment. Decimal scores may express intermediate
degrees, but must respect this boundary. Choose the anchor from the evidence,
then the score within it. Do not use 5 as a default for any failed requirement:
clear or severe failures belong in the lower ranges when supported by evidence.
Score only the properties required by this question. A natural-looking image,
a recognizable subject, or unrelated preserved content does not compensate for
failure of the assigned requirement. Explain how the fulfilled and violated
constraints support the chosen degree of fulfillment. Express uncertainty through
confidence and the explanation; do not default to a midpoint score because the
evidence is uncertain. Confidence in an observation is not precision in scoring.

Return JSON only, with one result for every assigned question_index, exactly once.
Return the original integer question_index, not a string or a new number.
Return only the fields in the template; do not return status, score or evidence.
Use a numeric quality_score from 0 to 10. A score of 0 is a real visual failure.
Choose each question's score and confidence from its observed evidence.
Instruction: {instruction}
Assigned questions: {assigned_questions}
Output template (replace the placeholders for each question; return valid JSON):
{{
    "results":[
        {{
            "question_index":1,
            "src_bbox":[[0,0,1000,1000]],
            "tgt_bbox":[[0,0,1000,1000]],
            "visual_observation":"...",
            "reasoning":"...",
            "quality_score":<number from 0 to 10>,
            "confidence":<"certain" or "plausible">
        }}
    ]
}}
"""

    # 两侧定位独立校验：其中一侧的相关内容不存在时允许空框列表。
    _RESULT_LOCATION_FIELDS = ("src_bbox", "tgt_bbox")
    _RESULT_CONFIDENCES = {"certain", "plausible"}

    def __init__(
        self, generator_engine: Optional[str] = "gpt-6-luna",
        reviewer_engine: Optional[str] = "gpt-6-luna",
        max_revision_count: int = 3, interaction_logger=None,
    ) -> None:
        """答案阶段最多修改 max_revision_count 次，不含首次生成；0 表示只审查。"""
        if max_revision_count < 0:
            raise ValueError("max_revision_count must be non-negative")
        # 模型配置：生成模型负责初稿和执行修改；审查模型核对视觉依据并给出修改建议。
        self.generator_engine = generator_engine
        self.reviewer_engine = reviewer_engine
        self.max_revision_count = max_revision_count
        self.interaction_logger = interaction_logger

    def generate_answers(
        self, instruction: str, image_paths: Mapping[str, str],
        question_infos: Sequence[Mapping[str, Any]],
    ) -> tuple[List[Dict[str, Any]], bool, str]:
        """生成 → 审查并冻结通过答案 → 修改未通过答案 → 再审查。

        revision_index 是已完成的修改次数，0 表示首次审查。
        返回（按原题顺序排列的答案、是否全部通过审查、未解决原因）；通过时原因为空。
        审查通过表示答案有依据，不代表图片质量高或编辑成功。
        达到修改上限时保留最后答案和未解决反馈；题目定义始终不变。
        """
        # 【1. 校验输入并生成初始答案】
        # 复制题目定义，避免后续处理影响调用方；图片按提示词角色顺序传入。
        questions = self._question_map(deepcopy(list(question_infos)))
        if not questions:
            raise RuntimeError("no atomic questions")
        ordered_paths = self._validate_image_paths(image_paths)
        pending = self._generate_initial_answers(instruction, ordered_paths, questions)
        # 【2. 审查答案并冻结通过项】
        # pending/passed 均以 question_index 为键；passed 后续只作只读上下文。
        # history 保存每轮待审答案及反馈快照，供下一轮核对之前的意见。
        passed = {}
        history = []
        for revision_index in range(self.max_revision_count + 1):
            logging.debug("[review_answers] 第 %d 次答案检查 (最多 %d 次)，待审查 %d 条",
                         revision_index + 1, self.max_revision_count + 1, len(pending))
            reviews = self._review_answers(instruction, ordered_paths, questions, pending, passed, history)
            # 更新审查历史和通过集合；通过项移出 pending，不再修改或审查。
            history.append(deepcopy({"answers": list(pending.values()), "answer_reviews": reviews}))
            for row in reviews:
                if row["status"] == "pass":
                    index = row["question_index"]
                    passed[index] = pending.pop(index)
            # 退出条件：全部通过，或已用完修改次数。
            if not pending or revision_index == self.max_revision_count:
                break
            # 【3. 根据 revision_guidance 修改未通过答案，再进入下一轮审查】
            pending = self._revise_failed_answers(
                instruction, ordered_paths, questions, pending, passed, reviews,
            )

        # 【4. 合并答案并整理未解决反馈】
        # 保留原题顺序；达到上限仍未通过的答案也返回，由调用方决定如何使用。
        answers = {**passed, **pending}
        # 答案不能覆盖题目正文、主题或 C/E/P 标注。
        answer_fields = (*self._RESULT_LOCATION_FIELDS, "visual_observation", "reasoning",
                         "quality_score", "confidence")
        results = [{**question, **{key: answers[index][key] for key in answer_fields}}
                   for index, question in questions.items()]
        issues = [f"题目 {row['question_index']}：{row['reasoning']}；修改建议：{row['revision_guidance']}"
                  for row in reviews if row["status"] == "fail"]
        reason = "答案审查未通过：\n" + "\n".join(issues) if issues else ""
        if pending:
            logging.warning("[generate_answers] 达到修改上限：%s", reason)
        logging.info("[generate_answers] 完成：通过 %d 条，未通过 %d 条", len(passed), len(pending))
        return results, not pending, reason

    def _generate_initial_answers(self, instruction, image_paths, questions):
        """【1. 生成初始答案】一次回答全部题目，返回按 question_index 索引的答案。

        输入 questions 是编号到固定题目定义的字典，image_paths 是排序后的图片路径。
        返回值示例（仅答案字段，题目正文和 C/E/P 标注在最终合并时补回）：
        {
            1: {
                "question_index": 1,
                "src_bbox": [[200, 100, 600, 500]],
                "tgt_bbox": [[200, 100, 600, 500]],
                "visual_observation": "嘴角轻微上扬，未出现夸张咧嘴。",
                "reasoning": "微笑程度符合要求。",
                "quality_score": 9,
                "confidence": "certain"
            }
        }
        """
        # expected_indices 仅传给本地校验回调，要求每道题恰好回答一次。
        prompt = self.build_prompt(instruction, list(questions.values()), image_paths)
        response = call_mllm_refine(
            max_image_size=2048,
            prompt=prompt, image_paths=image_paths, engine=self.generator_engine,
            post_verification_func=self._validate_results,
            kwargs={"expected_indices": list(questions)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger, logger_stage="generate_answers",
        )
        return {row["question_index"]: row for row in response["results"]}

    def _review_answers(self, instruction, image_paths, questions, pending, passed, history):
        """【2. 审查答案】核对待确认答案，返回每道题的通过状态及修改建议。

        同时查看 source、target 和实际提供的辅助图；审查的是答案是否有依据。
        pending 是本轮全部审查对象，passed 和 history 只作为上下文。
        返回值示例：
        [
            {
                "question_index": 1, "status": "pass",
                "reasoning": "定位和观察与原图一致，评分有依据。",
                "revision_guidance": None
            },
            {
                "question_index": 2, "status": "fail",
                "reasoning": "仅凭热力图亮点认定肤色变化，原图证据不足。",
                "revision_guidance": "重新比较原图肤色，据可见差异调整观察、评分和置信度。"
            }
        ]
        pass 项的 revision_guidance 必须为 None；fail 项必须给出具体修改建议。
        """
        # 复用生成规则与八图说明；替换输出要求，审查只返回反馈。
        prompt = self.build_prompt(instruction, [questions[index] for index in pending], image_paths)
        prompt += """
Your task now is REVIEW, not answer generation. The preceding answer template
only defines the answers being reviewed. Return answer_reviews instead of results.
Independently inspect source and target, using auxiliary views only as support.
Check each pending answer's localization, visual observations, reasoning,
quality_score and confidence against the assigned question and scoring rules.
A low score or failed edit can be a correct answer: pass/fail here judges the
answer's evidential validity, not image quality. Do not force scores upward.
Reject unsupported deductions, hallucinated evidence, wrong locations or
confidence, and materially inconsistent scores.
For skin-tone, color, brightness or lighting questions, verify the required link
between any supplied chroma/lightness evidence, original-image observations, the question's
allowances and the score. Independently check that link rather than only checking
consistency between the answer's prose and score. Reject missing or unsupported
dismissals of relevant signals, including claims of preserved color based only
on natural appearance or unchanged light direction. Request an evidence-based
reassessment; do not automatically lower scores because a tool shows a change
or because an explanation is incomplete. High scores must be consistent with
the visible severity and the fulfillment anchors.
Check the answer against EVERY constraint in the assigned question, starting
with its core change or preservation requirement and then its degree bounds,
preservation conditions and allowed accompanying changes. Verify that reasoning
explicitly states a judgment for each constraint (or explains why it cannot be
assessed) and explains how those judgments support the single quality_score.
Fail the review if any stated constraint is unaddressed in reasoning, even if
the score seems plausible; identify the omitted constraint in revision_guidance.
Also reject misinterpreted allowances, deductions for permitted changes, and high
scores justified only by the core change or a subset of the constraints. Require
correction of the score when warranted by the evidence, not automatically whenever
an explanation is incomplete. Do not require separate scores or a product, and
do not introduce constraints absent from the question.
Check scores against the fulfillment anchors above. For upper scores, require
an identifiable issue relevant to this question before moving a 10 to 9, an
identifiable minor issue before moving 9 to 8, and a limited defect that prevents
calling the result well fulfilled before moving 8 to 7. A 7 must identify that
defect; do not use 7 as the default for an otherwise successful edit. A visible
relevant defect rules out 10, but do not reject a supported 10 just because
perfect scores are rare. For any requested score change, name the visible issue,
the question constraint it affects, and why its severity crosses a score anchor.
Uncertainty alone and reviewer preference do not establish a defect. Check
especially the boundary between 5 (not basically fulfilled) and 6 (basically
fulfilled). Correct scores that conflict with those anchors; do not demand
stylistic rewrites or arbitrary adjustments within a supported range. Preserve
honest uncertainty when warranted.
Question definitions and cep_usage are immutable. Do not add, split or merge
questions. Confirmed answers are read-only; review only pending indices.
Consider all earlier reviews; explain any reversal of earlier feedback.
For every pending index exactly once, return status pass/fail, non-empty reasoning,
and revision_guidance (null for pass, concrete correction guidance for fail).
Return JSON only: {"answer_reviews": [{"question_index": 1, "status": "pass",
"reasoning": "The answer is supported by the original images.", "revision_guidance": null}]}.
"""
        prompt += "\nPending answers: " + json.dumps(list(pending.values()), ensure_ascii=False)
        prompt += "\nConfirmed answers (read-only): " + json.dumps(list(passed.values()), ensure_ascii=False)
        prompt += "\nFull review history: " + json.dumps(history, ensure_ascii=False)
        response = call_mllm_refine(
            max_image_size=2048,
            prompt=prompt, image_paths=image_paths, engine=self.reviewer_engine,
            post_verification_func=self._validate_answer_review_response,
            kwargs={"expected_indices": list(pending)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger, logger_stage="review_answers",
        )
        return response["answer_reviews"]

    def _revise_failed_answers(self, instruction, image_paths, questions, pending, passed, reviews):
        """【3. 修改未通过答案】由生成模型按本轮反馈重新核对图像并修正答案。

        pending 仅包含尚未通过的答案，reviews 是本轮审查结果（下方只提取 fail 项）。
        允许修改定位、观察、理由、评分和置信度，不允许增删题目、改写题目或修改编号。
        返回新的答案字典，结构与 _generate_initial_answers 相同，仅包含 pending 编号；
        已冻结答案不参与返回，原答案及反馈已由主流程保存为历史快照。
        """
        prompt = self.build_prompt(instruction, [questions[index] for index in pending], image_paths)
        prompt += """
Revise only the pending answers according to the failed reviews, checking the
original images again. Correct localization, observations, reasoning, score and
confidence as needed. Never change question definitions or indices. Do not return
confirmed answers. Return exactly one result for each pending question using the
answer template above. Feedback does not override actual visual evidence; explain
any correction that cannot be supported and express uncertainty honestly.
"""
        prompt += "\nPending answers: " + json.dumps(list(pending.values()), ensure_ascii=False)
        prompt += "\nConfirmed answers (read-only): " + json.dumps(list(passed.values()), ensure_ascii=False)
        prompt += "\nFailed reviews: " + json.dumps(
            [row for row in reviews if row["status"] == "fail"], ensure_ascii=False)
        response = call_mllm_refine(
            max_image_size=2048,
            prompt=prompt, image_paths=image_paths, engine=self.generator_engine,
            post_verification_func=self._validate_results,
            kwargs={"expected_indices": list(pending)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger, logger_stage="revise_answers",
        )
        return {row["question_index"]: row for row in response["results"]}

    # 模型返回值校验，不参与流程调度。
    # _validate_* 返回（是否有效、规范化结果或 None、错误原因），供 client 修复/重试。
    @staticmethod
    def _validate_answer_review_response(json_obj, expected_indices):
        """审查必须覆盖全部待确认编号，不能修改已冻结答案。"""
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("answer_reviews"), list):
            return False, None, "answer_reviews must be a list"
        seen = set()
        expected = set(expected_indices)
        for row in json_obj["answer_reviews"]:
            if not isinstance(row, dict):
                return False, None, "each answer review must be an object"
            index = row.get("question_index")
            if type(index) is not int or index not in expected or index in seen:
                return False, None, f"unknown or duplicate question_index: {index!r}"
            seen.add(index)
            if row.get("status") not in ("pass", "fail"):
                return False, None, "review status must be pass or fail"
            if not isinstance(row.get("reasoning"), str) or not row["reasoning"].strip():
                return False, None, "review reasoning must be non-empty"
            if "revision_guidance" not in row:
                return False, None, "revision_guidance is required"
            guidance = row["revision_guidance"]
            if row["status"] == "pass" and guidance is not None:
                return False, None, "passing answers require null revision_guidance"
            if row["status"] == "fail" and (not isinstance(guidance, str) or not guidance.strip()):
                return False, None, "failed answers require concrete revision_guidance"
        if seen != expected:
            return False, None, f"incomplete review coverage; missing={sorted(expected - seen)}"
        return True, json_obj, ""

    @staticmethod
    def _validate_image_paths(image_paths: Mapping[str, str]) -> list[str]:
        return validate_image_paths(image_paths)

    def build_prompt(
        self,
        instruction: str,
        question_infos: Sequence[Mapping[str, Any]],
        image_paths: Sequence[str] | None = None,
    ) -> str:
        """把指令和原始问题定义写入 Judge 提示词。"""
        # question_index 只关联问题和答案；具体检查内容及允许变化都来自 description。
        prompt = adapt_image_prompt(self._ANSWER_PROMPT, image_paths).format(
            instruction=instruction,
            assigned_questions=json.dumps(list(question_infos), ensure_ascii=False),
        )
        return _SHARED_SCORING_GUIDE + "\n\n" + prompt

    @classmethod
    def _validate_results(
        cls,
        json_obj: Any,
        expected_indices: Sequence[int],
    ):
        """校验结果容器及逐题内容，并要求每个预期编号 恰好出现一次。

        返回 (有效, 规范化 JSON 或 None, 错误原因)，供 LLM client 处理格式修复。
        """
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("results"), list):
            return False, None, "results must be a list"

        # 用集合检验覆盖，用 returned_question_indices 拒绝重复；返回时仍按模型原顺序存放。
        expected_indices = set(expected_indices)
        returned_question_indices = set()
        normalized_results = []
        for result_position, row in enumerate(json_obj["results"]):
            error, question_index, result = cls._validate_result_row(
                row, result_position, expected_indices, returned_question_indices
            )
            if error:
                return False, None, error
            returned_question_indices.add(question_index)
            normalized_results.append(result)

        # 未回答的问题必须报错，不能用默认分数或空答案补齐。
        if returned_question_indices != expected_indices:
            missing = sorted(expected_indices - returned_question_indices)
            return False, None, f"incomplete result coverage; missing={missing}"
        return True, {"results": normalized_results}, ""

    @classmethod
    def _validate_result_row(
        cls,
        row: object,
        result_position: int,
        expected_indices: set,
        returned_question_indices: set,
    ):
        """校验单题的编号、两侧坐标、文字和评分，并规范化坐标容器。"""
        if not isinstance(row, dict):
            return f"results[{result_position}] must be an object", None, None
        question_index = row.get("question_index")
        if type(question_index) is not int or question_index not in expected_indices:
            return f"unknown or missing question_index {question_index!r}", None, None
        if question_index in returned_question_indices:
            return f"duplicate question_index {question_index!r}", None, None

        # normalize_boxes 接受空侧、单框和多框，并统一成框列表。
        normalized_locations = {}
        for field in cls._RESULT_LOCATION_FIELDS:
            if field not in row:
                return f"results[{result_position}].{field} is required", None, None
            ok, boxes, error = normalize_boxes(row[field])
            if not ok:
                return f"results[{result_position}].{field}: {error}", None, None
            normalized_locations[field] = boxes

        for field in ("visual_observation", "reasoning"):
            if field not in row:
                return f"results[{result_position}].{field} is required", None, None
            if not isinstance(row[field], str) or not row[field].strip():
                return f"results[{result_position}].{field} must be a non-empty string", None, None

        # 0 是合法的质量评分；布尔值虽然属于 int 子类，但不是评分。
        score = row.get("quality_score")
        if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 10:
            return f"results[{result_position}].quality_score must be numeric 0..10", None, None
        if row.get("confidence") not in cls._RESULT_CONFIDENCES:
            return f"results[{result_position}].confidence invalid", None, None
        # 原行的其他字段暂不参与校验；规范化后的坐标覆盖其原始表示。
        return None, question_index, {**row, **normalized_locations}

    @staticmethod
    def _question_map(
        question_infos: Sequence[Mapping[str, Any]],
    ) -> Dict[int, Mapping[str, Any]]:
        """按传入顺序索引题目，提前拒绝非整数编号和重复编号。"""
        index2question_info_dict: Dict[int, Mapping[str, Any]] = {}
        for question in question_infos:
            question_index = question.get("question_index")
            if type(question_index) is not int:
                raise RuntimeError("atomic questions require integer question_index")
            if question_index in index2question_info_dict:
                raise RuntimeError(f"duplicate question_index: {question_index}")
            index2question_info_dict[question_index] = question
        return index2question_info_dict



class SimpleAtomicAnswersGenerator:
    """按已有问题定位、观察并只返回分数，不审查或修改答案。

    实例只保存模型及日志配置，当前 case 的问题、图片和结果都是局部变量。
    本地校验只保证分数和 question_index 覆盖，不能证明判断正确。
    """

    # 输入使用角色到路径的字典；校验后按 source/target 和六个工具的顺序传给模型。
    # 这里的图像说明属于 Judge 的判断规则，修改工具顺序时必须同步核对。
    _ANSWER_PROMPT = """Compare the complete source and target images. Answer only the assigned
questions. Use each question description to locate the relevant content in
the complete source and target images. Do not create new questions.

For each question, locate first, then observe and score:
- Locate the image content needed to answer this question in each complete
  image. Consider multiple regions when needed, or the whole image for a
  whole-image question.
- If the relevant content is absent or cannot be located on one side, do not
  invent a location. Account for uncertainty if neither side can be located.
- Assess what you observe and answer the question with your score only.
  Localization does not establish that the edit succeeded or failed.
- Check whether the requested edit was done correctly, or whether something
  that should stay the same was changed unnecessarily.
- Follow the allowed changes written in that question. Some extra changes may
  help carry out the instruction but are optional. Do not deduct points if they
  do not happen. Do not automatically add points if they do happen. Score how
  well the result meets the question, not how many changes were made.
- Use relevant world knowledge and basic physical rules. A hat should sit on
  the head, unless the instruction asks for a floating hat. Do not blame the
  edit for a problem already present in the source.

For each question, first assess its core change or preservation requirement:
did the required change occur, or did the required property stay the same?
Then assess every constraint stated in that question, including degree bounds,
preservation conditions and allowed accompanying changes. Assess EVERY constraint
and how these judgments affect
the single overall quality_score. If a constraint cannot be assessed from the
images, account for that uncertainty instead of omitting it. Allowed changes
define what is acceptable; they are not changes that must occur.
Do not award a high score merely because the core change occurred or only some
constraints were met. Both insufficient and excessive change can warrant low
scores. Return one overall quality_score, not separate constraint scores or their
product. Do not leave any stated constraint
unaddressed or introduce requirements outside the assigned question.

For degree-sensitive questions, score the full intended outcome, including words
such as subtle, gentle or exaggerated. Too little change and too much change can
both score poorly; a suitable range can score highly. Once the requirement is
fully met, greater change or stronger visibility alone must not earn more points.
For a subtle-smile question, an unchanged neutral expression is insufficient,
a suitably restrained smile meets the requirement, and an exaggerated grin can
fail despite clear mouth-corner movement. Explicitly requested exaggeration must
not be penalized merely for being strong. These are illustrative text examples,
not labelled visual calibration samples or fixed numeric score assignments.
Assess whether the extent is insufficient,
appropriate or excessive when relevant, using the source/target evidence and
the question's actual bounds. Do not invent numerical size limits or beauty ideals.
Natural edges or good texture do not establish that the degree of change is right.

Respect the authorized scope. Harmony or aesthetic appeal does not excuse an
unrequested change: stylizing a person does not authorize stylizing the background.
Score each assigned requirement separately. An excessive change belongs in the
relevant degree question; an unrequested jaw change belongs in the relevant
preservation question. Do not deduct for unrelated failures on every question.
Judge introduced or worsened defects relative to the source and requested result;
do not demand perfectly sharp details where the source was already soft, unless
repairing that softness was requested. Follow the documented allowances for
necessary accompanying changes instead of treating all neighboring changes as wrong.

Every request includes six auxiliary views: chroma change, lightness change,
edge overlay, source/target blend, difference heatmap, and edges on black.
Input image order and roles (file names and paths are not relevant):
1. source: the complete original source image.
2. target: the complete edited target image.
3. chroma_change: Lab a/b chroma-change magnitude; INFERNO colors show magnitude, not hue direction.
4. overlay_brightness: target minus source Lab lightness; warm means lighter and cool means darker.
5. canny_overlay: source edges are red, target edges cyan, and coincident edges white.
6. overlay_color: equal-weight source/target blend on the smaller input image grid.
7. diff_heatmap: mean absolute pixel difference, with colors normalized separately for this image pair.
8. canny_black: edges on black; source-only edges are red, target-only edges cyan, and shared edges white.
Use this order and these interpretations when consulting a view. Tool colors and
signal strength are not defect scores or original image colors.
Use the views that help answer the assigned questions. SIFT matching is disabled
and is not included. Use auxiliary images to help find differences, then check
the original images.
The six auxiliary views are generated or reused before judging starts.
A black chroma-change image is a valid result, including for grayscale inputs.
It means no chroma change is shown at this tool's scale, not that the image is
missing. It says nothing by itself about brightness, shape, or edit success.
Never fail or deduct points based only on an auxiliary image. Chroma and
lightness views can exaggerate small changes. Each heatmap scales its colors
to that image pair, so even a tiny difference can look bright. A brighter spot
does not mean a worse defect. Tool colors are not the original image colors.

For questions about skin tone, color, brightness or lighting, connect
the auxiliary evidence to the original images when assessing the score:
- Inspect chroma_change and overlay_brightness in the relevant region and assess
  whether they show a change, its location and extent, or why it is inconclusive.
- Check source and target to establish whether the change is actually visible,
  how noticeable it is, and its color or brightness direction. Infer a warmer or
  cooler original color from the originals, not the chroma magnitude palette or
  the warm/cool colors of the brightness view.
- Assess whether the visible change is requested, a supported consequence of
  the allowed edit, or an unnecessary departure from the assigned requirement.
  Do not assume a change is caused by lighting or expression without visual
  support. If dismissing a tool signal as negligible, assess what in the
  originals supports that conclusion; if unresolved, account for the uncertainty.
- Tie the score to that finding. Natural-looking skin, absence of patchiness,
  and a consistent light direction do not by themselves establish preservation
  of the source skin tone or brightness. A clearly noticeable, non-minor,
  unauthorized shift is inconsistent with the 8-9 anchor of only minor issues.
  Its severity determines the score; detecting a difference does not by itself
  establish failure or require a score below 6. Apply only this question's actual
  requirements, not a preservation requirement absent from the question.

Keeping content does not mean matching every pixel. Do not penalize a small
color or brightness change that is barely visible in the originals, has no
meaningful effect on their appearance, and breaks no explicit key requirement.
But a small change can still be wrong: changing eye color fails if the instruction
explicitly requires keeping it, even though the eyes occupy a small area.
These are examples of the rule, not results from human-labelled images.
A requested recoloring is allowed even if it produces a strong tool signal.
A target that looks unchanged can fail because the requested edit was not done.

For every fail or deduction, assess what you see in the original images,
where the problem is, how noticeable it is, and why it breaks this question's
requirement. A bright tool spot alone is not sufficient evidence. If you cannot
tell, account for the uncertainty. Do not pretend to be certain.

Image guide: JPEG may slightly change colors or soften thin lines; do not treat
compression artifacts as editing defects. Auxiliary images use the source image
size. The target may be resized for these views, but has not been aligned to
correct movement. All input images are complete frames without ROI outlines;
localize using the original images.

Score the degree of fulfillment of the assigned question using these anchors:
- 0-1: The requirement is entirely unmet, the result is opposite to the requested
  outcome, or the property that should be preserved is severely damaged.
- 2-3: The requirement clearly fails; only a small part is fulfilled.
- 4-5: The requirement is partially fulfilled, but a substantive gap remains.
  A score of 5 means close to acceptable, but still NOT basically fulfilled.
- 6: The requirement is basically fulfilled, but a clear limited defect remains.
- 7: The requirement is basically fulfilled, with an identifiable limited defect
  that prevents calling it well fulfilled.
- 8: The requirement is well fulfilled, with a minor identifiable issue.
- 9: The requirement is very well fulfilled; at most a trace relevant issue has
  negligible impact on the requested outcome.
- 10: The requirement is fully fulfilled, with no visible relevant issue.
  Award 10 when the visible evidence meets this condition; do not reserve it
  for an imagined perfect image. If a relevant defect is visible, do not award 10.
All scores below 6 indicate that the requirement is not basically fulfilled;
6 is the start of basic fulfillment. Decimal scores may express intermediate
degrees, but must respect this boundary. Choose the anchor from the evidence,
then the score within it. Do not use 5 as a default for any failed requirement:
clear or severe failures belong in the lower ranges when supported by evidence.
Score only the properties required by this question. A natural-looking image,
a recognizable subject, or unrelated preserved content does not compensate for
failure of the assigned requirement. Assess how the fulfilled and violated
constraints support the chosen degree of fulfillment. Account for uncertainty;
do not default to a midpoint score because the
evidence is uncertain. Confidence in an observation is not precision in scoring.

Return JSON only, with one result for every assigned question_index, exactly once.
Return the original integer question_index, not a string or a new number.
Return only the fields in the template; do not return status, score or evidence.
Use a numeric quality_score from 0 to 10. A score of 0 is a real visual failure.
Choose each question's score from its observed evidence.
Do not output coordinates, visual observations, reasoning or confidence.
Instruction: {instruction}
Assigned questions: {assigned_questions}
Output template (replace the placeholders for each question; return valid JSON):
{{
    "results":[
        {{
            "question_index":1,
            "quality_score":<number from 0 to 10>
        }}
    ]
}}
"""

    def __init__(
        self, generator_engine: Optional[str] = "gpt-6-luna",
        reviewer_engine: Optional[str] = "gpt-6-luna",
        max_revision_count: int = 3, interaction_logger=None,
    ) -> None:
        """保留原构造接口；极简模式不使用审查模型或修改次数。"""
        if max_revision_count < 0:
            raise ValueError("max_revision_count must be non-negative")
        # 保留配置接口以便切换；只调用生成模型。
        self.generator_engine = generator_engine
        self.reviewer_engine = reviewer_engine
        self.max_revision_count = max_revision_count
        self.interaction_logger = interaction_logger

    def generate_answers(
        self, instruction: str, image_paths: Mapping[str, str],
        question_infos: Sequence[Mapping[str, Any]],
    ) -> tuple[List[Dict[str, Any]], bool, str]:
        """只生成初始答案；保留客户端网络及格式重试，不审查或修改。

        返回（按原题顺序排列的分数和 cep_usage、生成是否成功、失败原因）。
        True 只表示答案生成完成，不表示经过内容审查。
        """
        questions = self._question_map(deepcopy(list(question_infos)))
        if not questions:
            raise RuntimeError("no atomic questions")
        ordered_paths = self._validate_image_paths(image_paths)
        answers = self._generate_initial_answers(instruction, ordered_paths, questions)
        results = [{"quality_score": answers[index]["quality_score"],
                    "cep_usage": question["cep_usage"]}
                   for index, question in questions.items()]
        return results, True, ""

    def _generate_initial_answers(self, instruction, image_paths, questions):
        """一次回答全部题目，返回按 question_index 索引的分数。"""
        # expected_indices 仅传给本地校验回调，要求每道题恰好回答一次。
        prompt = self.build_prompt(instruction, list(questions.values()), image_paths)
        response = call_mllm_refine(
            max_image_size=2048,
            prompt=prompt, image_paths=image_paths, engine=self.generator_engine,
            post_verification_func=self._validate_results,
            kwargs={"expected_indices": list(questions)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger, logger_stage="generate_answers",
        )
        return {row["question_index"]: row for row in response["results"]}

    @staticmethod
    def _validate_image_paths(image_paths: Mapping[str, str]) -> list[str]:
        return validate_image_paths(image_paths)

    def build_prompt(
        self,
        instruction: str,
        question_infos: Sequence[Mapping[str, Any]],
        image_paths: Sequence[str] | None = None,
    ) -> str:
        """把指令和原始问题定义写入 Judge 提示词。"""
        # question_index 只关联问题和答案；具体检查内容及允许变化都来自 description。
        prompt = adapt_image_prompt(self._ANSWER_PROMPT, image_paths).format(
            instruction=instruction,
            assigned_questions=json.dumps(list(question_infos), ensure_ascii=False),
        )
        return _SHARED_SCORING_GUIDE + "\n\n" + prompt

    @classmethod
    def _validate_results(
        cls,
        json_obj: Any,
        expected_indices: Sequence[int],
    ):
        """校验结果容器及逐题分数，并要求每个预期编号 恰好出现一次。

        返回 (有效, 规范化 JSON 或 None, 错误原因)，供 LLM client 处理格式修复。
        """
        if not isinstance(json_obj, dict) or not isinstance(json_obj.get("results"), list):
            return False, None, "results must be a list"

        # 用集合检验覆盖，用 returned_question_indices 拒绝重复；返回时仍按模型原顺序存放。
        expected_indices = set(expected_indices)
        returned_question_indices = set()
        normalized_results = []
        for result_position, row in enumerate(json_obj["results"]):
            error, question_index, result = cls._validate_result_row(
                row, result_position, expected_indices, returned_question_indices
            )
            if error:
                return False, None, error
            returned_question_indices.add(question_index)
            normalized_results.append(result)

        # 未回答的问题必须报错，不能用默认分数或空答案补齐。
        if returned_question_indices != expected_indices:
            missing = sorted(expected_indices - returned_question_indices)
            return False, None, f"incomplete result coverage; missing={missing}"
        return True, {"results": normalized_results}, ""

    @classmethod
    def _validate_result_row(
        cls,
        row: object,
        result_position: int,
        expected_indices: set,
        returned_question_indices: set,
    ):
        """校验单题的编号和评分。"""
        if not isinstance(row, dict):
            return f"results[{result_position}] must be an object", None, None
        question_index = row.get("question_index")
        if type(question_index) is not int or question_index not in expected_indices:
            return f"unknown or missing question_index {question_index!r}", None, None
        if question_index in returned_question_indices:
            return f"duplicate question_index {question_index!r}", None, None

        # 0 是合法的质量评分；布尔值虽然属于 int 子类，但不是评分。
        score = row.get("quality_score")
        if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 10:
            return f"results[{result_position}].quality_score must be numeric 0..10", None, None
        return None, question_index, {"question_index": question_index, "quality_score": score}

    @staticmethod
    def _question_map(
        question_infos: Sequence[Mapping[str, Any]],
    ) -> Dict[int, Mapping[str, Any]]:
        """按传入顺序索引题目，提前拒绝非整数编号和重复编号。"""
        index2question_info_dict: Dict[int, Mapping[str, Any]] = {}
        for question in question_infos:
            question_index = question.get("question_index")
            if type(question_index) is not int:
                raise RuntimeError("atomic questions require integer question_index")
            if question_index in index2question_info_dict:
                raise RuntimeError(f"duplicate question_index: {question_index}")
            index2question_info_dict[question_index] = question
        return index2question_info_dict


def test() -> None:
    from .auxiliary_image_generator import AuxiliaryImageGenerator
    from ..utils.llm_clients.interaction_logger import InteractionLogger

    generator_engine = "gpt-6-luna"
    reviewer_engine = "gpt-6-sol"
    max_revision_count = 3
    # 固定示例输入，与生成、分类模块的 test() 使用同一编辑指令。
    instruction = "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration."
    source_image_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    target_image_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen1.png"
    output_auxiliary_image_dir = "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/auxiliary_image_generator"
    auxiliary_toolname2image_paths_dict = AuxiliaryImageGenerator(source_image_path, target_image_path, output_auxiliary_image_dir).generate_six_auxiliary_images()

    image_paths = {
        "source": source_image_path,
        "target": target_image_path,
        **auxiliary_toolname2image_paths_dict,
    }
    output_dir = Path(__file__).resolve().parents[2] / "outputs/manual/atomic_answers_generator"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 固定的已分类题目，可替换为 determiner 或 classifier 返回的问题列表。
    questions_with_type_info = [
        {
            "question_index": 1,
            "question_subject": "subtle_appreciative_smile",
            "description": "Does the man show a subtle, appreciative smile, with the corners of his mouth gently lifted rather than forming an exaggerated grin?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": False
            }
        },
        {
            "question_index": 2,
            "question_subject": "subtle_eye_crinkle",
            "description": "Are the corners of the man's eyes subtly crinkled as requested, without making the expression look exaggerated?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": False
            }
        },
        {
            "question_index": 5,
            "question_subject": "facial_skin_texture",
            "description": "Does the edited facial skin retain realistic texture and detail rather than appearing newly plastic or over-smoothed?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": True,
                "preserve_quality": True
            }
        },
        {
            "question_index": 6,
            "question_subject": "facial_edit_blending",
            "description": "Do the expression changes blend continuously into the surrounding face, without visible seams or abrupt transitions?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": True,
                "preserve_quality": False
            }
        },
        {
            "question_index": 7,
            "question_subject": "facial_lighting",
            "description": "Does the edited expression follow the source lighting, keeping the man's face naturally shaded under the cap despite the bright overhead sky?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": True,
                "preserve_quality": True
            }
        },
        {
            "question_index": 8,
            "question_subject": "man_identity",
            "description": "Does the man remain recognizably the same person, allowing the requested smile and natural accompanying changes around his cheeks and eyes?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 9,
            "question_subject": "skin_tone",
            "description": "Is the man's source skin tone preserved through the facial edit?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 15,
            "question_subject": "plausible_mouth_shape",
            "description": "Does the edited mouth have an anatomically plausible shape for the man's subtle smile?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": True,
                "preserve_quality": False
            }
        },
        {
            "question_index": 16,
            "question_subject": "mouth_doubled_features",
            "description": "Has the mouth edit avoided introducing doubled lip edges or features?",
            "cep_usage": {
                "correctness": False,
                "edit_visual_quality": True,
                "preserve_quality": False
            }
        },
        {
            "question_index": 17,
            "question_subject": "natural_eye_corner_creases",
            "description": "Do the subtly crinkled eye corners and resulting creases have naturally formed shapes?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": True,
                "preserve_quality": False
            }
        },
        {
            "question_index": 18,
            "question_subject": "eye_corner_clarity",
            "description": "Has the edit avoided introducing visible smudging or blur around the eye corners relative to the source?",
            "cep_usage": {
                "correctness": False,
                "edit_visual_quality": True,
                "preserve_quality": False
            }
        },
        {
            "question_index": 19,
            "question_subject": "gaze_direction",
            "description": "Is the man's source gaze direction preserved while allowing subtle crinkling at the eye corners?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 20,
            "question_subject": "head_position",
            "description": "Is the man's source head position preserved while allowing the requested facial expression change?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 21,
            "question_subject": "cap_color",
            "description": "Is the man's cap still dark as in the source?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 22,
            "question_subject": "cap_position",
            "description": "Is the cap's source position on the man's head preserved?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 23,
            "question_subject": "tshirt_color",
            "description": "Does the man's T-shirt retain its source navy color?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 24,
            "question_subject": "tshirt_graphic_and_lettering",
            "description": "Do the T-shirt's visible graphic and lettering retain their source appearance, without requiring a guess about any unreadable text?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 25,
            "question_subject": "shorts_appearance",
            "description": "Do the man's shorts retain their source denim appearance?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 26,
            "question_subject": "shoes_appearance",
            "description": "Do the man's shoes retain their source appearance?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 27,
            "question_subject": "body_pose",
            "description": "Is the man's source body pose preserved?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 28,
            "question_subject": "frame_position",
            "description": "Is the man's source position within the image frame preserved?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 29,
            "question_subject": "rocky_landscape",
            "description": "Is the surrounding rocky landscape preserved in its source arrangement and appearance?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        },
        {
            "question_index": 30,
            "question_subject": "cloudy_sky",
            "description": "Is the cloudy sky preserved in its source arrangement and appearance?",
            "cep_usage": {
                "correctness": True,
                "edit_visual_quality": False,
                "preserve_quality": True
            }
        }
    ]
    
    logger = InteractionLogger()
    try:
        results, passed, reason = FullAtomicAnswersGenerator(
            generator_engine=generator_engine, reviewer_engine=reviewer_engine,
            max_revision_count=max_revision_count, interaction_logger=logger,
        ).generate_answers(
            instruction, image_paths, questions_with_type_info,
        )
        output = output_dir / "result.json"
        # 保存完整业务输入、模型配置及输出，报告无需依赖脚本中的固定示例。
        report_data = {
            "instruction": instruction,
            "image_paths": image_paths,
            "question_infos": questions_with_type_info,
            "generator_engine": generator_engine,
            "reviewer_engine": reviewer_engine,
            "max_revision_count": max_revision_count,
            "results": results,
            "passed": passed,
            "reason": reason,
            "interactions_path": str(output_dir / "interactions.json"),
        }
        output.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"完成 {len(results)} 题评分，结果：{output}")
        print(passed, reason)
    finally:
        logger.save_to_file(str(output_dir / "interactions.json"))


if __name__ == "__main__":
    test()
