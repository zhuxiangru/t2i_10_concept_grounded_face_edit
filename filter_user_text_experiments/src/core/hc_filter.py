# encoding=utf-8
"""Stage ② — LLM-based human-centric filter (v3, mini single-stage).

Calls GPT-5.4-mini with `HC_FILTER_PROMPT_MINI` (v3) on each instruction,
extracts the full schema in one pass:
  is_human_centric / operation_type / category / person_scope /
  demographic_hints / edit_target_in_text / reject_reason

The legacy two-stage `--mode full` path was removed — kept only `mini`.

Reuses `src.client.llm_client.call_llm_refine` (concurrency, retries,
error-hint reprompts, JSON validation).

Usage:
    python -m src.core.hc_filter \
        --input  data/output/01_rule_filter/hc_pending.jsonl \
        --output data/output/03_llm_filter/hc_mini_labeled.jsonl \
        --engine gpt-5.4-mini --concurrency 8 \
        --start 0 --end 0
"""

import argparse
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from tqdm import tqdm
    _HAS_TQDM = True
except ImportError:
    _HAS_TQDM = False

from src.client.llm_client import call_llm_refine
from src.core.hc_filter_prompt import HC_FILTER_PROMPT_MINI


logging.basicConfig(
    level=logging.WARNING,   # quiet llm_client's INFO chatter (PAYLOAD/try_time)
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)   # keep our own progress / summary lines

_write_lock = threading.Lock()


REQUIRED_KEYS = (
    "is_human_centric",
    "operation_type",
    "category",
    "person_scope",
    "demographic_hints",
    "edit_target_in_text",
    "reject_reason",
)
VALID_CATEGORIES = {
    "makeup", "hair", "facial_feature", "skin_beauty",
    "expression", "facial_hair", "age_change",
    "accessories", "clothing", "body_shape",
    "pose_gesture", "identity_persona", "multi_person", "other_human",
    None,
}
VALID_OPERATION_TYPES = {
    "face_edit", "hair_edit", "accessory_edit", "clothing_edit",
    "body_edit", "pose_action", "identity_swap", "age_gender",
    "multi_person_edit", "stylize_preserve_id", "stylize_symbolic",
    "other_human", None,
}
VALID_SCOPES = {"face", "half_body", "full_body", "multi_person", None}


def verify_hc_schema(json_obj, **kwargs):
    if json_obj is None:
        return False, None, "response is None or unparseable"
    if not isinstance(json_obj, dict):
        return False, None, "response is not a dict"
    for k in REQUIRED_KEYS:
        if k not in json_obj:
            return False, None, f"missing key: {k}"
    if not isinstance(json_obj["is_human_centric"], bool):
        return False, None, "is_human_centric not bool"
    op = json_obj.get("operation_type")
    if op not in VALID_OPERATION_TYPES:
        return False, None, f"invalid operation_type: {op}"
    cat = json_obj.get("category")
    if cat not in VALID_CATEGORIES:
        return False, None, f"invalid category: {cat}"
    sc = json_obj.get("person_scope")
    if sc not in VALID_SCOPES:
        return False, None, f"invalid person_scope: {sc}"
    dh = json_obj.get("demographic_hints") or {}
    if not isinstance(dh, dict):
        return False, None, "demographic_hints not dict"
    # cross-field consistency: when human_centric=true, op/cat must not be null
    if json_obj["is_human_centric"]:
        if op is None:
            return False, None, "is_human_centric=true but operation_type is null"
        if cat is None:
            return False, None, "is_human_centric=true but category is null"
    return True, json_obj, ""


# legacy aliases for any callers (calibrate_mini imports filter_one)
verify_hc_schema_mini = verify_hc_schema
verify_hc_schema_full = verify_hc_schema


def _build_prompt(rec):
    user_msg = {
        "instruction": rec["instruction"],
        "previous_turns": rec.get("previous_turns"),
    }
    return (
        HC_FILTER_PROMPT_MINI
        + "\n\nINPUT:\n"
        + json.dumps(user_msg, ensure_ascii=False)
    )


def load_done_uids(output_path):
    done = set()
    if not os.path.exists(output_path):
        return done
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                hc = rec.get("hc_llm") or {}
                if "_error" in hc:
                    continue
                done.add(rec.get("uid", ""))
            except json.JSONDecodeError:
                continue
    return done


