"""复用同一偏好规则，返回全体最优与通过现有 Q/C gate 的最优。"""
from .preference import preferred_indices


def select_candidates(ratings: dict[int, tuple]) -> dict[str, list[int]]:
    """输入有效候选的四元组；返回原候选索引列表，空集合返回 []。"""
    qualified = {i: r for i, r in ratings.items()
                 if r[0][0] == 0 and r[1] == 0}
    return {
        "best": preferred_indices(ratings),
        "best_qualified": preferred_indices(qualified),
    }
