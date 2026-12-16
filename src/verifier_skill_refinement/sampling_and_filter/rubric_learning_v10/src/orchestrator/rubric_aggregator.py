"""将上游已校验的原子题答案分数汇总为 Q/C/E/P。"""
from typing import Dict, List, Optional


class RubricAggregator:
    """只按分数和 cep_usage 聚合，不重新审查题目或答案。"""

    def __init__(self, Q_threshold: float = 5.0, C_threshold: float = 6.0,
                 E_threshold: float = 6.0, P_threshold: float = 6.0) -> None:
        """Q 阈值用于全部题目，C 阈值仅用于 correctness=True 的题目。"""
        self.Q_threshold = Q_threshold
        self.C_threshold = C_threshold
        self.E_threshold = E_threshold
        self.P_threshold = P_threshold

    def rating(self, atomic_question_results: List[Dict]) -> tuple:
        """返回 (最大缺口, 未达标题数, E均分, P均分)。

        同题多标签只计一个未达标题；E/P 均分为 0～1。
        缺少的 E/P 维度返回 None；仅对实际题目计算缺口。
        """
        if not atomic_question_results:
            raise ValueError("cannot rate empty atomic answers")
        e = self._aggregate_usage(atomic_question_results, "edit_visual_quality")
        p = self._aggregate_usage(atomic_question_results, "preserve_quality")
        gap = 0.0
        deficient_questions = 0
        for row in atomic_question_results:
            required = [self.Q_threshold]
            for usage, threshold in (("correctness", self.C_threshold),
                                     ("edit_visual_quality", self.E_threshold),
                                     ("preserve_quality", self.P_threshold)):
                if row["cep_usage"][usage]:
                    required.append(threshold)
            deficit = max(required) - row["quality_score"]
            if deficit > 0:
                deficient_questions += 1
                gap = max(gap, deficit)
        return gap, deficient_questions, e, p

    def cep_aggregate(self, atomic_question_results: List[Dict]) -> Dict:
        """Q/C 判定 → E/P 聚合，返回各层结果。

        输入为 generate_answers() 返回的答案列表；这里只读取 quality_score 和 cep_usage。
        输入示例（省略聚合不使用的题目、定位和理由字段）：
        [{"question_index": 1, "quality_score": 8,
          "cep_usage": {"correctness": True, "edit_visual_quality": True,
                        "preserve_quality": False}}]
        对应默认阈值的输出：
        {"Q": {"qualified": True, "threshold": 6.0},
         "C": {"qualified": True, "threshold": 7.0},
         "E": {"score": 0.8}, "P": {"score": None}}

        答案 review 的 passed 表示审查是否通过，与这里 Q/C 的分数判定不同。
        本模块不接收 passed，也不据此修改答案分数。
        """
        if not atomic_question_results:
            return {
                "Q": {"qualified": False, "threshold": self.Q_threshold},
                "C": {"qualified": False, "threshold": self.C_threshold},
                "E": {"score": None},
                "P": {"score": None},
            }

        return {
            # 【1. Q/C 判定】Q 检查全部题目，C 只检查 correctness=True 的题目。
            "Q": {
                "qualified": all(
                    question["quality_score"] >= self.Q_threshold
                    for question in atomic_question_results
                ),
                "threshold": self.Q_threshold,
            },
            "C": {
                "applicable": any(row["cep_usage"]["correctness"] for row in atomic_question_results),
                "qualified": all(
                    question["quality_score"] >= self.C_threshold
                    for question in atomic_question_results
                    if question["cep_usage"]["correctness"]
                ),
                "threshold": self.C_threshold,
            },
            # 【2. E/P 聚合】各自按对应标记选题，取平均分后除以 10。
            "E": {"score": self._aggregate_usage(atomic_question_results, "edit_visual_quality"),
                  "applicable": any(row["cep_usage"]["edit_visual_quality"] for row in atomic_question_results),
                  "qualified": self._passes_usage(atomic_question_results, "edit_visual_quality", self.E_threshold)},
            "P": {"score": self._aggregate_usage(atomic_question_results, "preserve_quality"),
                  "applicable": any(row["cep_usage"]["preserve_quality"] for row in atomic_question_results),
                  "qualified": self._passes_usage(atomic_question_results, "preserve_quality", self.P_threshold)},
        }

    @staticmethod
    def score(cep: Dict) -> Dict[str, bool | float | None]:
        """生成 Q/C/E/P 汇总供报告或兼容展示；候选排序使用 rating()，不读取此汇总。"""
        return {
            "Q": cep["Q"]["qualified"],
            "C": cep["C"]["qualified"],
            "E": cep["E"]["score"],
            "P": cep["P"]["score"],
        }

    @staticmethod
    def _aggregate_usage(atomic_question_results: List[Dict], usage: str) -> Optional[float]:
        """每道选中题目等权参与平均；没有对应题目时返回 None。"""
        scores = [
            question["quality_score"]
            for question in atomic_question_results
            if question["cep_usage"][usage]
        ]
        return sum(scores) / len(scores) / 10.0 if scores else None

    @staticmethod
    def _passes_usage(rows, usage, threshold):
        scores = [row["quality_score"] for row in rows if row["cep_usage"][usage]]
        return all(score >= threshold for score in scores) if scores else None


# 固定输入的手动示例：不读取历史结果，也不调用模型。
def test() -> None:
    import json
    from pathlib import Path

    Q_threshold = 5.0
    C_threshold = 6.0
    # 只列出聚合所需字段；完整的答案列表可直接作为输入。
    atomic_question_results = [
        {
            "question_index": 1,
            "quality_score": 8.0,
            "cep_usage": {"correctness": True, "edit_visual_quality": True, "preserve_quality": False},
        },
        {
            "question_index": 2,
            "quality_score": 6.5,
            "cep_usage": {"correctness": False, "edit_visual_quality": True, "preserve_quality": False},
        },
        {
            "question_index": 3,
            "quality_score": 9.0,
            "cep_usage": {"correctness": True, "edit_visual_quality": False, "preserve_quality": True},
        },
    ]

    aggregator = RubricAggregator(Q_threshold, C_threshold)
    aggregated = aggregator.cep_aggregate(atomic_question_results)
    score = aggregator.score(aggregated)
    # 本例 Q/C 均通过，E=(8+6.5)/2/10=0.725，P=9/10=0.9。
    
    output_dir = Path("/home/featurize/work/t2i_10_concept_grounded_face_edit/src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/outputs/manual/rubric_aggregator")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "result.json"
    output.write_text(json.dumps({
        "atomic_question_results": atomic_question_results,
        "Q_threshold": Q_threshold,
        "C_threshold": C_threshold,
        "aggregated": aggregated,
        "score": score,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(score, ensure_ascii=False, indent=2))
    print(f"输入、阈值及聚合结果已保存：{output}")


if __name__ == "__main__":
    test()
