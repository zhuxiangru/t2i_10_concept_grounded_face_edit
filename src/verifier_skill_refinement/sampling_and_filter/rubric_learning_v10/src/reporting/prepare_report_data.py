"""Select one candidate from a saved sample for HTML display."""


def sample_candidate_for_report(sample: dict, candidate_index: int = 0) -> dict:
    # 单独的答案生成结果没有候选层级，也没有 Q/C/E/P 聚合分数。
    if "passed" in sample and "image_paths" in sample:
        if candidate_index != 0:
            raise ValueError("Standalone answer results only support candidate_index=0")
        return {**sample, "uid": sample.get("uid", "atomic_answers_generator")}
    return {
        **sample["results"][candidate_index],
        "uid": f"{sample['uid']}::{candidate_index}",
        "instruction": sample["instruction"],
        "Q_threshold": sample["Q_threshold"],
        "C_threshold": sample["C_threshold"],
    }
