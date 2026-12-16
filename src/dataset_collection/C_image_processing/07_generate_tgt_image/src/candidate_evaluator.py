# encoding=utf-8
"""判定候选图并选择最佳图，返回 select_edited_image_info。

评分和选择交给 run_one_sample。
已有题目和候选结果一并传入，只评估没有结果的候选；本类不生成题目。
"""
import logging
import json
import os
import threading
from pathlib import Path
import hashlib
import copy

def run_one_sample(**kwargs):
    # 仅真正回答时加载模型依赖；该入口始终传入已保存的非空题目。
    from rubric_learning_v10.src.orchestrator.run_one_sample import run_one_sample as evaluate
    return evaluate(**kwargs)


log = logging.getLogger(__name__)


def select_existing_results(info, candidates, thresholds):
    """Delegate selection of complete saved answers to v10; never call a model.

    Candidate identities follow the saved result order. Raw answers and evaluation
    provenance remain unchanged; selection_thresholds records the current policy.
    select_candidates recomputes rating from atomic answers; saved score summaries do not
    affect best or best_qualified.
    Incomplete evaluations retain the ordinary error/retry path.
    """
    from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates

    from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator

    # 输出只构造已确认的字段；历史评分来源先逐图保留，再去掉旧字段名。
    source = copy.deepcopy(info or {})
    selected_info = {key: source[key] for key in
                     ("results", "status", "error") if key in source}
    entries = selected_info.get("results") or []
    config_fields = ("judge_engine", "answer_review_engine", "max_answer_revisions",
                     "mode", "photo_format", "jpeg_quality", "auxiliary_tools")
    aggregator = RubricAggregator(**thresholds)
    identities = {str(Path(c["image_path"])): c for c in candidates}
    for candidate in source.get("judged_candidates") or []:
        if isinstance(candidate, dict) and candidate.get("image_path"):
            identities.setdefault(str(Path(candidate["image_path"])), candidate)
    judged = []
    complete = bool(entries)
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            complete = False
            continue
        config = (entry.get("evaluation_config") or entry.get("candidate_model_config")
                  or entry.get("recheck_config") or {})
        # 外层配置可能是混合批次，不能据此给没有来源的图片猜填模型。
        entry["evaluation_config"] = {key: copy.deepcopy(config[key])
                                      for key in config_fields if key in config}
        for key in ("candidate_model_config", "recheck_config", "gpt-6-sol-verified",
                    "recheck_image_path", "recheck_interactions", "interactions"):
            entry.pop(key, None)
        path = (entry.get("image_paths") or {}).get("target")
        if not path:
            complete = False
            continue
        identity = identities.get(str(Path(path)), {"image_path": path})
        candidate = {key: identity[key] for key in
                     ("image_id", "image_path", "generation_model") if key in identity}
        candidate["candidate_index"] = index
        if entry.get("error") or not entry.get("results"):
            complete = False
            candidate["score"] = None
            if entry.get("error"):
                candidate["error"] = entry["error"]
        else:
            entry["score"] = aggregator.score(aggregator.cep_aggregate(entry["results"]))
            entry["rating"] = aggregator.rating(entry["results"])
            candidate["score"] = copy.deepcopy(entry["score"])
        judged.append(candidate)
    covered = {str(Path(c["image_path"])) for c in judged}
    complete = complete and all(str(Path(c["image_path"])) in covered for c in candidates)
    # select自己跳过失败评分；不完整时保留可计算结果，但状态必须是error。
    selection = select_candidates({i: e for i, e in enumerate(entries)
                                   if isinstance(e, dict) and e.get("results")}, **thresholds)
    winner = next(iter(selection["best_qualified"]), None)
    selected_info.update(selection)
    selected_info["selection_thresholds"] = dict(thresholds)
    selected_info["judged_candidates"] = judged
    selected_info["selected"] = next((copy.deepcopy(c) for c in judged
                                      if c["candidate_index"] == winner), None)
    if not complete or source.get("status") == "error" or source.get("error"):
        selected_info["status"] = "error"
    else:
        selected_info["status"] = "accepted" if winner is not None else "exhausted"
    return selected_info, complete


