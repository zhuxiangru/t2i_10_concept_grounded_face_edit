"""生成、审查和修改题目内容。"""
import json
import logging
from copy import deepcopy
from pathlib import Path
from typing import Dict, Optional, Tuple

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "src.orchestrator"

from ..utils import logging_config  # noqa: F401  导入即完成日志配置，级别由 LOG_LEVEL 控制
from ..utils.llm_clients.llm_client import call_mllm_refine


class AtomicQuestionGenerator:
    """负责题目内容；从 generate_questions 阅读完整的生成、审查和修改流程。"""

    # 预定义规则。
    # 预定义需要生成的问题涉及的范围
    # 方法：一次生成五个方面的题目，跨方面去重后统一审查和修改。
    # 初稿后单独审查 scope 并补齐必要要求；内容修改阶段不新增独立要求。
    _QUESTION_GENERATION_ASPECTS = (
        ("instruction", "Explicit requested outcomes, including explicitly required preservation."),
        ("edit_appearance", "Visual quality of edited content: shape, texture, clarity and artifacts."),
        ("edit_consistency", "Consistency between edited content and its surroundings: boundary continuity, contact, relative lighting, cast shadows, occlusion and perspective. Focus on relationships with surrounding content; assess the edited object's own shape and texture under edit_appearance."),
        ("aesthetic_quality", "Aesthetic quality grounded in the instruction and source style: color harmony, visual balance and stylistic expression. Do not impose generic beauty preferences or duplicate appearance and consistency checks; return an empty list when inapplicable."),
        ("preservation", "Important source properties that should remain: identity, skin tone, clothing, background and layout."),
    )

    # 预定义后续修改的范围上的规则
    # 修改 1→1、拆分 1→n、合并 n→1（n≥2，无固定上限）。后续修改不允许新增独立要求。

    def __init__(
        self, generator_engine: Optional[str] = "gpt-6-luna",
        reviewer_engine: Optional[str] = "gpt-6-luna",
        max_revision_count: int = 3, interaction_logger=None
    ) -> None:
        """内容阶段最多修改 max_revision_count 次，不含首次生成。"""
        if max_revision_count < 0:
            raise ValueError("max_revision_count must be non-negative")
        # 模型配置：生成模型负责出题和执行修改；审查模型负责指出问题、给出修改计划。
        # 两个角色每次调用的提示词和任务不同。
        self.generator_engine = generator_engine
        self.reviewer_engine = reviewer_engine
        self.max_revision_count = max_revision_count
        self.interaction_logger = interaction_logger

    def generate_questions(self, instruction: str, src_path: str) -> Tuple[Dict[int, Dict], bool, str]:
        """生成初稿 → scope 审查并补题 → 审查并冻结通过题目 → 修改未通过题目。

        revision_count_index 是已完成的修改次数，0 表示首次审查。
        返回（当前题目、是否通过审查、未通过原因）；通过时原因为空。
        """
        # 【1. 生成初始题目】
        generated_index2question_info_dict = self._generate_initial_questions(instruction, src_path)
        # 检查问题是否覆盖全面（只检查给定范围内必要的角度的问题）
        generated_index2question_info_dict = self._supplement_question_scope(
            instruction, src_path, generated_index2question_info_dict,
        )

        # 【2. 检查所有生成的题目是否符合预期（预定义的五方面的要求）】
        # passed/failed: 都是generated_index2question_info_dict的子集。passed是通过检查，后续不能再改写。failed是未通过检查，后续只审查未通过检查的题目。
        passed_index2question_info_dict = {}
        failed_index2question_info_dict = dict(generated_index2question_info_dict)
        failed_question_review_history_list = []

        for revision_count_index in range(self.max_revision_count + 1):
            logging.info("[_review_question_content] 第 %d 次问题检查 (最多%d次)", revision_count_index + 1, self.max_revision_count + 1)

            # 检查，并且更新passed/failed问题
            failed_question_reviewed_list = self._review_question_content(instruction, src_path, failed_index2question_info_dict, passed_index2question_info_dict, failed_question_review_history_list)
            # update failed/passed set, history list
            failed_index2question_info_dict, passed_index2question_info_dict, failed_question_review_history_list = self._confirm_passed_questions(
                failed_index2question_info_dict, passed_index2question_info_dict, failed_question_reviewed_list, failed_question_review_history_list
            )
            
            # 退出条件
            if not failed_index2question_info_dict or revision_count_index == self.max_revision_count:
                if failed_index2question_info_dict:
                    logging.warning("[content] 达到修改上限，保留最后题目和未解决反馈")
                break

            # 【3. 根据检查结果里的revision_guidance修改failed问题】 
            logging.info("[content] 第 %d 次修改 (最多%d次)", revision_count_index + 1, self.max_revision_count)
            failed_index2question_info_dict = self._revise_failed_questions(
                instruction, src_path, failed_index2question_info_dict, passed_index2question_info_dict, failed_question_reviewed_list,
            )

        # 合并
        generated_index2question_info_dict = {
            **passed_index2question_info_dict,
            **failed_index2question_info_dict,
        }
        
        # error_message
        issues = [f"题目 {row['question_index']}：{row['reasoning']}" for row in failed_question_reviewed_list if row["status"] == "fail"]
        logging.info("[generate_questions] finished. 题目生成：总题目 %d 条，passed %d 条，failed %d 条", 
                     len(generated_index2question_info_dict.keys()), len(passed_index2question_info_dict.keys()), len(failed_index2question_info_dict.keys()))
        reason = "生成的题目不满足预期：\n" + "\n".join(issues) if issues else ""
        return generated_index2question_info_dict, not failed_index2question_info_dict, reason


    """
    【1. 生成初始题目】
    return generated_index2question_info_dict （只包含题目本身）
    返回值示例：
    {
        1: {
            "question_index": 1,
            "question_subject": "smile",
            "description": "Does the person have a subtle smile?"
        },
        2: {
            "question_index": 2,
            "question_subject": "skin_tone",
            "description": "Is the person's original skin tone preserved?"
        }
    }
    """
    def _generate_initial_questions(self, instruction: str, src_path: str) -> Dict[int, Dict]:
        """一次生成五个方面的题目初稿，再统一分配编号。"""
        # 【1. 生成题目】
        # 一次返回五组题目；不同方面不能重复出题，不适用的方面返回空列表。
        prompt = build_question_generation_prompt(instruction, self._QUESTION_GENERATION_ASPECTS)
        result = call_mllm_refine(
            prompt=prompt, image_paths=[str(src_path)],
            engine=self.generator_engine,
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="generate_questions",
        )

        # 【2. 统一编号】
        # 按预定义方面的顺序收集题目；编号由程序分配，aspect 不作为类型标签。
        generated_index2question_info_dict = {}
        next_index = 1
        for aspect, _ in self._QUESTION_GENERATION_ASPECTS:
            for question_info in result[aspect]:
                generated_index2question_info_dict[next_index] = {
                    "question_index": next_index,
                    "question_subject": question_info["question_subject"],
                    "description": question_info["description"],
                }
                next_index += 1

        # 【3. 检查初稿】
        # 单个方面为空是正常情况，但全部为空就没有可供后续评分的题目。
        if not generated_index2question_info_dict:
            raise RuntimeError("all question aspects returned empty lists")

        logging.debug("[_generate_initial_questions] finished. 全部题目：\n%s", json.dumps(generated_index2question_info_dict, ensure_ascii=False, indent=4))
        return generated_index2question_info_dict

    def _supplement_question_scope(self, instruction, src_path, questions):
        """一次分析全部必要要求，仅追加缺失题；旧题内容和编号由程序保留。"""
        result = call_mllm_refine(
            prompt=build_question_scope_review_prompt(instruction, questions),
            image_paths=[str(src_path)],
            engine=self.reviewer_engine,
            post_verification_func=self._validate_question_scope_response,
            kwargs={"question_indices": sorted(questions)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="review_question_scope",
        )
        supplemented = deepcopy(questions)
        next_index = max(questions, default=0) + 1
        for requirement in result["required_checks"]:
            question = requirement["supplemental_question"]
            if question is None:
                continue
            supplemented[next_index] = {
                "question_index": next_index,
                "question_subject": question["question_subject"],
                "description": question["description"],
            }
            next_index += 1
        logging.info("[scope] 必要要求 %d 条，补充题目 %d 条", len(result["required_checks"]),
                     len(supplemented) - len(questions))
        logging.debug("[scope] 覆盖分析：%s", json.dumps(result, ensure_ascii=False))
        return supplemented

    @staticmethod
    def _validate_question_scope_response(json_obj, question_indices):
        """校验覆盖映射与补题结构；语义上的必要性由 scope 模型审查。"""
        if not isinstance(json_obj, dict):
            return False, None, "scope response must be an object"
        if not isinstance(json_obj.get("thinking"), str) or not json_obj["thinking"].strip():
            return False, None, "thinking must contain a concise coverage assessment"
        requirements = json_obj.get("required_checks")
        if not isinstance(requirements, list) or not requirements:
            return False, None, "enumerate all necessary requirements, including covered ones"
        for row in requirements:
            if not isinstance(row, dict):
                return False, None, "each requirement must be an object"
            for key in ("check_description", "why_check_is_necessary", "coverage_explanation"):
                if not isinstance(row.get(key), str) or not row[key].strip():
                    return False, None, f"{key} must be a non-empty string"
            indices = row.get("covered_by_question_indices")
            if (not isinstance(indices, list)
                    or any(type(i) is not int or i not in question_indices for i in indices)
                    or len(indices) != len(set(indices))):
                return False, None, "covered_by_question_indices must contain unique existing integer indices"
            if "supplemental_question" not in row:
                return False, None, "include supplemental_question, using null for covered requirements"
            question = row["supplemental_question"]
            if indices:
                if question is not None:
                    return False, None, "covered requirements must not receive supplemental questions"
            elif (not isinstance(question, dict)
                  or set(question) != {"question_subject", "description"}
                  or any(not isinstance(v, str) or not v.strip() for v in question.values())):
                return False, None, "uncovered requirements need one atomic question without an index"
        return True, json_obj, ""

    """
    【2. 检查所有生成的题目是否符合预期（预定义的五方面的要求）】
    返回值示例：
    [
        {
            "question_index": 1,
            "status": "pass",
            "reasoning": "题目只检查是否有轻微微笑，要求明确。",
            "operation": None
        },
        {
            "question_index": 2,
            "status": "fail",
            "reasoning": "题目同时检查肤色和皮肤纹理，包含两个独立要求。",
            "operation": {
                "type": "split",
                "input_indices": [2],
                "revision_guidance": "拆成两道题：一道检查原有肤色是否保留，另一道检查原有皮肤纹理是否保留。"
            }
        }
    ]
    全部通过时，每条记录的 operation 都是 None。
    合并多道题时，只在最小编号的记录中保存合并计划，其余参与合并的记录的 operation 为 None。
    """
    def _review_question_content(self, instruction, src_path, failed_question_infos, passed_question_infos, failed_question_review_history):
        """调用审查模型，检查待确认题目的内容。"""
        # 题目审核：只看 source image，判断“题目是否写得合理”，不回答题目，也不判断 target。
        # 提示词包含待审查题目、已冻结题目和全部历史反馈，但只允许审查待确认编号。
        logging.debug("[_review_question_content] start. 源图=%s\n编辑指令全文：\n%s\n待审查=%s；已冻结=%s", src_path, instruction, sorted(failed_question_infos), sorted(passed_question_infos))

        prompt = build_question_content_review_prompt(
            instruction, failed_question_infos, passed_question_infos, failed_question_review_history,
        )
        result = call_mllm_refine(
            prompt=prompt, image_paths=[str(src_path)],
            engine=self.reviewer_engine,
            post_verification_func=self._validate_question_review_response,
            kwargs={"question_indices_to_review": sorted(failed_question_infos)},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="review_question_content",
        )
        
        question_review_list = result["question_reviews"]
        logging.debug("[_review_question_content] finished. 审查结果：\n%s", json.dumps(question_review_list, ensure_ascii=False, indent=2))
        return question_review_list

    def _revise_failed_questions(
        self, instruction, src_path, failed_question_infos, passed_question_infos, failed_question_reviews,
    ):
        """按审查计划修改未通过的题目，返回新结果，保留旧结果供前后对照。"""
        # failed题目修改：按照review中的修改操作建议执行，不自行增删操作。
        
        logging.debug("[_review_question_content] start. 源图=%s\n编辑指令全文：\n%s\n待审查=%s；已冻结=%s", src_path, instruction, sorted(failed_question_infos), sorted(passed_question_infos))

        failed_question_reviews = [row for row in failed_question_reviews if row["status"] == "fail"]
        revision_plans = [row["operation"] for row in failed_question_reviews if row["operation"] is not None]
        prompt = build_question_revision_prompt(instruction, failed_question_infos, passed_question_infos, failed_question_reviews)
        revised_result = call_mllm_refine(
            prompt=prompt, image_paths=[str(src_path)],
            engine=self.generator_engine,
            post_verification_func=self._validate_question_revision_response,
            kwargs={"plans": revision_plans, "questions": failed_question_infos},
            response_format={"type": "json_object"},
            interaction_logger=self.interaction_logger,
            logger_stage="revise_question_content",
        )

        # 新题目编号
        revised_next_index = max(max(failed_question_infos), max(passed_question_infos, default=0)) + 1
        revised_failed_question_infos = self._modify_split_or_merge_questions(failed_question_infos, revised_result["operations"], revised_next_index)
        logging.info("[revise_question_content] 修改后的题目：\n%s", json.dumps(revised_failed_question_infos, ensure_ascii=False, indent=2))
        return revised_failed_question_infos

    @staticmethod
    def _modify_split_or_merge_questions(questions_info_dict, operations, next_index):
        """直接更新并返回题目字典：修改保留编号，拆分和合并使用新编号。

        【输入示例】
        operations 是修改模型返回的操作列表，包含实际生成的题目内容：
        [
            # 修改：1 → 1，保留编号 1。
            {
                "type": "modify",
                "input_indices": [1],
                "questions": [
                    {"question_subject": "smile", "description": "Does the person have a subtle smile?"}
                ]
            },
            # 拆分：1 → n，删除编号 2，为三道新题分配新编号。
            {
                "type": "split",
                "input_indices": [2],
                "questions": [
                    {"question_subject": "skin_tone", "description": "Is the original skin tone preserved?"},
                    {"question_subject": "clothing", "description": "Is the original clothing preserved?"},
                    {"question_subject": "background", "description": "Is the original background preserved?"}
                ]
            },
            # 合并：n → 1，删除编号 3、4、5，为合并后的题目分配一个新编号。
            {
                "type": "merge",
                "input_indices": [3, 4, 5],
                "questions": [
                    {"question_subject": "hair_color", "description": "Is the person's hair uniformly brown?"}
                ]
            }
        ]
        input_indices 指定删除哪些旧题，questions 提供实际写入的新题内容。
        新题不携带编号，由本函数分配；拆分和合并的 n ≥ 2，无固定上限。
        此处包含 questions；审查阶段的操作建议则包含 revision_guidance。
        """
        for operation in operations:
            input_question_indices = operation["input_indices"]
            replacement_questions = operation["questions"]
        
            # 【1. 分配编号】
            # 修改保留原编号；拆分和合并从 next_index 开始分配新编号。
            # next_index 大于所有已通过和未通过题目的编号。
            if operation["type"] == "modify":
                output_question_indices = input_question_indices
            else:
                output_question_indices = list(
                    range(next_index, next_index + len(replacement_questions))
                )
                next_index += len(replacement_questions)

            # 【2. 删除旧题】
            for question_index in input_question_indices:
                del questions_info_dict[question_index]

            # 【3. 写入新题】
            # 修改写入一道，拆分写入多道，合并写入一道。
            for question_index, question_info in zip(output_question_indices, replacement_questions):
                questions_info_dict[question_index] = {
                    "question_index": question_index,
                    "question_subject": question_info["question_subject"],
                    "description": question_info["description"],
                }

            logging.info("[_modify_split_or_merge_questions] %s：%s → %s", operation["type"], input_question_indices, output_question_indices)
        return questions_info_dict


    # 确认问题检查的结果是pass/fail
    @staticmethod
    def _confirm_passed_questions(failed_question_infos, passed_question_infos, failed_question_review_list, review_history_list):
        """将本轮审查通过的题目移入已通过字典。

        直接修改传入的两个字典，返回（剩余未通过题目字典，累计已通过题目字典）。
        审查结果已经过校验，覆盖本轮全部待审查题目。
        审查理由保存在 question_review_history 中。
        """
        review_history_list.append(deepcopy({
            "question_infos": list(failed_question_infos.values()),
            "review_result": failed_question_review_list,
        }))
        
        for row in failed_question_review_list:
            if row["status"] == "pass":
                index = row["question_index"]
                passed_question_infos[index] = failed_question_infos.pop(index)

        return failed_question_infos, passed_question_infos, review_history_list


    # 模型返回值校验，不参与流程调度。
    # _validate_* 返回 (是否通过, 解析结果, 错误说明)，供 call_mllm_refine 修复/重试。
    @classmethod
    def _validate_question_review_response(cls, json_obj, question_indices_to_review):
        """只检查待审查编号与修改计划是否一致，防止漏题或修改已冻结题目。"""
        # 1. 检查审查对象与通过状态是否匹配本轮待审查题目。
        reviews = json_obj["question_reviews"]
        logging.debug("[validate_review] 待审查编号=%s；返回编号=%s", question_indices_to_review,
                      [row["question_index"] for row in reviews])
        returned_indices = [row["question_index"] for row in reviews]
        if (any(type(index) is not int for index in returned_indices)
                or sorted(returned_indices) != sorted(question_indices_to_review)):
            return False, None, (
                "Review each pending index exactly once using integer question_index values. "
                f"Expected indices: {sorted(question_indices_to_review)}; "
                f"received indices: {returned_indices}."
            )
        # 【统一顺序】
        # 编号完整且无重复即可，返回顺序由程序整理，不为排序重新请求模型。
        reviews.sort(key=lambda row: row["question_index"])
        if any(row["status"] not in ("pass", "fail") for row in reviews):
            return False, None, "review status must be pass or fail"
        failed = [row["question_index"] for row in reviews if row["status"] == "fail"]
        covered = []
        for row in reviews:
            if not isinstance(row["reasoning"], str) or not row["reasoning"].strip():
                return False, None, "reasoning must be a non-empty string"
            operation = row["operation"]
            if operation is None:
                continue
            if row["status"] == "pass":
                return False, None, "passing questions must have operation=null"
            kind = operation["type"]
            if kind not in ("modify", "split", "merge"):
                return False, None, "operation must be modify, split or merge"
            inputs = operation["input_indices"]
            if kind in ("modify", "split") and len(inputs) != 1:
                return False, None, "modify and split require exactly one input"
            if kind == "merge" and len(inputs) < 2:
                return False, None, "merge requires at least two inputs"
            if row["question_index"] != min(inputs):
                return False, None, "store the operation on its lowest input index"
            if not isinstance(operation["revision_guidance"], str) or not operation["revision_guidance"].strip():
                return False, None, "revision_guidance must be a non-empty string"
            covered.extend(inputs)

        # 2. 检查修改计划覆盖范围：比较列表而非集合：同时检查遗漏、重复和越界编号。
        logging.debug("[validate_review] 未通过编号=%s；操作计划覆盖编号=%s", failed, sorted(covered))
        if sorted(covered) != sorted(failed):
            return False, None, "operations must cover each failed question exactly once"
        return True, json_obj, ""

    @classmethod
    def _validate_question_revision_response(cls, json_obj, plans, questions):
        """修改必须遵守批准的计划；普通修改保留原题主题和编号。"""
        operations = json_obj["operations"]
        logging.debug("[validate_revision] 批准计划 %d 条；返回操作 %d 条", len(plans), len(operations))
        if len(operations) != len(plans):
            return False, None, "return one result per approved operation"
        for operation, plan in zip(operations, plans):
            logging.debug("[validate_revision] 核对计划 %s %s：返回 %s %s，输出 %d 道", plan["type"],
                          plan["input_indices"], operation["type"], operation["input_indices"],
                          len(operation["questions"]))
            if (operation["type"], operation["input_indices"]) != (plan["type"], plan["input_indices"]):
                return False, None, "operation and inputs must match the approved plan"
            outputs = operation["questions"]
            if plan["type"] == "split" and len(outputs) < 2:
                return False, None, "split requires at least two outputs"
            if plan["type"] in ("modify", "merge") and len(outputs) != 1:
                return False, None, "modify and merge require exactly one output"
            if plan["type"] == "modify":
                original = questions[plan["input_indices"][0]]
                if outputs[0]["question_subject"] != original["question_subject"]:
                    return False, None, "modify must retain question_subject"
        return True, json_obj, ""


# 生成、审查、修改的提示词
QUESTION_CONTENT_RULES = """Look at the SOURCE image and read the edit instruction.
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

Define the intended extent, not just the direction of change. Preserve qualifiers
such as subtle, gentle, restrained or exaggerated in the question itself.
For a degree-sensitive edit, ask whether that property reaches the appropriate
extent: both too little and too much can miss the requirement. For example, a
subtle smile should be achieved without becoming an exaggerated grin.
Do not turn "enlarge the eyes" into "make the eyes as large as possible".
Use the instruction, SOURCE proportions and style, and task context to describe
the intended extent; do not invent numerical limits or assume all edits must be
minimal. Explicitly requested exaggeration is allowed and must be achieved.

Organize question content around these five generation aspects:
| Generation aspect | What to check |
| --- | --- |
| instruction | Explicitly requested outcomes, including explicitly required preservation |
| edit_appearance | The edited content's own shape, structure, texture, clarity and artifacts, such as unusual blur, smudging or doubled edges |
| edit_consistency | Relationships between edited content and its surroundings: boundary continuity, contact, relative lighting, cast shadows, occlusion and perspective |
| aesthetic_quality | Instruction- and source-style-grounded color harmony, visual balance and stylistic expression; no generic beauty preferences or duplicate appearance/consistency checks |
| preservation | Source properties that should remain: identity, skin tone, clothing, accessories, text, color, texture, background, object positions, proportions, composition and overall brightness |
These aspects organize generation, not downstream classification labels.

Use the following dimensions as a coverage guide within those five aspects.
First identify the relevant subjects/objects, attributes, counts, scene, actions,
spatial relationships, style and text in the instruction and SOURCE. Resolve
which subject each request applies to, especially with multiple people or objects.
These elements are not an exhaustive list and are not mandatory output categories.

| Check dimension | Explanation and applicability | Typical failures to consider | Example focused questions |
| --- | --- | --- | --- |
| Instruction following | Check requested subjects, objects, attributes, counts, actions, positions and text, including the intended degree and target subject. | The wrong person is edited; a requested object is missing; an action is not performed. | For a left-person smile edit: Does the person on the left show the requested subtle smile? For a two-dog request: Are there two dogs as requested? |
| Intent and contextual fit | Check that the actual result fulfills explicit requirements and context-supported intent, rather than merely containing related content. Reasoning is a way to interpret requirements, not an extra scoring category. Do not invent preferences or strengthen quantifiers. | A requested subtle smile becomes a broad grin; sunglasses are present but not worn by the requested dog. | For a sunglasses edit: Is the specified dog wearing the sunglasses? Do not repeat this under instruction following as another scored question. |
| Subject consistency | Preserve unrequested defining properties of people, pets, products and scene elements, allowing changes needed for the edit. Name the specific property. | A pet changes breed while its collar is edited; a product's silhouette changes during recoloring. | Is the dog's source coat pattern preserved during the collar edit? |
| Structural accuracy | Check the edited region's anatomy, shape and object structure relative to source style and requested transformation. Do not demand photorealistic anatomy for deliberate stylization. | Added fingers, warped lips, broken object geometry or unintended changes in proportions. | Are the edited lips anatomically plausible for the requested smile? |
| Clarity | Check whether the edit introduces unintended blur, smudging or oversharpening in relevant details. Preserve intentional depth of field and existing source softness unless repair is requested. | An edited eye becomes smeared; sharpening introduces ringing. | Has the edit avoided introducing visible blur around the eyes relative to the source? |
| Image quality | Check applicable exposure, noise, color and artifact problems introduced or worsened by editing. Select individual properties, not a bundled overall-quality question. | Newly clipped highlights, block artifacts, doubled edges or halos. | Has the edited mouth avoided acquiring a visible halo? |
| Aesthetic quality | Check a concrete aesthetic outcome supported by the instruction or source style, such as a requested restrained palette or visual balance. Do not impose generic attractiveness or require every image to be publishable. | An explicitly muted palette becomes garish; a requested balanced arrangement remains strongly lopsided. | If a muted palette is requested: Does the edited region use the requested restrained saturation? Omit this dimension if no independent requirement is justified. |
| Style and task response | Check whether the requested transformation actually takes effect on the authorized object, rather than merely adding a superficial effect. | An oil-painting request only produces a color tint; a replacement garment is pasted beside the person rather than worn. | Does the specified person's rendering exhibit the requested oil-painting treatment? Check background preservation separately when applicable. |
| Person and identity similarity | Preserve recognizable identity and relevant source features except those explicitly changed. Identity is not pixel equality; expressions may alter cheeks and eye corners. | Face replacement, unintended age shift or loss of an identifying feature. | Is the person still recognizably the same individual after the smile edit, allowing the requested expression changes? |
| Edit naturalness and within-style coherence | Check that expression, pose, surface rendering or local transitions are coherent within the source and requested style. Stylized edits need not look photographic; avoid a vague AI-look judgment. | Plastic-looking skin in a natural-photo edit; locally incoherent contour treatment in a cartoon edit. | For a natural-photo edit: Does the edited facial skin retain natural-looking texture rather than a plastic appearance? |
| Material and detail fidelity | Check requested material changes or preservation of source texture, patterns and local details. Do not confuse a material looking plausible with the original material being preserved. | Unrequested fur-to-plastic change, erased fabric patterns or lost seams. | During recoloring, is the shirt's source fabric pattern preserved? |
| Color accuracy | Compare against the requested color when recoloring, against source color when preserving, or examine an unintended local color defect. These are different requirements. | The requested red is not achieved; source skin tone shifts; recoloring creates unnatural patches. | Is the shirt the requested red? Is the source skin tone preserved? Has recoloring avoided introducing unnatural color patches? Use only applicable, nonduplicated questions. |
| Lighting and spatial plausibility | Check relevant illumination, cast shadows, reflections, perspective and occlusion against source conditions and the requested scene. Respect intentional nonphysical requests. | A new shadow opposes the light direction; an added object has inconsistent reflection or depth ordering. | Does the added hat's cast shadow follow the scene's light direction? Check contact separately if relevant. |
| Text and product fidelity | Check exact requested text or product properties, preserve unedited source lettering/logos/packaging, and check rendering defects separately. Do not guess unreadable source text. | Incorrect replacement lettering, distorted retained logos, lost packaging detail or duplicated text edges. | Does the sign show the requested word? Is the untouched logo's shape preserved? Has the edited lettering avoided doubled edges? |
| Subject interaction | Check whether subjects actually perform the requested relationship and whether contact, wearing, grasping or support is plausible. Being nearby is not equivalent to interacting. | A hand hovers beside an object it should hold; clothing floats; two requested interacting people merely stand nearby. | Is the specified hand grasping the cup? If separately relevant, does the hand avoid intersecting the cup's solid surface? |

The rows overlap intentionally as reading aids, not as independent scoring slots.
Choose the best-fitting generation aspect for each concrete requirement and ask
it only once. Do not generate one question per table row or copy examples whose
objects/requirements are absent. Failure examples are possibilities to check,
not claims that a defect exists in the unseen TARGET. This task evaluates a single
edit; do not add batch diversity, latency, cost or unrelated business requirements.

Aesthetic checks must respect deliberate exaggeration, asymmetry or unusual styles;
omit them when no specific, relevant aesthetic requirement can be justified.
Do not add vague questions about whether the result "suits the portrait" or
"preserves its visual character" when they merely repeat existing requirements
or introduce an unsupported aesthetic preference. An empty aesthetic list is valid.
Aesthetic appeal, harmony and style consistency do not authorize changing other
objects or properties. Stylizing a person does not authorize stylizing the background.
Each aspect may need several atomic questions or none; do not bundle it into one
question or turn every listed example into a mandatory check.
Select applicable dimensions and name the specific content visible in the SOURCE.
Judge naturalness relative to the source style and requested result; a stylized
or deliberately unusual edit need not look like a photo.

Make every question atomic:
- Each question centers on one core concern: a property, outcome or relationship.
  It may include multiple constraints defining success for that concern, such as
  degree bounds, preservation conditions and allowed accompanying changes.
  One constraint being met while another is not does not by itself require a split.
  Separate genuinely independent concerns; sharing an image region or a sentence
  does not make unrelated requirements one concern.
- The intended extent and its bounds can jointly define one property's target.
  Do not mechanically split a suitable-range question into "changed enough" and
  "not changed too much". However, separate questions may share a core concern
  or overlap in constraints; this alone does not make them invalid or require
  merging. Preserve each question's intended bounds and allowances through
  every revision, split or merge.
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
- When considering redundancy, ask whether failures of the questions would
  identify different problems and call for different corrective actions.
  Distinct failure diagnoses or correction directions support keeping questions
  separate, even when they share a core concern. If they merely rephrase the same
  failure and correction, prefer merging. This is guidance, not an automatic
  merge rule or a requirement that every question have a unique core concern.
  Avoid overall questions that merely rescore an existing collection of concerns.
- Atomic does not mean exhaustive. Include distinct, relevant checks, not a
  checklist of every imaginable defect for every region. Different names for
  the same visual failure may be redundant: doubled eye edges and duplicated eye
  details may describe the same defect. Consider their failure diagnoses and
  correction directions before deciding whether to merge. Do not split merely to
  increase question count, or bundle genuinely different requirements to reduce it.

Frame defect checks relative to SOURCE and the requested result. Ask whether the
edit introduces or worsens unintended blur, smoothing or other defects, rather
than demanding absolute perfection. Existing softness is not a new editing defect;
do not require sharpening unless requested. If repairing a source defect is
explicitly requested, its remaining presence is relevant to that repair question.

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

"""


# 首次生成的提示词
def build_question_generation_prompt(instruction, question_generation_aspects):
    """一次生成所有方面的题目，按方面分组返回。"""
    output_example = {
        aspect: [
            {
                "question_subject": "short_snake_case", 
                "description": "One complete atomic question?"
            }
        ]
        for aspect, _ in question_generation_aspects
    }
    prompt = QUESTION_CONTENT_RULES.format(instruction=instruction) + f"""
Generate questions for all of these aspects in one response:
{json.dumps(dict(question_generation_aspects), ensure_ascii=False, indent=2)}
Cover all important applicable requirements now. A separate scope review will
check for necessary omissions before content review freezes passing questions.
Content review can only modify, split or merge existing questions.
Avoid duplicate checks across aspects; place each check under its best-fitting aspect.
Return every aspect key, using an empty list when no check is applicable.
The example below illustrates the format, not a required question count.
Return JSON only:
{json.dumps(output_example, ensure_ascii=False, indent=4)}
Return no question indices or classification flags; the application assigns indices.
"""
    return prompt


def build_question_scope_review_prompt(instruction, questions):
    """先分析必要要求，再核对完整初稿；输出覆盖依据及仅针对缺口的补题。"""
    return QUESTION_CONTENT_RULES.format(instruction=instruction) + f"""
Audit the scope of this question set before any questions are frozen.
First identify ALL necessary, distinct requirements justified by the instruction
and SOURCE, then map each requirement to the existing questions. In thinking,
give a concise coverage assessment with the key grounds for inclusion and
exclusion. In required_checks, enumerate both covered and missing checks.
This is a necessity assessment, not an exhaustive inventory of possible defects.
The five generation aspects are reading aids, not mandatory quotas. An empty
aspect is not evidence of a gap. Do not invent a requirement to fill an aspect.
Include explicit requested outcomes and important, independently justified
quality/preservation checks. Optional accompanying changes are not requirements.
Do not judge the unseen TARGET or assume defects exist.

Read actual question wording, not just question_subject. An existing bundled or
poorly worded question can already cover a requirement: content review will
repair or split it later. Do not add a clearer duplicate as a scope supplement.
Different names for the same requirement do not establish a gap. Existing
questions may cover multiple requirements; list their indices where applicable.
For partial coverage, separate the covered requirement from the genuinely missing
independent requirement. Never repeat the covered part in a new question.
Preserve requested degree bounds and allowances; do not treat each bound as a
separate requirement. Do not create contradictory preservation constraints.

For every check, check_description states WHAT must be checked.
why_check_is_necessary explains WHY it is necessary, citing the specific
instruction or visible SOURCE evidence. coverage_explanation explains whether
the existing questions cover it. covered_by_question_indices lists existing question indices that cover it.
If covered_by_question_indices is nonempty, supplemental_question MUST be null.
If covered_by_question_indices is empty, explain why no existing question covers this necessary
requirement and supply exactly one atomic supplemental_question. Include all
necessary gaps in this response; there is no fixed supplementation count.
Deduplicate supplements against existing questions AND each other.
Do not rewrite, delete, renumber or return replacements for existing questions.
All original and supplemental questions will undergo content review together,
where pending duplicates can be merged before passing questions are frozen.

Existing questions (read-only):
{json.dumps(list(questions.values()), ensure_ascii=False, indent=2)}

Return JSON only with this structure:
{{
  "thinking": "Concise coverage assessment and grounds for inclusion/exclusion",
  "required_checks": [
    {{
        "check_description": "One necessary atomic requirement",
        "why_check_is_necessary": "Specific instruction or visible source evidence",
        "covered_by_question_indices": [1],
        "coverage_explanation": "How the existing wording covers this requirement",
        "supplemental_question": null
    }},
    {{
        "check_description": "A genuinely missing necessary requirement, if any",
        "why_check_is_necessary": "Specific grounds making this check necessary",
        "covered_by_question_indices": [],
        "coverage_explanation": "Why existing questions do not cover this requirement",
        "supplemental_question": {{
            "question_subject": "short_snake_case",
            "description": "One complete atomic question?"
        }}
    }}
  ]
}}
The example illustrates the format only. Use actual existing indices. If nothing
is missing, enumerate covered requirements with no supplemental questions.
"""


# 题目五方面合理性检查的提示词
def build_question_content_review_prompt(instruction, failed_question_infos, passed_question_infos, question_review_history):
    """审查待确认题目，已确认题目仅作只读上下文。"""
    criteria = QUESTION_CONTENT_RULES.format(instruction=instruction) + """
Review question definitions only: atomicity, clarity, preservation of requested
outcomes and allowances, duplicates and contradictions. Classification is a
later stage: do not assign or review cep_usage.
Check that degree bounds survive, that source imperfections are not treated as
new defects, and that aesthetic checks have an independent grounded requirement.
Do not demand further splitting solely because one property's acceptable range
has both a lower and an upper bound, or because one defect has several names.
Allow multiple constraints around one core concern. Do not mark questions as
fail solely because they share a core concern or overlap in constraints.
For a proposed merge, explain whether the questions merely describe the same
failure and correction, rather than distinct problems or correction directions.
Use this as a reasoned recommendation, not a mandatory merge test.
Allowed corrections: modify (1->1), split (1->n), merge (n->1), where n >= 2
with no fixed upper limit. Choose n according to the actual requirements. Do not propose
add/delete or add independent requirements disguised as a split. For each
operation give concrete wording guidance. Only failed pending indices may be
inputs; every failed index must appear in exactly one operation. A merge needs
at least two failed pending inputs, never a confirmed or passing question.
Put the operation inside its question review:
"operation": {"type": "modify", "input_indices": [1], "revision_guidance": "Concrete correction"}
For modify/split, attach the operation to its single input question. For merge,
store the operation only on the review of the smallest input index; set operation
to null on the other participating reviews. All participants must have status fail.
Passing questions must have operation=null. revision_guidance must give concrete
wording changes, including all requirements to separate when splitting.
In reasoning explain atomicity and whether the question correctly defines its
intended requirement. For failed questions explain the actual problem.
"""
    prompt = criteria + f"""
Use SOURCE only. Do not answer questions or judge unseen TARGET quality.
Review EVERY pending question in one response, in the given index order.
Confirmed questions are read-only context, not subjects of this review. Never
return a review or propose changes for a confirmed index. If a pending question
conflicts with confirmed content, correct only the pending question.
Verify claims against actual wording/flags; do not claim an explicit property
is missing. Do not request stylistic changes. Compare against ALL earlier reviews,
not only the most recent one. Check that earlier valid requirements and corrections
remain satisfied after later modifications, splits and merges. Historical questions
are read-only context; review only the current pending indices. Previous feedback
may be mistaken; explain any reversal instead of silently changing criteria.
Pending indices in ascending order:
{json.dumps(sorted(failed_question_infos))}
Pending questions:
{json.dumps([failed_question_infos[i] for i in sorted(failed_question_infos)], indent=4, ensure_ascii=False)}
Confirmed questions (read-only):
{json.dumps(passed_question_infos, indent=4, ensure_ascii=False)}
Full review history, oldest to newest (empty on the first review):
{json.dumps(question_review_history, ensure_ascii=False)}
Return JSON with only question_reviews. It must include exactly every pending index,
with status "pass" or "fail" and non-empty reasoning. Never infer pass from
absence in a previous response. Include operation on every review, using null
when appropriate. Do not return separate top-level issues or operations lists.
Example response:
{{
    "question_reviews": [
        {{
            "question_index": 1, 
            "status": "pass", 
            "reasoning": "Specific judgment", 
            "operation": null
        }}
    ]
}}
Use the ACTUAL pending indices, which may have gaps.
"""
    return prompt


# 按外部指导修改问题的提示词
def build_question_revision_prompt(instruction, failed_question_infos, passed_question_infos, failed_question_reviews):
    """要求模型严格执行已批准的修改、拆分或合并计划。"""
    prompt = QUESTION_CONTENT_RULES.format(instruction=instruction) + f"""
Read the failed question reviews below, including each question's reasoning.
Apply exactly their non-null operations to pending questions only, in review order.
A merge operation appears only once; other participating questions have operation=null.
Use their reasoning too, without adding extra operations.
modify is 1->1, split is 1->n, merge is n->1, where n >= 2 with no fixed upper
limit. Follow revision_guidance in each operation. For split, produce as many
atomic questions as needed to cover the input requirements. Preserve the input requirements
and relevant allowances. Do not introduce unrelated requirements. Do not rewrite
confirmed questions. Do not output indices or classification flags.
Current pending questions:
{json.dumps([failed_question_infos[i] for i in sorted(failed_question_infos)], ensure_ascii=False)}
Confirmed questions (read-only):
{json.dumps([passed_question_infos[i] for i in sorted(passed_question_infos)], ensure_ascii=False)}
Failed question reviews (including reasoning and operations):
{json.dumps(failed_question_reviews, ensure_ascii=False)}
Return JSON only: 
{{
    "operations": [
        {{
            "type": "modify", 
            "input_indices": [1],
            "questions": [
                {{
                    "question_subject": "subject", 
                    "description": "Revised question?"
                }}
            ]
        }}
    ]
}}
.
Return one entry per approved operation in exactly that order. For modify keep
the original question_subject. For split/merge choose subjects for the new
questions; the application will allocate fresh indices and record lineage.
"""
    return prompt


def test() -> None:
    from ..utils.llm_clients.interaction_logger import InteractionLogger

    generator_engine = "gpt-6-luna"
    reviewer_engine = "gpt-6-sol"

    # 来自 /home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/result.json
    instruction = "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration."
    src_path = "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg"
    logger = InteractionLogger()
    try:
        questions_info, passed, reason = AtomicQuestionGenerator(
            generator_engine=generator_engine,
            reviewer_engine=reviewer_engine,
            interaction_logger=logger,
        ).generate_questions(instruction, src_path)
        print (json.dumps(questions_info, indent=4, ensure_ascii=False))
        print(passed, reason)
    finally:
        logger.save_to_file("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/pico_29/pico_sft_229964_v0/generator_interactions.json")


if __name__ == "__main__":
    test()