def compact_output_file(output_path):
    """Drop error rows + dedupe by uid (keep last good record per uid).

    Called once at startup so the output file stays clean even if a uid
    was first written with _error and later re-tried successfully.
    Writes via .tmp + atomic rename.
    """
    if not os.path.exists(output_path):
        return 0, 0
    by_uid = {}
    n_in = 0
    n_err_dropped = 0
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_in += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            uid = rec.get("uid")
            if not uid:
                continue
            hc = rec.get("hc_llm") or {}
            if "_error" in hc:
                n_err_dropped += 1
                continue
            by_uid[uid] = rec   # last good wins

    if n_in == len(by_uid) and n_err_dropped == 0:
        return n_in, 0   # already clean, no rewrite

    tmp = output_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for rec in by_uid.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(tmp, output_path)
    return len(by_uid), n_in - len(by_uid)


def iter_pending(input_path, done_uids, start, end, limit):
    out = []
    with open(input_path, "r", encoding="utf-8") as f:
        for line_idx, line in enumerate(f):
            if line_idx < start:
                continue
            if end > 0 and line_idx >= end:
                break
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec["uid"] in done_uids:
                continue
            out.append(rec)
            if limit > 0 and len(out) >= limit:
                break
    return out


def filter_one(rec, engine, mode=None):
    """`mode` arg is kept (default None) for backward compat with calibrate_mini.
    v3 always uses the single mini schema.
    """
    prompt = _build_prompt(rec)
    try:
        hc = call_llm_refine(
            prompt=prompt,
            engine=engine,
            temperature=0,
            max_tokens=2048,
            response_format={"type": "json_object"},
            post_verification_func=verify_hc_schema,
            max_web_retries=5,
            max_parse_retries=3,
            enable_error_hint=True,
        )
    except Exception as e:
        hc = {"_error": f"{type(e).__name__}: {e}"}

    return {
        "uid": rec["uid"],
        "source_dataset": rec["source_dataset"],
        "source_subset": rec["source_subset"],
        "instruction": rec["instruction"],
        "is_multi_turn": rec.get("is_multi_turn", False),
        "turn_index": rec.get("turn_index"),
        "hc_pre_reason": rec.get("hc_pre_reason"),
        "hc_llm": hc,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",  default="data/output/01_rule_filter/hc_pending.jsonl")
    parser.add_argument("--output", default="data/output/03_llm_filter/hc_mini_labeled.jsonl")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--engine", default="gpt-5.4-mini")
    parser.add_argument("--mode",   default="mini",
                        help="(deprecated, ignored) v3 only has one mode")
    parser.add_argument("--limit",  type=int, default=0)
    parser.add_argument("--start",  type=int, default=0)
    parser.add_argument("--end",    type=int, default=0)
    args = parser.parse_args()

    log.info(f"engine={args.engine}, concurrency={args.concurrency}")

    kept, dropped = compact_output_file(args.output)
    if dropped:
        log.info(f"compacted output: kept {kept}, dropped {dropped} (errors / dups)")

    done = load_done_uids(args.output)
    log.info(f"already done: {len(done)} UIDs")

    pending = iter_pending(
        args.input, done, args.start, args.end, args.limit
    )
    log.info(
        f"to label: {len(pending)} "
        f"(range=[{args.start},{args.end}), limit={args.limit})"
    )
    if not pending:
        log.info("nothing to do.")
        return

    ok = err = 0
    t0 = time.time()
    total = len(pending)
    pbar = tqdm(total=total, desc="hc_filter", unit="rec",
                dynamic_ncols=True, mininterval=1.0,
                file=sys.stderr) if _HAS_TQDM else None

    with open(args.output, "a", encoding="utf-8") as fout, \
            ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {pool.submit(filter_one, r, args.engine): r for r in pending}
        for fut in as_completed(futures):
            try:
                result = fut.result()
            except Exception as e:
                log.error(f"worker raised: {e}")
                err += 1
                if pbar:
                    pbar.update(1)
                    pbar.set_postfix(ok=ok, err=err, refresh=False)
                continue
            with _write_lock:
                fout.write(json.dumps(result, ensure_ascii=False) + "\n")
                fout.flush()
            if "_error" in result.get("hc_llm", {}):
                err += 1
            else:
                ok += 1

            if pbar:
                pbar.update(1)
                pbar.set_postfix(ok=ok, err=err, refresh=False)
            else:
                done_n = ok + err
                if done_n % 50 == 0 or done_n == total:
                    el = time.time() - t0
                    rate = ok / el if el > 0 else 0
                    log.info(
                        f"progress: ok={ok} err={err} / {total}, "
                        f"{rate:.2f} rec/s, {el:.0f}s"
                    )

    if pbar:
        pbar.close()
    el = time.time() - t0
    log.info(f"done. ok={ok} err={err} elapsed={el:.0f}s")


if __name__ == "__main__":
    main()
