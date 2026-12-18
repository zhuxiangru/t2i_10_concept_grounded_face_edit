# """为一个样本共用一套题目，评估多个候选并选出最佳图；命令行支持遍历样本。"""
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial

import argparse
import json
import logging
import sys
import time
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, "/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10")
    __package__ = "src.orchestrator"


from ..utils.logging_config import LOG_LEVEL, LOG_FORMAT, DATE_FORMAT
from ..utils.llm_clients.interaction_logger import InteractionLogger

from .image_inputs import AUXILIARY_DESCRIPTIONS, normalize_auxiliary_tools
from .judge_one_pair import FullJudgeOnePair, SimpleJudgeOnePair
from .rubric_aggregator import DataSelectionDNEPRatingAggregator, RewardQuestionGapRatingAggregator
from .dataset_selector import select_candidates


def run_one_sample(
    sample: dict,
    auxiliary_root: Path,
    question_engine: str | None = None,
    judge_engine: str | None = None,
    Q_threshold: float = 5.0,
    C_threshold: float = 6.0,
    E_threshold: float = 6.0,
    P_threshold: float = 6.0,
    photo_format: str = "jpeg",
    jpeg_quality: int = 90,
    question_review_engine: str | None = None,
    max_question_revisions: int = 3,
    answer_review_engine: str | None = None,
    max_answer_revisions: int = 3,
    *,
    mode: str = "full",
    auxiliary_tools: list[str] | None = None,
    existing_question_infos: list[dict] | None = None,
    existing_results: list[dict] | None = None,
    select_candidates_fun_handler: Callable = select_candidates,
) -> tuple[dict | None, bool, str]:
    """确定共用题目 → 逐候选评分 → 选择最佳图 → 返回完整输入输出。

    auxiliary_root 为已包含 uid 的样本辅助图目录，不再追加目录层。
    本函数只保存辅助图，不写结果或交互 JSON 文件；完整数据通过 result 返回。
    返回 (result, passed, reason)。passed 表示评估流程是否完成，不代表选中了候选。
    result 中 interactions 包含完整的本次交互记录；输入无法使用时 result 为 None。

    sample 输入示例：
    {"uid": "example", "instruction": "Make the person smile",
     "src_path": "/data/source.jpg", "tgt_paths": ["/data/target1.png", "/data/target2.png"]}
    返回值保留 sample 全部字段，并加入模型配置、阈值、辅助图目录及：
    {"results": [{"results": 逐题答案列表, "rating": 用途对应的结果, "image_paths": 图片角色路径}],
     "best_tgt_path": 最佳候选绝对路径或None, "interactions": 完整交互记录}。

    题目配置由 AtomicQuestionsDeterminer 使用；judge_engine 是答案生成模型。
    auxiliary_tools 默认 None 使用全部六张辅助图；[] 只用原图和目标图，也可指定工具名子集。
    mode 默认 full；simple 仅生成分数，不审改答案，保留客户端重试。
    两种模式的题目流程相同；增量结果必须来自同一模式。
    题目流程返回 passed=False 时记录原因并停止候选评分。
    答案审查和单图聚合由 FullJudgeOnePair 完成，不在此处重复校验。
    select_candidates_fun_handler 默认是数据筛选器 select_candidates；可传入其他候选选择器。
    默认筛选器接收当前阈值参数；自定义 handler 只接收候选索引到逐图评分结果的映射。
    best/best_qualified 为默认数据筛选器提供的并列最优候选索引列表，不代表内部排名。
    数据筛选 rating 为 (D, N, E, P)；RL rating 为独立的最大缺口、缺口题数、缺口总和。
    顶层不保存 score 字段。best_qualified 只包含 Q、C 均达标候选。
    best_tgt_path/index 是 best_qualified 首项的兼容展示字段。
    增量调用传入 existing_question_infos=上次结果["question_infos"] 和 existing_results=上次结果["results"]；
    按 image_paths.target 匹配，存在条目即复用，包括 error 条目，不依赖 best/rating。
    调用方保证原图、指令、题目和评估配置一致；删除旧失败条目即可重试。
    运行失败记录在返回结果的 error 中，完整结果和交互均由调用方保存。
    """
    selected_tools = normalize_auxiliary_tools(auxiliary_tools)
    # Historical entries without a mode belong to the original full flow.
    if mode not in ("full", "simple"):
        raise ValueError("mode must be full or simple")
    # 单候选与多候选统一采用传入门槛，不设置 E/P 特例。
    effective_E_threshold = E_threshold
    effective_P_threshold = P_threshold
    # 读取已有题目，按目标图路径索引已有候选结果。
    question_infos = existing_question_infos or None
    tgt_path2existing_results_dict = {}
    for entry in existing_results or []:
        if entry.get("mode", "full") != mode:
            raise ValueError("existing_results mode differs from requested mode")
        tgt_path2existing_results_dict[entry["image_paths"]["target"]] = entry

    # 【1. 准备输出目录、模型配置及共用交互日志】
    logging.info("开始样本 %s，共 %d 张候选图", sample["uid"], len(sample["tgt_paths"]))
    sample_dir = Path(auxiliary_root).expanduser().resolve()
    sample_dir.mkdir(parents=True, exist_ok=True)
    auxiliary_image_dirs = []
    runtime_errors = []
    logger = InteractionLogger()
    question_engine = question_engine or "gpt-6-luna"
    question_review_engine = question_review_engine or "gpt-6-sol"
    judge_engine = judge_engine or "gpt-6-luna"
    answer_review_engine = answer_review_engine or "gpt-6-sol"
    sample_result = {
        **sample,
        "mode": mode,
        "auxiliary_tools": selected_tools,
        "question_engine": question_engine,
        "question_review_engine": question_review_engine,
        "judge_engine": judge_engine,
        "answer_review_engine": answer_review_engine,
        "max_question_revisions": max_question_revisions,
        "max_answer_revisions": max_answer_revisions,
        "photo_format": photo_format,
        "jpeg_quality": jpeg_quality,
        "auxiliary_image_dirs": auxiliary_image_dirs,
        "Q_threshold": Q_threshold,
        "C_threshold": C_threshold,
        "E_threshold": effective_E_threshold,
        "P_threshold": effective_P_threshold,
        "question_infos": question_infos,
        "question_review": None,
        "results": [],
        "best": [],
        "best_qualified": [],
        "best_tgt_path": None,
        "best_tgt_index": None,
        "interactions": [],
    }

    judge_class = SimpleJudgeOnePair if mode == "simple" else FullJudgeOnePair
    judge = judge_class(
        judge_engine=judge_engine,
        answer_review_engine=answer_review_engine,
        max_answer_revisions=max_answer_revisions,
        interaction_logger=logger,
        question_engine=question_engine,
        question_review_engine=question_review_engine,
        max_question_revisions=max_question_revisions,
    )

    # 【2. 根据指令和 source 确定一次题目，全部候选共用】
    if question_infos is None:
        question_infos, passed, reason = judge.generate_questions(
            sample["instruction"], sample["src_path"]
        )
        sample_result["question_infos"] = question_infos
        sample_result["question_review"] = {"passed": passed, "reason": reason}
        if not passed:
            sample_result["interactions"] = logger.get_all_records()
            sample_result["error"] = reason
            return sample_result, False, reason

    # 【3. 逐对评分；仅没有条目的候选进入 FullJudgeOnePair】
    results = []
    for index, tgt_path in enumerate(sample["tgt_paths"]):
        if tgt_path in tgt_path2existing_results_dict:
            result = tgt_path2existing_results_dict[tgt_path]
        else:
            auxiliary_image_dir = str(sample_dir / f"{index:02d}_{Path(tgt_path).stem}")
            logging.info("候选 %d/%d：%s", index + 1, len(sample["tgt_paths"]), tgt_path)
            result, success, pair_reason = judge.judge_one_pair(
                instruction=sample["instruction"], src_path=sample["src_path"],
                tgt_path=tgt_path, auxiliary_image_dir=auxiliary_image_dir,
                question_infos=question_infos,
                auxiliary_tools=auxiliary_tools,
                Q_threshold=Q_threshold, C_threshold=C_threshold,
                E_threshold=effective_E_threshold, P_threshold=effective_P_threshold,
                photo_format=photo_format, jpeg_quality=jpeg_quality,
            )
            if not success:
                result = {
                    "results": [],
        "rating_type": "data_selection_dnep",
                    "rating": None,
                    "image_paths": {"source": sample["src_path"], "target": tgt_path},
                    "error": pair_reason,
                }
            result["auxiliary_image_dir"] = auxiliary_image_dir
            result["mode"] = mode

        if not result.get("error") and result.get("results"):
            try:
                result["rating_type"] = "data_selection_dnep"
                result["rating"] = DataSelectionDNEPRatingAggregator(
                    Q_threshold, C_threshold, effective_E_threshold, effective_P_threshold
                ).rating(result["results"])
            except ValueError as exc:
                result = dict(result, error=str(exc), rating=None)
        if result.get("error"):
            runtime_errors.append(str(result["error"]))
        auxiliary_image_dirs.append(result.get("auxiliary_image_dir"))
        results.append(result)

    # 【4. 独立评分 → 通过注入的 selector 生成选择结果】
    # 历史结果只有原子答案时也可离线计算，不需重新调用视觉模型。
    candidate_results = dict(enumerate(results))
    selection = select_candidates_fun_handler(
        candidate_results,
        Q_threshold=Q_threshold, C_threshold=C_threshold,
        E_threshold=effective_E_threshold, P_threshold=effective_P_threshold,
    )
    # 数据筛选器返回 best_qualified；RL selector 返回与输入候选顺序一致的 reward 列表。
    if isinstance(selection, dict):
        sample_result.update(selection)
        best_tgt_index = next(iter(selection.get("best_qualified", [])), None)
    else:
        sample_result["rewards"] = selection
        best_tgt_index = None
        for entry in results:
            if entry.get("error") or not entry.get("results"):
                entry["rating_type"] = "reward_question_gap"
                entry["rating"] = None
            else:
                entry["rating_type"] = "reward_question_gap"
                entry["rating"] = RewardQuestionGapRatingAggregator(
                    Q_threshold, C_threshold, effective_E_threshold, effective_P_threshold
                ).rating(entry["results"])
    best_tgt_path = (sample["tgt_paths"][best_tgt_index]
                     if best_tgt_index is not None else None)

    # 【5. 返回完整结果和交互，由调用方统一保存】
    sample_result.update(
        results=results,
        best_tgt_path=best_tgt_path,
        best_tgt_index=best_tgt_index,
        interactions=logger.get_all_records(),
    )
    logging.info("样本 %s：候选 %d 张，运行错误 %d 个，best=%s", sample["uid"], len(results), len(runtime_errors), best_tgt_path)
    if runtime_errors:
        reason = " / ".join(runtime_errors)
        sample_result["error"] = reason
        return sample_result, False, reason
    return sample_result, True, ""


