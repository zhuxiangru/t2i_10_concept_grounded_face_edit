"""Benchmark forward-review models on a frozen, labelled image challenge set.

The benchmark is kept beside the rubric orchestrator because it records model
quality and latency. It reuses the production 06/04 prompt and verifier so the
benchmark does not create a second review standard.

Prepare labels and input hashes once:
  python src/model_benchmarks/forward_reviewer_benchmark.py \
      --output-dir outputs/manual/forward_reviewer_benchmark/20261107 --prepare

Run or resume the four-model comparison:
  python src/model_benchmarks/forward_reviewer_benchmark.py \
      --output-dir outputs/manual/forward_reviewer_benchmark/20261107

The benchmark sends real image requests. It is a small calibration set, not a
population accuracy estimate. Errors and invalid responses remain separate from
false rejects and false accepts.
"""
import argparse
import base64
import collections
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import statistics
import sys
import time

import requests

RUBRIC_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = RUBRIC_ROOT.parents[3]
FORWARD_DIR = PROJECT_ROOT / "src/dataset_collection/C_image_processing/06_match_src_image_instruction"
sys.path.insert(0, str(FORWARD_DIR.parent))
forward = importlib.import_module("src.04_judge_and_fix_forward")
client = importlib.import_module("src.llm_client.llm_client")
registry = importlib.import_module("src.llm_client.model_registry")

MODELS = ["MiniMax-M3.1-Flash", "deepseek-v4.1-flash", "gemini-4-argon", "qwen3.8-flash"]
MODEL_REQUEST_IDS = {"deepseek-v4.1-flash": "deepseek-v4.1-flash-1017"}
IMAGE_ROOT = PROJECT_ROOT / "data/source_image_download"

# Human labels are frozen before model requests. None marks an audit-only case.
SPECS = [
    ("anatomical_hand", "pico_sft_8916_v0", "pass", "fail", "画面左侧抬起的手是人物自己的右手；反例把它写成自己的左手。"),
    ("spoon", "img_action_5SrCMBZwV00_segment_43_frame_0_v0", "pass", "fail", "粉色勺子在人物自己的右手、画面左侧；反例定位到画面右侧的手。"),
    ("eye_mark", "pico_sft_206205_v0", "pass", "fail", "泪痕在画面左侧；通过版本修正为人物自己的右眼，失败版本沿用原始错误方向。"),
    ("microphone", "pico_sft_161104_v0", "pass", "fail", "话筒在人物自己的右手、画面左侧；画面右侧伸出的左手是空的。"),
    ("arms", "img_action_8H8tU_-WIc8_segment_46_frame_0_v0", "pass", "fail", "源图双臂张开；反例把起始姿势写成双臂紧贴胸前。"),
    ("uniform", "img_action_Bqi396loWt4_segment_23_frame_0_v0", "pass", "fail", "源图手臂在画面下方且不可见；反例虚构胸前握着话筒的可见手。"),
    ("target_age", "pico_sft_240250_v0", "pass", "fail", "源图是成人与幼儿；要求把幼儿改成 8-10 岁是目标状态，反例虚构老年男性主体。"),
    ("index_finger", "img_action_JR4v8Q-oJpk_segment_144_frame_0_v0", "pass", "fail", "反例要求同一根手指同时完全蜷曲和完全伸直。"),
    ("real_back_seat", "img_action_5TCO9WLeQrU_segment_6_frame_0_v0", None, None, "边界题：前排回头男性显眼，但指令也可能指后排男性。"),
    ("real_two_people", "img_action_bFXKCYE5bNk_segment_13_frame_0_v0", None, None, "边界题：两人都拿着食物，the person 的指代存在裁量。"),
]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(output_dir):
    manifest = output_dir / "cases.json"
    if manifest.exists():
        raise SystemExit("cases.json already exists; use a new output directory")
    wanted = {uid for _, uid, _, _, _ in SPECS}
    found = {}
    for path in (FORWARD_DIR / "outputs/04_judge_and_fix_forward").glob("**/hc_labeled.jsonl"):
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                row = json.loads(line)
                if row.get("uid") in wanted:
                    found[row["uid"]] = (row, path, line_number)
    missing = wanted - found.keys()
    if missing:
        raise SystemExit("Missing benchmark records: " + ", ".join(sorted(missing)))

    cases = []
    for name, uid, pass_instruction, fail_instruction, rationale in SPECS:
        row, source, line_number = found[uid]
        image_path = IMAGE_ROOT / ("imgedit_download/outputs" if uid.startswith("img_") else "pico_download/outputs/source_images") / row["real_image_ref"]
        image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
        original = row["forward_info"]["summary"]["instruction"]
        instructions = [(None, original)] if pass_instruction is None else [("pass", pass_instruction), ("fail", fail_instruction)]
        for expected, instruction in instructions:
            prompt = forward.build_judge_prompt([instruction], row["classify_info"]["categories"])
            cases.append({
                "case_id": name + ("_audit" if expected is None else "_" + expected),
                "uid": uid, "expected": expected, "rationale": rationale,
                "instruction": instruction, "categories": row["classify_info"]["categories"],
                "source_file": str(source), "source_line": line_number,
                "image_path": str(image_path), "image_sha256": image_hash,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "prompt": prompt,
            })
    save(manifest, {"prepared_at": datetime.now(timezone.utc).isoformat(),
                    "labeling": "human visual labels; paired challenge set, not random population sampling",
                    "cases": cases})
    print(f"Prepared {len(cases)} cases: {manifest}")


