"""Run pico samples and save all candidate judgments, selection and interactions."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from data.pico import load_pico_samples
from src.utils.llm_clients.interaction_logger import InteractionLogger
from src.orchestrator.judge_one_sample import JudgeOne


def run_one_sample(
    sample: dict,
    auxiliary_root: Path,
    question_engine: str,
    judge_engine: str,
    Q_threshold: float = 6.0,
    H_threshold: float = 7.0,
    photo_format: str = "jpeg",
    jpeg_quality: int = 90,
    question_review_engine: str | None = None,
    max_question_revisions: int = 3,
) -> dict:
    sample_dir = auxiliary_root / sample["uid"]
    sample_dir.mkdir(parents=True, exist_ok=True)
    auxiliary_image_dirs = [
        str(sample_dir / f"{index:02d}_{Path(path).stem}")
        for index, path in enumerate(sample["tgt_paths"])
    ]
    logger = InteractionLogger()
    interactions_path = sample_dir / "interactions.json"
    try:
        results, best_tgt_path, question_review = JudgeOne(
            question_engine=question_engine,
            judge_engine=judge_engine,
            interaction_logger=logger,
            question_review_engine=question_review_engine,
            max_question_revisions=max_question_revisions,
        ).judge_one_sample(
            instruction=sample["instruction"],
            src_path=sample["src_path"],
            tgt_paths=sample["tgt_paths"],
            auxiliary_image_dirs=auxiliary_image_dirs,
            Q_threshold=Q_threshold,
            H_threshold=H_threshold,
            photo_format=photo_format,
            jpeg_quality=jpeg_quality,
        )
    finally:
        logger.save_to_file(str(interactions_path))

    result = {
        **sample,
        "Q_threshold": Q_threshold,
        "H_threshold": H_threshold,
        "results": results,
        "best_tgt_path": best_tgt_path,
        "question_review": question_review,
        "interactions_path": str(interactions_path),
    }
    output = sample_dir / "result.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{sample['uid']}: {len(results)} candidates, best={best_tgt_path}, saved={output}")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instruction-json", type=Path, nargs="+", required=True,
                        help="Upstream pico JSON/JSONL files; process records with generated candidates")
    parser.add_argument("--src-root", type=Path, required=True,
                        help="Directory containing real_image_ref source files")
    parser.add_argument("--tgt-root", type=Path, required=True,
                        help="Generated pico image root containing sft/preference/multi-turn")
    parser.add_argument("--auxiliary-root", type=Path, required=True,
                        help="Save auxiliary images, result.json and interactions.json under each uid")
    parser.add_argument("--uid", help="Run only this sample; omit or leave empty to run all generated samples")
    parser.add_argument("--question-engine", default="gpt-5.6-luna")
    parser.add_argument("--question-review-engine", help="Question reviewer model; defaults to --question-engine")
    parser.add_argument("--max-question-revisions", type=int, default=3,
                        help="Maximum question revisions after initial review; 0 reviews without revising")
    parser.add_argument("--judge-engine", default="gpt-5.6-luna")
    parser.add_argument("--Q-threshold", type=float, default=6.0)
    parser.add_argument("--H-threshold", type=float, default=7.0)
    parser.add_argument("--photo-format", choices=("jpeg", "png"), default="jpeg")
    parser.add_argument("--jpeg-quality", type=int, default=90)
    args = parser.parse_args(argv)

    src_root = args.src_root.expanduser().resolve()
    tgt_root = args.tgt_root.expanduser().resolve()
    samples = [
        sample
        for path in args.instruction_json
        for sample in load_pico_samples(path.expanduser(), src_root, tgt_root)
        if not args.uid or sample["uid"] == args.uid
    ]
    if not samples:
        raise ValueError("No generated pico samples match the supplied input and uid")
    auxiliary_root = args.auxiliary_root.expanduser().resolve()
    for sample in samples:
        run_one_sample(sample, auxiliary_root, args.question_engine, args.judge_engine,
                       args.Q_threshold, args.H_threshold, args.photo_format, args.jpeg_quality,
                       args.question_review_engine, args.max_question_revisions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
