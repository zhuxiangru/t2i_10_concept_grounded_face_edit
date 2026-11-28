#!/usr/bin/env python3
"""Rejudge prior 0/3 and 1/3 rows with the current forward-review prompt."""
import argparse
import hashlib
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'manual/recheck_low_votes_20261111'
sys.path.insert(0, str(ROOT))
import disagreement_recheck_new_prompt_20261110 as review


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['run', 'report'])
    parser.add_argument('--workers', type=int, default=12)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')

    previous = {}
    with (review.WORK / 'results.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['complete'] and row['pass_votes'] <= 1:
                previous[row['uid']] = row
    if len(previous) != 700:
        raise ValueError(f'Expected 700 prior low-vote rows, got {len(previous)}')

    rows = []
    for dataset in ('pico', 'imgedit'):
        for item in review.load_rows(dataset):
            record = item[2]
            prior = previous.get(record['uid'])
            if prior is None:
                continue
            if prior['dataset'] != dataset or prior['instruction'] != record['forward_info']['summary']['instruction']:
                raise ValueError(f"Source instruction changed: {record['uid']}")
            rows.append(item)
    if len(rows) != 700:
        raise ValueError(f'Expected 700 matching source rows, got {len(rows)}')

    review.WORK = WORK
    module = importlib.import_module('src.04_judge_and_fix_forward')
    from src.taxonomy import JUDGE_VALID_INSTRUCTION_PROMPT
    prompt_hash = hashlib.sha256(JUDGE_VALID_INSTRUCTION_PROMPT.encode()).hexdigest()
    if args.mode == 'run':
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(review.run_one, module, row, prompt_hash) for row in rows]
            for n, future in enumerate(as_completed(futures), 1):
                state = future.result()
                if n % 25 == 0:
                    print(json.dumps({'completed': n, 'total': len(rows), 'uid': state['uid']}), flush=True)
                if n % 100 == 0:
                    review.summarize(rows, prompt_hash)
    review.summarize(rows, prompt_hash)


if __name__ == '__main__':
    main()