# 手动示例会实际调用模型；CLI 仍由 main() 提供给 scripts/run_one_sample.sh。
def test_full() -> None:
    """运行完整版示例，记录含出题和全部候选评估的总耗时。"""
    sample = {
        "uid": "pico_sft_229964_v0",
        "instruction": "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration.",
        "src_path": "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg",
        "tgt_paths": [
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen1.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen2.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen3.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen4.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen5.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen6.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen7.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen8.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen9.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen10.png",
        ],
    }
    started = time.perf_counter()
    try:
        result, passed, reason = run_one_sample(
            mode="full",
            sample=sample,
            auxiliary_root=Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample/pico_sft_229964_v0"),
            question_engine="gemini-3.8-flash",
            question_review_engine="gemini-4-argon",
            judge_engine="gemini-3.8-flash",
            answer_review_engine="gemini-4-argon",
            max_question_revisions=3,
            max_answer_revisions=3,
            Q_threshold=5.0,
            C_threshold=6.0,
            photo_format="jpeg",
            jpeg_quality=90,
        )
    finally:
        elapsed_seconds = time.perf_counter() - started
        logging.info("test_full 总耗时：%.2f 秒（%.2f 分钟）",
                     elapsed_seconds, elapsed_seconds / 60)
    if result is not None:
        result["elapsed_seconds"] = elapsed_seconds

    if not passed:
        logging.error("评估失败：%s", reason)
    Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample/pico_sft_229964_v0/result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def test_simple() -> None:
    """运行极简版示例，记录含出题和全部候选评估的总耗时。"""
    sample = {
        "uid": "pico_sft_229964_v0",
        "instruction": "Modify the man's current neutral facial expression to a subtle, appreciative smile, subtly crinkling the corners of his eyes and gently lifting the corners of his mouth, ensuring the new expression naturally integrates with the existing overhead lighting and maintains realistic skin textures and coloration.",
        "src_path": "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg",
        "tgt_paths": [
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen1.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen2.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen3.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen4.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen5.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen6.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen7.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen8.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen9.png",
            "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen10.png",
        ],
    }
    started = time.perf_counter()
    try:
        result, passed, reason = run_one_sample(
            mode="simple",
            sample=sample,
            auxiliary_root=Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample_simple/pico_sft_229964_v0"),
            question_engine="gemini-3.8-flash",
            question_review_engine="gemini-4-argon",
            judge_engine="gemini-3.8-flash",
            answer_review_engine="gemini-4-argon",
            max_question_revisions=3,
            max_answer_revisions=3,
            Q_threshold=5.0,
            C_threshold=6.0,
            photo_format="jpeg",
            jpeg_quality=90,
        )
    finally:
        elapsed_seconds = time.perf_counter() - started
        logging.info("test_simple 总耗时：%.2f 秒（%.2f 分钟）",
                     elapsed_seconds, elapsed_seconds / 60)
    if result is not None:
        result["elapsed_seconds"] = elapsed_seconds

    if not passed:
        logging.error("评估失败：%s", reason)
    Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample_simple/pico_sft_229964_v0/result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def test_incremental() -> None:
    """从首次结果继续评估新增候选；手动示例会调用模型，不自动运行 test_full()。"""
    existing_result_path = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample/pico_sft_229964_v0/result.json")
    existing = json.loads(existing_result_path.read_text(encoding="utf-8"))
    question_infos = existing.get("question_infos")
    if not question_infos:
        # 旧版 result.json 未单列题目；逐题答案保留了最终题目原文与类型。
        answers = next((entry["results"] for entry in existing["results"]
                        if not entry.get("error") and entry.get("results")), [])
        question_infos = [
            {key: answer[key] for key in ("question_index", "question_subject", "description", "cep_usage")}
            for answer in answers
        ]
    sample = {
        "uid": existing["uid"],
        "instruction": existing["instruction"],
        "src_path": "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/006236fa3fea76e3.jpg",
        "tgt_paths": existing["tgt_paths"] + [
            f"/home/featurize/work/t2i_10_concept_grounded_face_edit/data/generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png/pico_sft_229964_v0/gen{index}.png"
            for index in range(11, 21)
        ],
    }
    result, passed, reason = run_one_sample(
        sample=sample,
        auxiliary_root=Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample_incremental/pico_sft_229964_v0"),
        existing_question_infos=question_infos,
        existing_results=existing["results"],
        question_engine=existing["question_engine"],
        question_review_engine=existing["question_review_engine"],
        judge_engine=existing["judge_engine"],
        answer_review_engine=existing["answer_review_engine"],
        max_question_revisions=existing["max_question_revisions"],
        max_answer_revisions=existing["max_answer_revisions"],
        Q_threshold=existing["Q_threshold"],
        C_threshold=existing["C_threshold"],
        photo_format=existing["photo_format"],
        jpeg_quality=existing["jpeg_quality"],
    )

    if not passed:
        logging.error("评估失败：%s", reason)
    Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/run_one_sample_incremental/pico_sft_229964_v0/result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv=None) -> int:
    """命令行入口：读取 pico 清单，按 uid 筛选后逐样本运行。"""
    if __package__ == "src.orchestrator":
        from data.pico import load_pico_samples
    else:
        from ...data.pico import load_pico_samples

    # 【1. 读取路径、模型及评分配置；保留现有 shell 脚本参数】
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction-json", type=Path, nargs="+", required=True,
                        help="上游 pico JSON/JSONL 清单，处理已有候选图的记录")
    parser.add_argument("--src-root", type=Path, required=True,
                        help="原图根目录")
    parser.add_argument("--tgt-root", type=Path, required=True,
                        help="候选图根目录，包含 sft/preference/multi-turn")
    parser.add_argument("--auxiliary-root", type=Path, required=True,
                        help="按 uid 保存辅助图、结果和交互日志的根目录")
    parser.add_argument("--uid", help="仅运行指定 uid；省略或留空则遍历所有有候选图的样本")
    parser.add_argument("--question-engine", default="gpt-6-luna")
    parser.add_argument("--question-review-engine", default="gpt-6-sol",
                        help="题目内容与类型标注的审查模型")
    parser.add_argument("--max-question-revisions", type=int, default=3,
                        help="题目内容和类型标注各自的最大修改次数；0 表示只审查")
    parser.add_argument("--judge-engine", default="gpt-6-luna", help="答案生成和修改模型")
    parser.add_argument("--mode", choices=("full", "simple"), default="full",
                        help="full: 完整答案与审改；simple: 只生成分数，不审改，保留客户端重试")
    parser.add_argument("--auxiliary-tools", nargs="*", choices=list(AUXILIARY_DESCRIPTIONS),
                        default=None, help="省略使用全部辅助图；只写该选项不跟工具名则禁用辅助图")
    parser.add_argument("--answer-review-engine", default="gpt-6-sol",
                        help="答案审查模型")
    parser.add_argument("--max-answer-revisions", type=int, default=3,
                        help="答案最大修改次数；0 表示只审查")
    parser.add_argument("--Q-threshold", type=float, default=5.0)
    parser.add_argument("--C-threshold", type=float, default=7.0)
    parser.add_argument("--E-threshold", type=float, default=7.0)
    parser.add_argument("--P-threshold", type=float, default=6.0)
    parser.add_argument("--photo-format", choices=("jpeg", "png"), default="jpeg")
    parser.add_argument("--jpeg-quality", type=int, default=90)
    parser.add_argument("--concurrency", type=int, default=1,
                        help="同时运行的样本数；1 为串行，每个样本内部的候选仍依次评分")
    args = parser.parse_args(argv)
    if args.concurrency < 1:
        parser.error("--concurrency 必须至少为 1")

    # 【2. 配置运行日志并读取样本；数据解析由 data.pico 负责】
    auxiliary_root = args.auxiliary_root.expanduser().resolve()
    auxiliary_root.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=LOG_LEVEL,
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(auxiliary_root / "run.log", encoding="utf-8")],
        # 各模块 import src.utils.logging_config 时已建过 handler，这里要覆盖才能写 run.log
        force=True,
    )
    logging.info("读取输入清单；运行日志：%s", auxiliary_root / "run.log")
    src_root = args.src_root.expanduser().resolve()
    tgt_root = args.tgt_root.expanduser().resolve()
    samples = [
        sample
        for path in args.instruction_json
        for sample in load_pico_samples(path.expanduser(), src_root, tgt_root)
        if not args.uid or sample["uid"] == args.uid
    ]
    if not samples:
        raise ValueError("输入清单及 uid 未匹配到有候选图的样本")
    logging.info("待评估 %d 组；题目生成=%s，题目审查=%s，答案生成=%s，答案审查=%s", len(samples),
                 args.question_engine, args.question_review_engine, args.judge_engine, args.answer_review_engine)
    # 【3. 按样本并发；各样本独立出题、记录交互并写入自己的 uid 目录】
    # 同名 uid 会写同一目录，并发时必须拒绝，避免覆盖结果或辅助图。
    if args.concurrency > 1 and len({sample["uid"] for sample in samples}) != len(samples):
        raise ValueError("并发运行要求样本 uid 唯一，请检查输入清单")
    evaluate_sample = partial(
        run_one_sample,
        mode=args.mode,
        auxiliary_tools=args.auxiliary_tools,
        question_engine=args.question_engine,
        judge_engine=args.judge_engine,
        Q_threshold=args.Q_threshold,
        C_threshold=args.C_threshold,
        E_threshold=args.E_threshold,
        P_threshold=args.P_threshold,
        photo_format=args.photo_format,
        jpeg_quality=args.jpeg_quality,
        question_review_engine=args.question_review_engine,
        max_question_revisions=args.max_question_revisions,
        answer_review_engine=args.answer_review_engine,
        max_answer_revisions=args.max_answer_revisions,
    )
    def run_sample(sample):
        sample_dir = auxiliary_root / sample["uid"]
        result, passed, reason = evaluate_sample(sample, auxiliary_root=sample_dir)
        if result is None:
            result = {**sample, "error": reason}
        if not passed:
            logging.error("样本 %s 评估失败：%s", sample["uid"], reason)
        (sample_dir / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    logging.info("样本并发数：%d", args.concurrency)
    if args.concurrency == 1:
        for index, sample in enumerate(samples, start=1):
            logging.info("样本进度 %d/%d：%s", index, len(samples), sample["uid"])
            run_sample(sample)
            logging.info("样本完成 %d/%d：%s", index, len(samples), sample["uid"])
    else:
        with ThreadPoolExecutor(max_workers=args.concurrency, thread_name_prefix="sample") as executor:
            futures = {executor.submit(run_sample, sample): sample["uid"] for sample in samples}
            try:
                for completed, future in enumerate(as_completed(futures), start=1):
                    uid = futures[future]
                    try:
                        future.result()
                    except Exception:
                        logging.exception("样本 %s 运行失败", uid)
                        raise
                    logging.info("样本完成 %d/%d：%s", completed, len(samples), uid)
            except BaseException:
                # 取消尚未开始的任务；正在执行的样本完成收尾和日志保存后再退出。
                for future in futures:
                    future.cancel()
                raise
    return 0


if __name__ == "__main__":
    # test_full()
    try:
        raise SystemExit(main())
    except Exception:
        logging.exception("评估失败，运行已退出")
        raise SystemExit(1)
