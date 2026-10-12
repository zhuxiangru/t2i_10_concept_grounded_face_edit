"""Select one candidate from a saved sample for HTML display."""


def sample_candidate_for_report(sample: dict, candidate_index: int = 0) -> dict:
    return {
        **sample["results"][candidate_index],
        "uid": f"{sample['uid']}::{candidate_index}",
        "instruction": sample["instruction"],
        "Q_threshold": sample["Q_threshold"],
        "H_threshold": sample["H_threshold"],
    }
