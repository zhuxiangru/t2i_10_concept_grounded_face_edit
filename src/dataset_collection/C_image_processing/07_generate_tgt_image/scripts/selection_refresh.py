"""从已有逐题答案重算选择；不生成图片，不调用模型。"""
from __future__ import annotations

DEFAULT_THRESHOLDS = {"Q_threshold": 5.0, "C_threshold": 6.0,
                      "E_threshold": 6.0, "P_threshold": 6.0}


def selection_is_current(info, thresholds):
    from rubric_learning_v10.src.orchestrator.preference import SELECTION_VERSION
    config = info.get("evaluation_config") or {}
    return (info.get("selection_version") == SELECTION_VERSION
            and all(config.get(key) == value for key, value in thresholds.items()))


def refresh_record(record, thresholds=None):
    """原地重算聚合/选择和对应状态；排序使用逐题答案计算的 rating，不读保存的 score。"""
    from rubric_learning_v10.src.orchestrator.dataset_selector import select_candidates
    from rubric_learning_v10.src.orchestrator.preference import SELECTION_VERSION
    from rubric_learning_v10.src.orchestrator.rubric_aggregator import RubricAggregator

    info = record.get("select_edited_image_info")
    if not isinstance(info, dict) or not info.get("results"):
        return False
    thresholds = dict(thresholds or DEFAULT_THRESHOLDS)
    aggregator = RubricAggregator(**thresholds)
    entries = info["results"]
    by_path = {}
    for candidate in (record.get("target_image_info") or {}).get("candidates", []):
        if isinstance(candidate, dict) and candidate.get("image_path"):
            by_path[candidate["image_path"]] = candidate
    for candidate in info.get("judged_candidates") or []:
        if isinstance(candidate, dict) and candidate.get("image_path"):
            by_path.setdefault(candidate["image_path"], candidate)
    judged = []
    incomplete = False
    paths = []
    for index, entry in enumerate(entries):
        path = (entry.get("image_paths") or {}).get("target")
        if not path and index < len(info.get("tgt_paths") or []):
            path = info["tgt_paths"][index]
        paths.append(path)
        if not entry.get("error") and entry.get("results"):
            entry["score"] = aggregator.score(aggregator.cep_aggregate(entry["results"]))
            try:
                entry["rating"] = list(aggregator.rating(entry["results"]))
            except ValueError:
                entry["rating"] = None
                incomplete = True
        else:
            incomplete = True
        identity = by_path.get(path, {})
        candidate = {"image_id": identity.get("image_id", str(index)),
                     "image_path": path, "candidate_index": index,
                     "score": entry.get("score")}
        if entry.get("error"):
            candidate["error"] = entry["error"]
        judged.append(candidate)
    selection = select_candidates(dict(enumerate(entries)), **thresholds)
    winner = next(iter(selection["best_qualified"]), None)
    if winner is not None and not paths[winner]:
        raise ValueError(f"{record.get('uid')}: qualified candidate {winner} has no target path")
    info.update(selection)
    info.update(thresholds)
    info["evaluation_config"] = {**(info.get("evaluation_config") or {}), **thresholds}
    info["selection_version"] = SELECTION_VERSION
    info["judged_candidates"] = judged
    info["best_tgt_index"] = winner
    info["best_tgt_path"] = paths[winner] if winner is not None else None
    info["selected"] = dict(judged[winner]) if winner is not None else None
    # 选择重算不能证明旧 API/生成错误已经解决。
    if info.get("status") == "error" or info.get("error") or incomplete:
        info["status"] = "error"
    else:
        info["status"] = "accepted" if winner is not None else "exhausted"
    loop = record.get("loop_edited_image_info")
    if isinstance(loop, dict) and loop.get("final_status") in ("accepted", "exhausted"):
        if info["status"] == "error":
            loop["final_status"] = "error"
        else:
            loop["final_status"] = info["status"]
    drop = record.get("pipeline_drop") or {}
    if winner is not None and drop.get("reason") == "no_qualified_target_after_max_images":
        record.pop("pipeline_drop", None)
    return True