def request_once(case, model, timeout):
    started = time.monotonic()
    result = {"case_id": case["case_id"], "model": model, "request_model": MODEL_REQUEST_IDS.get(model, model),
              "expected": case["expected"], "prompt_sha256": case["prompt_sha256"],
              "image_sha256": case["image_sha256"], "status": "error",
              "started_at": datetime.now(timezone.utc).isoformat()}
    try:
        request_model = result["request_model"]
        endpoint, api_key = registry.resolve_endpoint(request_model if request_model in registry.MODEL_REGISTRY else model)
        image_bytes = Path(case["image_path"]).read_bytes()
        if hashlib.sha256(image_bytes).hexdigest() != case["image_sha256"]:
            raise ValueError("image changed after manifest preparation")
        image_url = "data:{0};base64,{1}".format(client.get_image_mime_type(case["image_path"]), base64.b64encode(image_bytes).decode())
        payload = {"model": request_model, "max_tokens": 32768, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": image_url}}, {"type": "text", "text": case["prompt"]}
        ]}]}
        response = requests.post(endpoint.rstrip("/") + "/chat/completions",
                                 headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"},
                                 json=payload, timeout=(15, timeout))
        result["http_status"] = response.status_code
        if response.status_code != 200:
            result["error"] = response.text[:1500].replace(api_key, "[REDACTED]")
            return result
        body = response.json()
        choice = body.get("choices", [{}])[0]
        result.update(response_model=body.get("model"), usage=body.get("usage"), finish_reason=choice.get("finish_reason"))
        content = choice.get("message", {}).get("content", "")
        parsed = client._safe_json_loads(content)
        valid, judge, error = forward.make_judge_verifier(len(case["categories"]))(json_obj=parsed)
        result["raw_response"] = content
        result["parsed_result"] = judge if valid else parsed
        if not valid:
            result.update(status="invalid_response", error=error)
        else:
            result.update(status="ok", verdict=judge["verdict"],
                          correct=(judge["verdict"] == case["expected"]) if case["expected"] else None)
    except Exception as error:
        result["error_type"] = type(error).__name__
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def summarize(output_dir, cases, latest):
    report = {}
    for model in MODELS:
        rows = [latest[key] for key in latest if key[1] == model]
        scored = [row for row in rows if row["expected"] is not None]
        valid = [row for row in scored if row["status"] == "ok"]
        all_ok = [row for row in rows if row["status"] == "ok"]
        report[model] = {
            "completed": len(rows), "scored_cases": len(scored), "valid_scored_responses": len(valid),
            "correct": sum(row.get("correct") is True for row in valid),
            "false_reject": sum(row["expected"] == "pass" and row.get("verdict") == "fail" for row in valid),
            "false_accept": sum(row["expected"] == "fail" and row.get("verdict") == "pass" for row in valid),
            "errors": sum(row["status"] != "ok" for row in rows),
            "latency_seconds": {"median_all": round(statistics.median(row["elapsed_seconds"] for row in all_ok), 3) if all_ok else None,
                                "mean_all": round(statistics.mean(row["elapsed_seconds"] for row in all_ok), 3) if all_ok else None,
                                "median_scored": round(statistics.median(row["elapsed_seconds"] for row in valid), 3) if valid else None,
                                "mean_scored": round(statistics.mean(row["elapsed_seconds"] for row in valid), 3) if valid else None,
                                "min_all": min((row["elapsed_seconds"] for row in all_ok), default=None),
                                "max_all": max((row["elapsed_seconds"] for row in all_ok), default=None)},
            "returned_model_names": dict(collections.Counter(row.get("response_model") for row in rows)),
        }
    save(output_dir / "summary.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--rerun-errors", action="store_true")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.prepare:
        prepare(args.output_dir)
        return 0
    cases = json.loads((args.output_dir / "cases.json").read_text(encoding="utf-8"))["cases"]
    result_path = args.output_dir / "results.jsonl"
    latest = {}
    if result_path.exists():
        for line in result_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            latest[row["case_id"], row["model"]] = row
    jobs = []
    for case in cases:
        for model in args.models:
            prior = latest.get((case["case_id"], model))
            if prior and not (args.rerun_errors and prior["status"] != "ok"):
                continue
            jobs.append((case, model))
    with result_path.open("a", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(request_once, case, model, args.timeout) for case, model in jobs]
        for future in as_completed(futures):
            row = future.result()
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            latest[row["case_id"], row["model"]] = row
            print("{model} {case}: {status} {verdict} {seconds}s".format(
                model=row["model"], case=row["case_id"], status=row["status"],
                verdict=row.get("verdict", ""), seconds=row["elapsed_seconds"]))
    print(json.dumps(summarize(args.output_dir, cases, latest), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
