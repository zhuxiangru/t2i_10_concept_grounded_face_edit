"""根据编辑指令和 source 图生成原子问题，经 reviewer 检查后按反馈修改。

这个阶段不读取 target；问题定义先于结果观察，避免把目标图缺陷写进问题。
"""
import json
import re
from typing import Dict, List, Optional, Tuple

from src.utils.llm_clients.llm_client import call_mllm_refine


class AtomicQuestionGenerator:
    """管理问题生成、review、修改循环和模型回复的结构校验。

    实例只保存模型、修改次数和日志配置。指令、图片及问题列表均属于单次调用，
    因此同一个实例可以用于多个 case。
    """

    # Judge 可能单独收到某个问题，因此每个受影响的问题都要写明允许的伴随变化。
    _GENERATE_QUESTIONS_PROMPT = """Look at the SOURCE image and read the edit instruction.
Write the questions that a Judge will answer for the edited image.
The TARGET image is not provided. Do not guess its defects or invent source content.

Instruction: {instruction}

Choose what to check from the instruction and SOURCE image:
- Did the edit follow the instruction? Cover each requested change. Name what
  should change and what the result should look like.
- Was anything else changed unnecessarily? Use the SOURCE image to choose
  important things to check, such as skin tone, clothing, other people, background,
  or composition. Name what should stay the same. "Is everything else preserved?"
  is too vague. Cover important content relevant to evaluating this edit without
  listing every tiny detail.

Consider these dimensions when relevant to this edit:
| Purpose | Possible dimensions |
| --- | --- |
| E: visual quality of edited content | Natural shape, structure, texture; unusual blur, smudging, doubled edges |
| E: integration with surrounding content | Boundary continuity, lighting, shadows, perspective, occlusion |
| P: preservation of objects and attributes | Identity, clothing, accessories, text, color, texture |
| P: preservation of layout and overall appearance | Position, proportions, composition, background structure, color tone, brightness |
These are dimensions to consider, not four bundled questions or a fixed list to
ask in every case. Select applicable dimensions and name the specific content
visible in the SOURCE. Judge naturalness relative to the source style and the
requested result; a stylized or deliberately unusual edit need not look like a photo.

Make every question atomic:
- One question checks one subject or relationship and one property or outcome.
  If one requirement can pass while another fails, split them into separate
  questions. Sharing an image region or a sentence does not make them one requirement.
- Split properties of the same subject: skin tone, skin texture, and facial
  lighting need separate questions. Likewise, separate background structure,
  composition, color tone, and brightness when applicable.
- Split subjects that can change independently: identity, head shape, gaze,
  and a cap must not share one score; neither should body pose, shirt, shorts,
  and shoes. For an item of clothing, name the property to preserve rather
  than asking whether the whole item is "unchanged".
- Separate instruction-following, visual quality, and source preservation when
  they express different requirements. Natural-looking skin color does not
  establish that the source skin tone was preserved.
- Separate independently judgeable defects. Do not bundle seams, blur, smudging,
  and warped shapes into one "clean edit" question. For a local edit, a question
  about boundary continuity should not also score texture clarity.
- Keep each requirement only once. Use several hep_usage flags on that question
  when appropriate; do not repeat the same requirement under different purposes.
  Do not add an overall question that scores those requirements again.

Some extra changes may help carry out the instruction. Allow them, but do not
require them. Describe them in the relevant edit question instead of making
them separate scored questions. They may happen or not happen.
For a smile-only instruction, the cheeks or eye corners may also change.
Those changes are allowed, but eye wrinkles are not required for a smile.
An explicitly requested change is required, even if it could otherwise be an
optional accompanying change.

Use the same allowances in every affected question. If the smile question allows
natural changes around the eyes, a question about keeping facial features must
allow them too. Write the allowance in each affected question: the Judge may
receive that question without the others. Allowing one change does not allow
unrelated changes, such as changing skin tone just to add a smile.

Use relevant world knowledge and basic physical rules for focused questions
about the edit. For example, check an added hat's contact with the head separately
from whether the hat was added. If the instruction asks for a floating hat, floating is allowed.
Do not add a vague "Is everything realistic?" question.

For each question return:
- question_index: integer in list order, starting at 1, then 2, 3, and so on.
  Each index must occur exactly once. The application formats it with at least
  two digits when building the question_id (1 becomes aq_01_<subject>).
- question_subject: a short lowercase snake_case name using letters and digits,
  with single underscores between words. Subjects may repeat: the index makes
  each final ID unique.
  The final ID only links questions to results; it need not encode the full question.
- description: one short question about one property or outcome, including
  relevant allowed changes
- requirement_mode: `modify` (M) for checking the edit, `keep` for checking what should stay.
  This describes the requirement, independently of whether it is a hard gate.
- hep_usage: an object containing three booleans that control how this
  question's Judge score is used later:
  - correctness_hard_gate: true for objective edit-correctness checks. Cover required
    modify and keep outcomes, whether optional accompanying changes are allowed
    if they occur, and physical plausibility in the instruction's context.
    An optional change need not occur. A physically unusual result is allowed
    when explicitly requested. Include clear defects that make the edit wrong,
    but do not gate on subjective visual appeal. A low score makes the overall
    result fail.
  - edit_visual_quality: true whenever the question assesses post-edit visual quality:
    aesthetics, harmony, visible artifacts, smudging, unusual blur, or a dirty
    appearance. Do not set it merely because requirement_mode is modify.
  - preserve_quality: true whenever the question assesses how well source content
    that should stay the same was preserved, allowing the changes described in
    the question. This includes properties within the edited region, such as
    skin tone during a smile edit, not just content outside that region.

correctness_hard_gate is an independent true/false gate setting.
Neither modify nor keep automatically makes a question a hard gate.
These flags describe score usage, not whether the question itself is applicable.
Evaluate all three flags independently for every question. Setting
correctness_hard_gate=true must not replace or suppress either quality flag.
A question may have more than one flag set to true; this does not make it non-atomic
as long as the flags refer to the same single requirement.
Every question must have at least one flag set to true.
Choose flags by what the question scores, independently of requirement_mode.

Before returning, check:
- Coverage: applicable edited-content quality, integration, and source-preservation
  requirements from the table have questions; instruction-following alone is not enough.
- Atomicity: no question combines requirements that can pass or fail independently.
- Usage: every visual-quality question has edit_visual_quality=true, and every
  source-preservation question has preserve_quality=true, even when
  correctness_hard_gate=true.
- No duplication: each requirement is scored once, with all applicable flags.
Do not merge independent requirements to make the list shorter, or invent tiny
details to make it longer. Do not add questions or flags solely to fill a category.

Output JSON only. Do not include target observations, scores, verdicts, or
free-form region locations. The examples below illustrate separate correctness,
boundary-quality, and skin-tone-preservation questions for a smile-only edit;
they are not a complete question set or a template to copy for other instructions.
{{
  "atomic_questions": [
    {{
      "question_index": 1,
      "question_subject": "smile_execution",
      "description": "Does the target person have a slight smile? Natural cheek and eye-corner changes are allowed but not required.",
      "requirement_mode": "modify",
      "hep_usage": {{"correctness_hard_gate": true, "edit_visual_quality": false, "preserve_quality": false}}
    }},
    {{
      "question_index": 2,
      "question_subject": "mouth_boundary",
      "description": "Is the boundary of the modified mouth region visually seamless with the surrounding skin? Natural smile-related contour changes are allowed.",
      "requirement_mode": "modify",
      "hep_usage": {{"correctness_hard_gate": false, "edit_visual_quality": true, "preserve_quality": false}}
    }},
    {{
      "question_index": 3,
      "question_subject": "skin_tone",
      "description": "Is the person's skin tone preserved relative to the source, allowing local shading changes caused by the smile?",
      "requirement_mode": "keep",
      "hep_usage": {{"correctness_hard_gate": true, "edit_visual_quality": false, "preserve_quality": true}}
    }}
  ]
}}
"""

    _REVIEW_QUESTIONS_PROMPT = """Review the entire question set using the edit instruction
and SOURCE image only. The TARGET image is not provided. Do not answer or score
the questions, predict target defects, or rewrite the question set yourself.

The following is the generator's specification, provided as review criteria.
Its output examples are not your response format.
<generation_specification>
{generation_prompt}
</generation_specification>

Current question set:
{questions}

Check every question and report ALL actionable issues in this one response:
- Atomicity: one subject or relationship and one independently judgeable property
  or outcome. Requirements that can pass or fail independently must be split.
  Allowed accompanying changes are not additional scored requirements.
- E/P usage: assess each flag from the actual question, independently of correctness_hard_gate and
  requirement_mode. Visual-quality questions need edit_visual_quality=true;
  source-preservation questions need preserve_quality=true, including preserved
  properties inside the edited region. Identify both missing and unjustified flags.
  Multiple flags for the same requirement are valid and do not require splitting.
- Coverage: identify missing applicable E/P checks using the specification's
  dimensions, instruction and visible source content. Do not force every dimension
  into every sample or invent content that is not visible.
- Consistency: splitting or retagging must retain requested outcomes, appropriate
  correctness_hard_gate settings and allowed changes. Identify duplicated requirements and contradictions.

For each issue, name the current question_index (or state that a question is
missing), explain the problem and give a concrete correction. List all affected
questions, not just the first example. Do not request purely stylistic changes.
Return JSON only: {{"issues": ["question_index ...: problem; correction", "..."]}}.
If there are no issues, return {{"issues": []}}.
"""

    # 这是模型回复的临时字段；对外的 question_id 在校验后由 index/subject 生成。
    _MODEL_QUESTION_FIELDS = (
        "question_index",
        "question_subject",
        "description",
        "requirement_mode",
        "hep_usage",
    )
    # 硬门槛设置独立于修改/保持类型和 E/P 用途。
    _HEP_FIELDS = ("correctness_hard_gate", "edit_visual_quality", "preserve_quality")

    _SUBJECT_PATTERN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
    _REQUIREMENT_MODES = {"modify", "keep"}

    def __init__(
        self,
        engine: Optional[str] = None,
        interaction_logger=None,
        *,
        review_engine: Optional[str] = None,
        max_revisions: int = 3,
    ) -> None:
        """review 默认使用生成模型；max_revisions 不包含首次生成和检查。"""
        if max_revisions < 0:
            raise ValueError("max_revisions must be non-negative")
        self.engine = engine
        self.review_engine = review_engine or engine
        self.max_revisions = max_revisions
        self.interaction_logger = interaction_logger

    def build_prompt(self, instruction: str) -> str:
        """把当前 case 的编辑指令填入固定的 source-only 问题生成规则。"""
        return self._GENERATE_QUESTIONS_PROMPT.format(instruction=instruction)

    def build_review_prompt(self, instruction: str, questions: List[Dict]) -> str:
        """复用生成规则，检查当前完整清单的语义和用途标记。"""
        return self._REVIEW_QUESTIONS_PROMPT.format(
            generation_prompt=self.build_prompt(instruction),
            questions=json.dumps(questions, ensure_ascii=False),
        )

    def build_revision_prompt(
        self, instruction: str, questions: List[Dict], issues: List[str]
    ) -> str:
        """把当前清单和本轮全部反馈交给 generator，要求返回完整修订版。"""
        return self.build_prompt(instruction) + f"""
Revise the current question set to address ALL review issues below.
Preserve valid requirements and allowances; do not drop them just to pass review.
Return the complete atomic_questions JSON, not a patch or only changed questions.
After splitting or removing duplicates, number question_index from 1 in list order.

Current question set:
{json.dumps(questions, ensure_ascii=False)}
Review issues:
{json.dumps(issues, ensure_ascii=False)}
"""

    def determine_atomic_questions(self, instruction: str, src_path: str) -> Tuple[List[Dict], Dict]:
        """返回最后一版问题和 review 摘要；达到修改上限仍保留问题及未解决的反馈。"""
        prompt = self.build_prompt(instruction)
        for revision in range(self.max_revisions + 1):
            try:
                result = call_mllm_refine(
                    prompt=prompt,
                    image_paths=[str(src_path)],
                    engine=self.engine,
                    post_verification_func=self._validate_atomic_questions,
                    response_format={"type": "json_object"},
                    interaction_logger=self.interaction_logger,
                    logger_stage="v10_determine_atomic_questions" if revision == 0 else "v10_revise_atomic_questions",
                    logger_round_info={"revision": revision},
                )
            except Exception as exc:
                raise RuntimeError(
                    f"atomic question generation failed: {type(exc).__name__}: {exc}"
                ) from exc

            questions = result["atomic_questions"]
            issues = self.review_questions(instruction, src_path, questions, revision)
            if not issues or revision == self.max_revisions:
                break
            prompt = self.build_revision_prompt(instruction, questions, issues)

        # 下游只消费四个稳定字段；index/subject 仅用于构造可追踪的 ID。
        question_infos = [
            {
                "question_id": f"aq_{question['question_index']:02d}_{question['question_subject']}",
                "description": question["description"],
                "requirement_mode": question["requirement_mode"],
                "hep_usage": question["hep_usage"],
            }
            for question in questions
        ]
        return question_infos, {
            "status": "fail" if issues else "pass",
            "revisions": revision,
            "issues": issues,
        }

    def review_questions(
        self, instruction: str, src_path: str, questions: List[Dict], revision: int
    ) -> List[str]:
        """一次检查全部问题；空 issues 表示通过，非空则交给 generator 修改。"""
        result = call_mllm_refine(
            prompt=self.build_review_prompt(instruction, questions),
            image_paths=[str(src_path)],
            engine=self.review_engine,
            post_verification_func=self._validate_review,
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="v10_review_atomic_questions",
            logger_round_info={"revision": revision},
        )
        return result["issues"]

    @staticmethod
    def _validate_review(json_obj: object = None) -> Tuple[bool, Optional[Dict], str]:
        """只校验反馈格式；非空 issues 是有效反馈，不触发 client 的格式重试。"""
        if not isinstance(json_obj, dict) or set(json_obj) != {"issues"}:
            return False, None, 'review must be an object with only the "issues" field'
        issues = json_obj["issues"]
        if not isinstance(issues, list):
            return False, None, "issues must be a list"
        if any(not isinstance(issue, str) or not issue.strip() for issue in issues):
            return False, None, "each issue must be a non-empty string"
        return True, json_obj, ""

    @classmethod
    def _validate_atomic_questions(
        cls, json_obj: object = None
    ) -> Tuple[bool, Optional[Dict], str]:
        """校验模型回复中的 index、subject 和问题内容，供 client 修复重试。

        返回 (是否有效, 模型回复或 None, 错误信息)。这里只能保证格式符合契约，
        不能证明问题拆解完整、描述准确或问题之间在语义上一致。
        """
        # 校验顺序从容器到单题，避免在访问字段时把格式问题变成异常。
        if not isinstance(json_obj, dict):
            return False, None, "output must be an object"

        questions = json_obj.get("atomic_questions")
        if not isinstance(questions, list) or not questions:
            return False, None, "atomic_questions must be a non-empty list"

        for index, question in enumerate(questions):
            error = cls._validate_question_fields(question, cls._MODEL_QUESTION_FIELDS, index)
            if error:
                return False, None, error

            # index 必须跟列表位置一致；允许相同 subject，最终 ID 仍由序号区分。
            question_index = question["question_index"]
            if type(question_index) is not int or question_index != index + 1:
                return False, None, f"question[{index}] question_index must be integer {index + 1} (list order)"
            subject = question["question_subject"]
            if not isinstance(subject, str) or not cls._SUBJECT_PATTERN.fullmatch(subject):
                return False, None, f"question[{index}] question_subject must be lowercase snake_case"

            error = cls._validate_question_content(question, index)
            if error:
                return False, None, error
        return True, json_obj, ""

    @staticmethod
    def _validate_question_fields(question: object, fields: tuple, index: int) -> Optional[str]:
        """检查模型是否严格遵守单题字段集合，不静默接受旧字段。"""
        if not isinstance(question, dict):
            return f"question[{index}] must be an object"
        extra_fields = set(question) - set(fields)
        if extra_fields:
            return f"question[{index}] contains unsupported field(s): {sorted(extra_fields)}"
        missing = [field for field in fields if field not in question]
        if missing:
            return f"question[{index}] missing {missing}"
        return None

    @classmethod
    def _validate_question_content(cls, question: Dict, index: int) -> Optional[str]:
        """检查描述、修改/保持类型、硬门槛和 E/P 用途；不判断语义质量。"""
        # 描述必须可供 Judge 阅读；模式决定问题属于修改还是保留要求。
        if not isinstance(question["description"], str) or not question["description"].strip():
            return f"question[{index}] description must be non-empty"
        mode = question["requirement_mode"]
        if not isinstance(mode, str) or mode not in cls._REQUIREMENT_MODES:
            return f"question[{index}] invalid requirement_mode: {mode}"

        # 修改/保持类型、硬门槛与 E/P 用途相互独立。
        hep = question["hep_usage"]
        if not isinstance(hep, dict):
            return f"question[{index}] hep_usage must be an object"
        extra_hep_fields = set(hep) - set(cls._HEP_FIELDS)
        if extra_hep_fields:
            return f"question[{index}] hep_usage contains unsupported field(s): {sorted(extra_hep_fields)}"
        for field in cls._HEP_FIELDS:
            if not isinstance(hep.get(field), bool):
                return f"question[{index}] hep_usage.{field} must be boolean"
        # 每道题至少进入一个汇总用途，三者可以组合。
        if not any(hep.values()):
            return f"question[{index}] hep_usage must have at least one true flag"
        return None
