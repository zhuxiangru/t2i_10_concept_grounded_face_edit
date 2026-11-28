"""Compare full/simple answer time on identical saved questions and images.

Runs real model requests only when executed directly. Timing excludes question
generation, auxiliary images, aggregation and file writes; retries are included.

Observed runs (same 22 questions, same gen1 target and same eight images):
- gemini-3.8-flash generation + gemini-4-argon review: simple 129.29s,
  full 128.94s; both completed without retries. This is one sample only.
  Simple: Q=True, C=True, E=0.7114, P=0.7147.
  Full: Q=False, C=False, E=0.6943, P=0.7147.
  The final qualification decisions differ materially, with no speed benefit
  from simple mode in this run. Keep review in the current workflow; simple
  mode remains experimental. These were separate initial generations, so the
  difference cannot be attributed solely to review. Human labels are needed
  to establish which result is more accurate.
- gpt-6-luna generation + gemini-3.8-flash review: the first two answer
  requests each reached the 300s read timeout at api.tiantoken.com; the third
  request was stopped before completion. This may indicate a temporary relay
  service issue, but that has not been independently confirmed. Do not use this
  run as a model-speed comparison.
  Retest on 2026-10-30 at 12:10 UTC (20261030T121002406559Z): again two
  consecutive 300s read timeouts, with no valid answer. Stopped the run;
  full mode and the reviewer were not reached. Relay vs. upstream cause
  remains unconfirmed.
  Retest on 2026-10-30 at 12:29 UTC (20261030T122925744410Z): completed.
  Simple took 639.39s including two 300s read timeouts; its third request
  succeeded in 29.5s. Full took 119.22s (generation 86.5s, review 32.7s),
  with all 22 answers passing the first review and no retries or revisions.
  Both modes had Q=False, C=False; simple E/P=0.7857/0.7824,
  full E/P=0.8286/0.7853. Successful responses do not establish service
  stability. Do not treat the retry-inflated total ratio or the successful
  request alone as a controlled estimate of simple-mode speed improvement.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.orchestrator.atomic_answers_generator import (
    FullAtomicAnswersGenerator, SimpleAtomicAnswersGenerator,
)
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.rubric_aggregator import RubricAggregator
from src.utils.llm_clients.interaction_logger import InteractionLogger


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-result', type=Path, default=ROOT / 'outputs/manual/run_one_sample/pico_sft_229964_v0/result.json')
    parser.add_argument('--candidate-index', type=int, default=0, help='Zero-based candidate index')
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--generator-engine', default='gpt-5.6-luna')
    parser.add_argument('--reviewer-engine', default='gpt-6-sol')
    parser.add_argument('--max-revisions', type=int, default=3)
    args = parser.parse_args(argv)
    saved = json.loads(args.input_result.read_text(encoding='utf-8'))
    questions = saved['question_infos']
    if not questions:
        parser.error('input-result must contain nonempty question_infos')
    if not 0 <= args.candidate_index < len(saved['tgt_paths']):
        parser.error('candidate-index is out of range')
    if args.max_revisions < 0:
        parser.error('max-revisions must be nonnegative')
    output = args.output_dir or ROOT / 'outputs/manual/benchmark_answers' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output.mkdir(parents=True, exist_ok=False)
    logging.getLogger().addHandler(logging.FileHandler(output / 'run.log', encoding='utf-8'))
    source = saved['src_path']
    target = saved['tgt_paths'][args.candidate_index]
    auxiliary = AuxiliaryImageGenerator(
        source, target, output / 'auxiliary_images',
        saved.get('photo_format', 'jpeg'), saved.get('jpeg_quality', 90),
    ).generate_six_auxiliary_images()
    images = {'source': source, 'target': target, **auxiliary}
    FullAtomicAnswersGenerator._validate_image_paths(images)
    question_hash = hashlib.sha256(json.dumps(questions, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    shared = dict(instruction=saved['instruction'], image_paths=images, question_infos=questions)
    save(output / 'input.json', dict(
        **shared, question_sha256=question_hash,
        image_sha256={role: hashlib.sha256(Path(path).read_bytes()).hexdigest() for role, path in images.items()},
        generator_engine=args.generator_engine, reviewer_engine=args.reviewer_engine,
        max_revisions=args.max_revisions, input_result=str(args.input_result.resolve()),
    ))
    print(f'OUTPUT_DIR={output}\nQUESTIONS={len(questions)}\nQUESTION_SHA256={question_hash}', flush=True)
    summaries = {}
    for mode, cls in [('simple', SimpleAtomicAnswersGenerator), ('full', FullAtomicAnswersGenerator)]:
        logger = InteractionLogger()
        generator = cls(generator_engine=args.generator_engine,
                        reviewer_engine=args.reviewer_engine,
                        max_revision_count=args.max_revisions, interaction_logger=logger)
        inputs = deepcopy(shared)
        results, passed, reason, error = None, None, '', None
        started = time.perf_counter()
        try:
            results, passed, reason = generator.generate_answers(**inputs)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
        finally:
            elapsed = time.perf_counter() - started
        record = dict(mode=mode, elapsed_seconds=elapsed, question_sha256=question_hash,
                      completed=error is None, returned_passed=passed, reason=reason,
                      error=error, results=results, interactions=logger.get_all_records())
        save(output / f'{mode}.json', record)
        if results:
            aggregator = RubricAggregator(saved.get('Q_threshold', 6), saved.get('C_threshold', 7))
            record['score'] = aggregator.score(aggregator.cep_aggregate(results))
            save(output / f'{mode}.json', record)
        summaries[mode] = {key: value for key, value in record.items() if key not in ('results', 'interactions')}
        save(output / 'summary.json', summaries)
        print(f'{mode}: {elapsed:.3f} seconds; completed={error is None}; returned_passed={passed}; error={error}', flush=True)
    if all(row['completed'] for row in summaries.values()):
        summaries['saved_percent'] = 100 * (1 - summaries['simple']['elapsed_seconds'] / summaries['full']['elapsed_seconds'])
        print(f"SAVED_PERCENT={summaries['saved_percent']:.2f}%", flush=True)
    save(output / 'summary.json', summaries)
    return 0 if summaries['simple']['completed'] and summaries['full']['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
