"""共用分层偏好：Q 缺口 → C 缺口 → 现有 E 容差 → P。

E 使用组内范围，因此比较必须针对一个候选集合，不能伪装成独立的
两两比较器。返回并列最优的原索引，顺序不表示质量差异。
"""
import numpy as np


def compute_epsilon_E(E_scores: list[float]) -> float:
    """保留现有 E 四分位距容差，限制在 [0.02, 0.1]。"""
    q1, q3 = np.percentile(E_scores, [25, 75])
    return max(0.02, min(float(q3 - q1), 0.1))


def preferred_indices(ratings: dict[int, tuple]) -> list[int]:
    """按层选优；有 Q 缺口时只比较最大缺口和总缺口。"""
    if not ratings:
        return []
    best_q = min(tuple(r[0]) for r in ratings.values())
    candidates = {i: r for i, r in ratings.items() if tuple(r[0]) == best_q}
    if best_q[0] > 0:
        return list(candidates)

    best_c = min(r[1] for r in candidates.values())
    candidates = {i: r for i, r in candidates.items() if r[1] == best_c}
    e_scores = [r[2] for r in candidates.values() if r[2] is not None]
    if e_scores:
        threshold = max(e_scores) - compute_epsilon_E(e_scores)
        candidates = {i: r for i, r in candidates.items()
                      if r[2] is not None and r[2] >= threshold}
    # 与旧筛选一致：无 P 题目时按 0 处理；保留全部平局。
    best_p = max(r[3] or 0 for r in candidates.values())
    return [i for i, r in candidates.items() if (r[3] or 0) == best_p]
