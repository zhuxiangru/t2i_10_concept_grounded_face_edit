"""基于逐题评分统一检查 Q/C/E/P，分别选择全体最优与合格最优。"""
from .preference import preferred_indices
from .rubric_aggregator import RubricAggregator


def select_candidates(candidate_results: dict[int, dict | None], *,
                      Q_threshold: float = 6.0, C_threshold: float = 7.0,
                      E_threshold: float = 7.0, P_threshold: float = 7.0
                      ) -> dict[str, list[int]]:
    """输入原索引 → 单候选评估结果（含 results 逐题答案）。

    best 比较全部成功且非空的评分；best_qualified 要求 Q/C/E/P
    逐题门槛全部通过。缺少 E/P 题目不合格。返回原索引并保留平局。
    不接受只有均分的旧 rating 四元组：它无法判断 E/P 的逐题门槛。
    单候选特殊门槛由 run_one_sample 决定并传入，本函数不隐式覆盖参数。
    """
    aggregator = RubricAggregator(Q_threshold, C_threshold, E_threshold, P_threshold)
    ratings, qualified = {}, {}
    for index, entry in candidate_results.items():
        if entry is None:
            continue
        if not isinstance(entry, dict):
            raise TypeError("select_candidates requires candidate result dicts with atomic results, not rating tuples")
        if entry.get("error") or not entry.get("results"):
            continue
        answers = entry["results"]
        rating = aggregator.rating(answers)
        ratings[index] = rating
        layers = aggregator.cep_aggregate(answers)
        if all(layers[key]["qualified"] for key in ("Q", "C", "E", "P")):
            qualified[index] = rating
    return {
        "best": preferred_indices(ratings),
        "best_qualified": preferred_indices(qualified),
    }