class CandidateCheckpoint:
    """逐候选保存评分的恢复文件；正式输出仍保持每个 uid 一行。

    一行 checkpoint 对应一张候选，包含 uid、候选路径、评分配置指纹和评分结果。
    这样一个样本评到一半时，重跑可跳过已完成的候选，只重试缺失项。
    """

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.entries = {}
        if self.path.exists():
            with self.path.open("rb") as stream:
                while True:
                    offset = stream.tell()
                    line = stream.readline()
                    if not line:
                        break
                    try:
                        row = json.loads(line)
                    except (json.JSONDecodeError, TypeError):
                        continue
                    # 崩溃可能留下最后一行不完整的数据；忽略坏行即可，其余成功行仍可恢复。
                    if row.get("uid") and row.get("image_path") and row.get("evaluation_key"):
                        key = (row["uid"], row["evaluation_key"], str(Path(row["image_path"])))
                        # 同一个候选若重复写入，以文件中最后一条为准。
                        self.entries[key] = offset

    def get(self, uid, evaluation_key, image_path):
        # 三部分都要匹配：uid 防止跨样本串用；配置指纹防止题目/评分模型变化后误用旧分；路径区分同样本候选。
        with self.lock:
            offset = self.entries.get((uid, evaluation_key, str(Path(image_path))))
            if offset is None:
                return None
            with self.path.open("rb") as stream:
                stream.seek(offset)
                return json.loads(stream.readline())

    def record(self, uid, evaluation_key, candidate, result, interactions=None):
        row = {
            "uid": uid,
            "evaluation_key": evaluation_key,
            "image_id": candidate["image_id"],
            "image_path": str(Path(candidate["image_path"])),
            "result": result,
        }
        key = (uid, evaluation_key, row["image_path"])
        with self.lock:
            # 先追加，再 flush + fsync；只有磁盘确认写完后，调用方才继续评下一张。
            with self.path.open("ab") as stream:
                offset = stream.tell()
                if offset:
                    with self.path.open("rb") as source:
                        source.seek(-1, os.SEEK_END)
                        if source.read(1) != b"\n":
                            stream.write(b"\n")
                            offset += 1
                stream.write((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            self.entries[key] = offset

    def remove_uids(self, uids):
        """清理正式输出已保存的 uid；未被调用的 uid 仍留在恢复文件中。

        主流程会在对应 uid 的最终记录追加到正式 JSONL 并 fsync 后才调用本方法。
        用临时文件替换而非直接截断，避免清理过程中再次中断而损坏剩余 checkpoint。
        """
        uids = set(uids)
        if not uids or not self.path.exists():
            return
        with self.lock:
            temporary = self.path.with_name(self.path.name + ".tmp")
            # checkpoint 可能有数 GB；逐行复制，不能再在内存中积累整份序列化副本。
            new_entries = {}
            with self.path.open("rb") as stream, temporary.open("wb") as target:
                for line in stream:
                    try:
                        row = json.loads(line)
                    except (json.JSONDecodeError, TypeError):
                        continue
                    if row.get("uid") not in uids:
                        offset = target.tell()
                        target.write(line if line.endswith(b"\n") else line + b"\n")
                        if row.get("uid") and row.get("image_path") and row.get("evaluation_key"):
                            key = (row["uid"], row["evaluation_key"], str(Path(row["image_path"])))
                            new_entries[key] = offset
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, self.path)
            self.entries = new_entries


def _candidate_evaluation_key(uid, instruction, src_path, questions, config):
    # 题目和评分配置决定评分身份；筛选阈值只影响 v10 的选择，不影响原始评分。
    payload = json.dumps({
        "uid": uid,
        "instruction": instruction,
        "src_path": str(Path(src_path)),
        "question_infos": questions,
        "config": {k: v for k, v in config.items() if k not in
                   ("Q_threshold", "C_threshold", "E_threshold", "P_threshold")},
    }, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _results_by_path(results, candidates):
    # 正式 JSONL 中的完整评分也优先复用；按目标图片路径匹配，不依赖候选顺序。
    by_path = {}
    for index, entry in enumerate(results or []):
        path = (entry.get("image_paths") or {}).get("target")
        if not path and index < len(candidates):
            path = candidates[index]["image_path"]
        if path and not entry.get("error"):
            by_path[str(Path(path))] = entry
    return by_path

# ---------------------------------------------------------------------------
# 输入提取
# ---------------------------------------------------------------------------

def extract_candidates(rec):
    """取 02 写的候选图列表，保留原顺序和身份。

    缺少候选时返回空列表；异常元素保留，在组织评估输入时报错，不能静默丢图。
    """
    target_image_info = rec.get("target_image_info")
    if target_image_info is None:
        return []
    if not isinstance(target_image_info, dict):
        return [target_image_info]

    candidates = target_image_info.get("candidates")
    if candidates is None:
        return []
    return [{key: c[key] for key in ("image_id", "image_path", "generation_model") if key in c}
            if isinstance(c, dict) else c for c in candidates]


def extract_instruction(rec):
    """提取指令字段：从 forward_info.summary.instruction 提取"""
    forward_info = rec.get("forward_info", {})
    summary = forward_info.get("summary", {})
    instruction = summary.get("instruction")

    if instruction and str(instruction).strip():
        return instruction

    return None


# ---------------------------------------------------------------------------
# 判定逻辑
# ---------------------------------------------------------------------------

class SelectJudge:
    """判定当前候选图，复用已有结果，由评估流程选择最佳图。"""

    def __init__(self, args):
        self.lock = threading.Lock()
        self.n_judge_calls = 0
        self.counts = {}

        self.config = {
            "question_engine": getattr(args, "question_engine", None),
            "question_review_engine": getattr(args, "question_review_engine", None),
            "judge_engine": args.judge_engine,
            "answer_review_engine": args.answer_review_engine,
            "max_question_revisions": getattr(args, "max_question_revisions", 3),
            "max_answer_revisions": args.max_answer_revisions,
            "Q_threshold": args.Q_threshold,
            "C_threshold": args.C_threshold,
            "E_threshold": args.E_threshold,
            "P_threshold": args.P_threshold,
            "photo_format": args.photo_format,
            "jpeg_quality": args.jpeg_quality,
            # 03/04 选图固定使用六张辅助图，不依赖第三方评估接口的默认值。
            "auxiliary_tools": [
                "chroma_change", "overlay_brightness", "canny_overlay",
                "overlay_color", "diff_heatmap", "canny_black",
            ],
        }

        self.auxiliary_root = Path(args.auxiliary_root)

    def increment_counter(self, key):
        with self.lock:
            self.counts[key] = self.counts.get(key, 0) + 1

    def judge_and_select(self, uid, src_image_path, instruction, candidates, previous_info=None,
                         checkpoint=None, *, question_generation_info):
        """评估候选图并选出合格目标图，供 07/03 main 写入 select_edited_image_info。

        参数：uid 为记录 ID，src_image_path 为原图路径，instruction 为正向指令，
        candidates 为候选图列表，previous_info 为历史评估结果。
        question_generation_info 独立传入顶层出题记录，仅运行时使用，不写入选择结果。
        checkpoint 为 CandidateCheckpoint 时启用逐张评分、逐张落盘；为 None 时沿用原先的一次性整批评估。
        返回：(select_edited_image_info, passed, reason)；passed 表示评估流程完成，
        正常评完但没有合格候选时也为 True。

        select_edited_image_info 包含 selection_thresholds、status
        （accepted/exhausted/error）、selected（最佳候选或 None）、judged_candidates
        （候选身份和 score 汇总）、results、best、best_qualified；失败时含 error。
        复用已审查题目和历史结果；选图只依据逐题答案计算 rating，不读取已保存的 score；本步骤不生成题目。
        """
        select_edited_image_info = {
            "status": "error",
            "selected": None,
            "judged_candidates": [],
            "results": [],
        }
        previous = dict(previous_info or {})
        question_info = question_generation_info
        if not isinstance(question_info, dict):
            question_info = {}
        question_infos = question_info.get("question_infos")
        previous_questions = previous.get("question_infos")
        if previous_questions is None:
            # 精简输出不再重复保存题目；从已保存的逐题结果核对题目定义。
            fields = ("question_index", "question_subject", "description", "cep_usage")
            expected = [{key: q.get(key) for key in fields} for q in (question_infos or [])]
            saved_answers = [entry.get("results") for entry in previous.get("results", [])
                             if isinstance(entry, dict) and entry.get("results")]
            matching = all([{key: q.get(key) for key in fields} for q in answers] == expected
                           for answers in saved_answers)
            previous_questions = question_infos if matching else []
        if (
            previous_questions != question_infos
            or previous.get("instruction", instruction) != instruction
            or previous.get("src_path", str(Path(src_image_path))) != str(Path(src_image_path))
        ):
            previous = {}
        previous.update(
            instruction=question_info.get("instruction", instruction),
            src_path=question_info.get("src_path", str(Path(src_image_path))),
            question_infos=question_infos,
            question_review=question_info.get("question_review"),
            question_config=question_info.get("question_config"),
        )

        # 1. 组织当前输入，读取上一轮输出记录中的题目和候选结果
        sample = {
            "uid": uid,
            "instruction": instruction,
            "src_path": str(Path(src_image_path)),
            "tgt_paths": [
                str(Path(candidate["image_path"]))
                for candidate in candidates
            ],
        }
        thresholds = {key: self.config[key] for key in
                      ("Q_threshold", "C_threshold", "E_threshold", "P_threshold")}
        select_edited_image_info, _ = select_existing_results(previous, candidates, thresholds)

        questions = previous.get("question_infos")
        review = previous.get("question_review") or {}
        if (not isinstance(questions, list) or not questions
                or review.get("passed") is False
                or previous.get("instruction", instruction) != instruction
                or previous.get("src_path", sample["src_path"]) != sample["src_path"]):
            reason = "缺少匹配且审查通过的题目，请先运行 01_generate_questions"
            select_edited_image_info["status"] = "error"
            select_edited_image_info["error"] = reason
            self.increment_counter("error")
            return select_edited_image_info, False, reason
        # 辅助图按样本 uid 和候选名保存，输出保留评分，不保存对话。
        sample_dir = self.auxiliary_root / uid

        # 评分配置参与 checkpoint key；筛选阈值只用于 v10 选择，不影响评分缓存身份。
        config = {**self.config, **(previous.get("question_config") or {})}
        if "question_generate_engine" in config:
            config["question_engine"] = config.pop("question_generate_engine")
        reusable_results = select_edited_image_info.get("results")
        if isinstance(reusable_results, list):
            # 上游评估器会复用已有结果，包括失败项；这里仅传成功结果，确保失败项可以重试。
            reusable_results = [entry for entry in reusable_results if not entry.get("error")]
        if checkpoint is None:
            # 兼容不需要逐候选断点的旧调用：一次性把所有候选交给评分和选择流程。
            with self.lock:
                self.n_judge_calls += 1
            result, passed, reason = run_one_sample(
                sample=sample,
                auxiliary_root=sample_dir,
                existing_question_infos=previous.get("question_infos"),
                existing_results=reusable_results,
                **config,
            )
            known_paths = {str(Path(e["image_paths"]["target"])) for e in reusable_results or []}
            for entry in (result or {}).get("results") or []:
                path = (entry.get("image_paths") or {}).get("target")
                if path and str(Path(path)) not in known_paths:
                    entry["evaluation_config"] = {
                        key: copy.deepcopy(config[key]) for key in
                        ("judge_engine", "answer_review_engine", "max_answer_revisions",
                         "photo_format", "jpeg_quality", "auxiliary_tools") if key in config}
                    entry["evaluation_config"]["mode"] = entry.get("mode", "full")
            checkpoint_interactions = []
        else:
            # 07/03、07/04 的正式入口都会传入 checkpoint：先逐张评估并持久化，再统一计算最佳图。
            result, passed, reason, checkpoint_interactions = self._run_checkpointed(
                uid=uid,
                sample=sample,
                candidates=candidates,
                auxiliary_root=sample_dir,
                question_infos=previous.get("question_infos"),
                reusable_results=reusable_results,
                config=config,
                checkpoint=checkpoint,
            )
        # 保留运行时交互收集；输出结构不包含对话，日志仅记录数量。
        interactions = checkpoint_interactions + ((result or {}).get("interactions") or [])
        log.debug("%s 本次评估收集 %d 条交互（不持久化内容）", uid, len(interactions))
        # 评分结果随本轮记录写入 JSONL，下次直接读取。
        if result is None:
            select_edited_image_info["status"] = "error"
            select_edited_image_info["error"] = reason
            self.increment_counter("error")
            return select_edited_image_info, False, reason
        # v10返回的运行时输入和对话不进入持久化结构。
        result = dict(result, status="accepted" if passed else "error")
        if not passed:
            result["error"] = reason
        select_edited_image_info, complete = select_existing_results(result, candidates, thresholds)
        if passed and not candidates:
            select_edited_image_info["status"] = "exhausted"
        status = select_edited_image_info["status"]
        log.info("%s %s，候选 %d 张", uid, status, len(select_edited_image_info["judged_candidates"]))
        self.increment_counter(select_edited_image_info["status"])
        return select_edited_image_info, passed, reason

    def _run_checkpointed(self, uid, sample, candidates, auxiliary_root, question_infos,
                          reusable_results, config, checkpoint):
        """逐张补齐评估结果，之后只做一次离线汇总选择。

        重要顺序：读取已有结果 → 评一张缺失候选 → 立即 fsync checkpoint → 继续下一张。
        中间任何时候退出，已经完成的候选都可从 checkpoint 恢复。
        """
        # 同一组 uid/题目/评估配置共用一个 key；旧配置留下的行可以存在文件中，但不会被读到。
        evaluation_key = _candidate_evaluation_key(
            uid, sample["instruction"], sample["src_path"], question_infos, config)
        result_by_path = _results_by_path(reusable_results, candidates)
        checkpoint_interactions = []
        ordered_results = []
        errors = []

        for candidate_index, candidate in enumerate(candidates):
            image_path = str(Path(candidate["image_path"]))
            # 第一优先级是正式 JSONL 已保存的成功分数，其次是上次运行写入的逐候选 checkpoint。
            # 两处都没有时才真正调用视觉评分。
            entry = result_by_path.get(image_path)
            checkpoint_row = None
            if entry is None:
                checkpoint_row = checkpoint.get(uid, evaluation_key, image_path)
                # 路径相同但 image_id 不同可能代表候选身份发生变化；不复用这种不一致记录。
                if checkpoint_row and checkpoint_row.get("image_id") == candidate["image_id"]:
                    entry = checkpoint_row.get("result")

            if entry is None:
                # 每次调用只传一张目标图。单图辅助图目录独立，避免每次只评一张时都写到 00_*。
                one_image_sample = dict(sample)
                one_image_sample["tgt_paths"] = [image_path]
                try:
                    with self.lock:
                        self.n_judge_calls += 1
                    one_result, one_passed, one_reason = run_one_sample(
                        sample=one_image_sample,
                        auxiliary_root=auxiliary_root / "candidate_{:04d}".format(candidate_index),
                        existing_question_infos=question_infos,
                        existing_results=None,
                        **config,
                    )
                    # 交互继续在内存中收集供调试，不写入结果或checkpoint文件。
                    checkpoint_interactions.extend((one_result or {}).get("interactions") or [])
                    one_entries = (one_result or {}).get("results") or []
                    entry = one_entries[0] if one_entries else None
                    if entry is not None:
                        entry["evaluation_config"] = {
                            key: copy.deepcopy(config[key]) for key in
                            ("judge_engine", "answer_review_engine", "max_answer_revisions",
                             "photo_format", "jpeg_quality", "auxiliary_tools") if key in config}
                        entry["evaluation_config"]["mode"] = entry.get("mode", "full")
                    if not one_passed or entry is None or entry.get("error"):
                        # 失败项不写成功 checkpoint；下次运行会重试它，但其他成功候选仍可复用。
                        reason = one_reason or (entry or {}).get("error") or "候选评估未完成"
                        errors.append("{}: {}".format(candidate["image_id"], reason))
                        if entry is None:
                            entry = {
                                "image_paths": {"target": image_path},
                                "results": [], "score": None, "error": reason,
                            }
                        elif not entry.get("error"):
                            entry = dict(entry, error=reason)
                    else:
                        # 逐张持久化评分，不保存模型对话。
                        checkpoint.record(uid, evaluation_key, candidate, entry)
                except Exception as exc:
                    # 单候选异常也转成该候选的失败条目；保留本轮已成功 checkpoint 并继续尝试其他图。
                    reason = str(exc)
                    errors.append("{}: {}".format(candidate["image_id"], reason))
                    entry = {
                        "image_paths": {"target": image_path},
                        "results": [], "score": None, "error": reason,
                    }
            ordered_results.append(entry)

        if errors:
            # 不能把“有候选没评完”报告成正常 exhausted；让 03/04 标记 error 并在续跑时重试失败图。
            return ({
                "question_infos": question_infos,
                "question_review": None,
                "results": ordered_results,
                "interactions": [],
                "best_qualified": [],
            }, False, " / ".join(errors), checkpoint_interactions)

        # 到这里每张候选都有成功评分。整批调用只负责按全部评分计算 best/best_qualified；
        # existing_results 命中每张图，评估器不会再次请求模型。
        with self.lock:
            self.n_judge_calls += 1
        result, passed, reason = run_one_sample(
            sample=sample,
            auxiliary_root=auxiliary_root,
            existing_question_infos=question_infos,
            existing_results=ordered_results,
            **config,
        )
        return result, passed, reason, checkpoint_interactions


