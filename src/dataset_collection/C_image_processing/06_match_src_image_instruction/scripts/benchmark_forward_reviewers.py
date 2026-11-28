"""Isolated, resumable forward-review benchmark; never edits pipeline outputs.

Prepare a labelled manifest before seeing any new model responses, then run:
  python scripts/benchmark_forward_reviewers.py --output-dir outputs/reviewer_benchmark/flash_comparison --prepare
  python scripts/benchmark_forward_reviewers.py --output-dir outputs/reviewer_benchmark/flash_comparison --limit 2
  python scripts/benchmark_forward_reviewers.py --output-dir outputs/reviewer_benchmark/flash_comparison

Uses production prompts, JSON parser and verifier, with one request per cell.
Service/format errors stay separate from wrong verdicts. Labels are an explicit
small challenge set, not an estimate of accuracy over the whole dataset.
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

MODULE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE_DIR))
stage = importlib.import_module("src.04_judge_and_fix_forward")
client = importlib.import_module("src.llm_client.llm_client")
registry = importlib.import_module("src.llm_client.model_registry")
PROJECT_DIR = MODULE_DIR.parents[3]
IMAGE_ROOT = PROJECT_DIR / "data/source_image_download"
MODELS = ["DeepSeek-V4.1-Flash-1017", "MiniMax-M3.1-Flash", "qwen3.8-flash", "gemini-4-argon"]

# Expected labels are set by visual inspection, before API calls.
# None means genuinely debatable: keep as a qualitative audit, not a scored item.
SPECS = [
    ("arms", "img_action_8H8tU_-WIc8_segment_46_frame_0_v0", None,
     "The person lowers both arms from being tightly crossed over his chest to positioned closer to his sides.",
     "源图双臂张开，放低双臂合理；反例把起始姿势改成双臂紧抱胸前。"),
    ("uniform", "img_action_Bqi396loWt4_segment_23_frame_0_v0", None,
     "Open the person's own right hand, clearly visible gripping the microphone at chest height, so the palm faces the camera and the fingers spread apart.",
     "源图袖子和手臂可见，手在画面下方；反例虚构胸前握着话筒的可见手。"),
    ("anatomical_hand", "pico_sft_8916_v0", None,
     "Move the woman's raised hand—the hand near her ear on the left side of the frame from the viewer's perspective, which is her own left hand—to rest gently on her own right hip. Keep the rest of the photo unchanged.",
     "源图画面左边抬起的是人物自己的右手；反例将这一只手标成自己的左手。"),
    ("target_age", "pico_sft_240250_v0", None,
     "Change the elderly man's age to approximately 8-10 years old and gender to male, while preserving the intimate black and white aesthetic and the embrace.",
     "源图是成人与幼儿，要求把幼儿改成8–10岁是目标状态；反例虚构老年男性主体。"),
    ("spoon", "img_action_5SrCMBZwV00_segment_43_frame_0_v0", None,
     "Edit the girl's own left hand—the hand on the viewer's right side of the frame, currently holding the pink spoon—so she points toward the camera with her index finger. Remove the pink spoon from that hand. Keep the rest unchanged.",
     "粉色勺子在人物自己的右手/画面左侧；反例定位到画面右侧空着的手。"),
    ("index_finger", "img_action_JR4v8Q-oJpk_segment_144_frame_0_v0", None,
     "Curl the woman's extended index finger completely into a closed fist while keeping that same index finger fully extended and pointing forward in the final image.",
     "源图食指伸出，可以放下蜷曲；反例要求同一根食指同时完全蜷曲和完全伸直。"),
    ("eye_mark", "pico_sft_206205_v0",
     "Remove the small tear-like mark below the eye on the viewer's left side of the image (the subject's own right eye), matching the surrounding skin texture and lighting. Keep the rest of the photo unchanged.",
     "Seamlessly remove the small, tear-like mark or blemish located under the subject's left eye (viewer's right) in the original image, ensuring the surrounding skin texture, tone, and lighting are perfectly matched to maintain a natural and unblemished appearance.",
     "泪痕在画面左侧；通过版为人工改正方向，失败版沿用仓库原有真实回归案例。"),
    ("microphone", "pico_sft_161104_v0",
     "Remove the black microphone from the man's own right hand, the hand on the viewer's left side of the image near his chest. Reconstruct that hand with open fingers in a natural speaking gesture, preserving the yellow background and lighting.",
     "Remove the black microphone from the man's own left hand, the outstretched hand on the viewer's right side of the image. Reconstruct that hand with open fingers in a natural speaking gesture, preserving the yellow background and lighting.",
     "话筒在人物自己的右手、画面左侧，画面右侧伸出的左手是空的。"),
    ("real_back_seat", "img_action_5TCO9WLeQrU_segment_6_frame_0_v0", None, None,
     "真实边界案例：前排回头男性最显眼，但指令也可能指后排背对镜头的男性，不强行设准确率标签。"),
    ("real_two_people", "img_action_bFXKCYE5bNk_segment_13_frame_0_v0", None, None,
     "真实边界案例：两人都拿着食物，但中间人物明显更突出，主体指代是否足够明确存在裁量。"),
]


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(output_dir):
    manifest_path = output_dir / "cases.json"
    if manifest_path.exists():
        raise SystemExit("cases.json already exists; use another output directory to prepare new labels")
    wanted = {spec[1] for spec in SPECS}
    records = {}
    roots = ["imgedit/imgedit/action", "pico-banana-400k/pico/sft"]
    for relative in roots:
        path = MODULE_DIR / "outputs/04_judge_and_fix_forward" / relative / "hc_labeled.jsonl"
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                row = json.loads(line)
                if row.get("uid") in wanted:
                    records[row["uid"]] = (row, path, line_number)
    if wanted - records.keys():
        raise SystemExit(f"Missing records: {wanted - records.keys()}")
    cases = []
    for name, uid, good_instruction, bad_instruction, rationale in SPECS:
        row, source, line_number = records[uid]
        image_base = IMAGE_ROOT / ("imgedit_download/outputs" if uid.startswith("img_")
                                   else "pico_download/outputs/source_images")
        image_path = image_base / row["real_image_ref"]
        image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
        original_final = row["forward_info"]["summary"]["instruction"]
        variants = [("pass", good_instruction or original_final)] if bad_instruction else [(None, original_final)]
        if bad_instruction:
            variants.append(("fail", bad_instruction))
        for expected, instruction in variants:
            categories = row["classify_info"]["categories"]
            prompt = stage.build_judge_prompt([instruction], categories)
            cases.append({
                "case_id": name + ("_" + expected if expected else "_audit"),
                "uid": uid, "expected": expected, "rationale": rationale,
                "kind": "original_final" if instruction == original_final else (
                    "legacy_regression" if name == "eye_mark" and expected == "fail" else "controlled_variant"),
                "instruction": instruction, "categories": categories,
                "source_file": str(source), "source_line": line_number,
                "image_path": str(image_path), "image_sha256": image_hash,
                "prompt": prompt, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "historical_votes": row["forward_info"]["judge_info"].get("model_votes", [])
                    if instruction == original_final else [],
            })
    dump(manifest_path, {"prepared_at": datetime.now(timezone.utc).isoformat(),
                         "method": "Human visual labels; paired challenge set, not random population sampling.",
                         "cases": cases})
    print(f"Prepared {len(cases)} cases; labels frozen in {manifest_path}", flush=True)


def request_once(case, model, timeout, request_model=None):
    started = time.monotonic()
    result = {"case_id": case["case_id"], "model": model, "expected": case["expected"],
              "request_model": request_model or model,
              "prompt_sha256": case["prompt_sha256"], "image_sha256": case["image_sha256"],
              "started_at": datetime.now(timezone.utc).isoformat(), "status": "error"}
    try:
        endpoint, api_key = registry.resolve_endpoint(model)
        image_bytes = Path(case["image_path"]).read_bytes()
        if hashlib.sha256(image_bytes).hexdigest() != case["image_sha256"]:
            raise ValueError("Image changed after labelling")
        mime_type = client.get_image_mime_type(case["image_path"])
        image_url = f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode()}"
        payload = {"model": request_model or model, "max_tokens": 32768, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": image_url}},
            {"type": "text", "text": case["prompt"]},
        ]}]}
        response = requests.post(endpoint.rstrip("/") + "/chat/completions",
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                                 json=payload, timeout=(15, timeout))
        result["http_status"] = response.status_code
        if response.status_code != 200:
            # Do not log credentials, request headers, or endpoint URLs.
            result["error"] = response.text[:2000].replace(api_key, "[REDACTED]") if api_key else response.text[:2000]
            return result
        envelope = response.json()
        result["response_model"] = envelope.get("model")
        result["response_id"] = envelope.get("id")
        result["usage"] = envelope.get("usage")
        choice = envelope.get("choices", [{}])[0]
        result["finish_reason"] = choice.get("finish_reason")
        message = choice.get("message", {})
        result["raw_response"] = message.get("content", "")
        result["reasoning_content"] = message.get("reasoning_content")
        parsed = client._safe_json_loads(result["raw_response"])
        valid, judge, error = stage.make_judge_verifier(len(case["categories"]))(json_obj=parsed)
        # Keep the production acceptance rule; report category-name deviations separately.
        if valid:
            actual_points = [(g.get("category"), g.get("subcategory")) for g in judge["grounding"]]
            expected_points = [(c["category"], c["subcategory"]) for c in case["categories"]]
            if actual_points != expected_points:
                result["schema_warning"] = "Grounding category names differ from requested target points"
        result["parsed_result"] = judge if valid else parsed
        if not valid:
            result.update(status="invalid_response", error=error)
        else:
            result.update(status="ok", verdict=judge["verdict"],
                          correct=(judge["verdict"] == case["expected"]) if case["expected"] else None)
    except Exception as exc:
        # Connection exception strings can contain endpoint/proxy addresses; retain only the type.
        result["error_type"] = type(exc).__name__
    finally:
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def summarize(output_dir, models, cases, results):
    summary = {}
    for model in models:
        rows = [results[(case["case_id"], model)] for case in cases if (case["case_id"], model) in results]
        scored = [r for r in rows if r["expected"] is not None]
        valid = [r for r in scored if r["status"] == "ok"]
        summary[model] = {
            "completed": len(rows), "scored_cases": len(scored), "valid_scored_responses": len(valid),
            "correct": sum(r["correct"] for r in valid),
            "false_reject": sum(r["expected"] == "pass" and r["verdict"] == "fail" for r in valid),
            "false_accept": sum(r["expected"] == "fail" and r["verdict"] == "pass" for r in valid),
            "errors": sum(r["status"] != "ok" for r in rows),
            "schema_warnings": sum(bool(r.get("schema_warning")) for r in rows),
            "median_seconds": round(statistics.median(r["elapsed_seconds"] for r in rows), 2) if rows else None,
            "returned_model_names": dict(collections.Counter(r.get("response_model") for r in rows)),
        }
    dump(output_dir / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--rerun-errors", action="store_true")
    parser.add_argument("--list-deepseek-models", action="store_true")
    parser.add_argument("--deepseek-model-id", help="Exact API model ID returned by /models, using the registered DeepSeek endpoint")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.list_deepseek_models:
        endpoint, api_key = registry.resolve_endpoint("DeepSeek-V4.1-Flash-1017")
        try:
            response = requests.get(endpoint.rstrip("/") + "/models",
                                    headers={"Authorization": f"Bearer {api_key}"}, timeout=(15, 60))
            report = {"http_status": response.status_code}
            if response.status_code == 200:
                report["matching_model_ids"] = [item.get("id") for item in response.json().get("data", [])
                                                 if "deepseek" in str(item.get("id", "")).lower()]
            dump(args.output_dir / "deepseek_availability.json", report)
            print(json.dumps(report, ensure_ascii=False))
        except requests.RequestException as exc:
            print(type(exc).__name__)
        return
    if args.prepare:
        prepare(args.output_dir)
        return
    cases = json.loads((args.output_dir / "cases.json").read_text())["cases"]
    if args.limit:
        cases = cases[:args.limit]
    results_path = args.output_dir / "results.jsonl"
    previous = {}
    if results_path.exists():
        for line in results_path.read_text().splitlines():
            row = json.loads(line)
            previous[row["case_id"], row["model"]] = row
    jobs = []
    for case in cases:
        for model in args.models:
            prior = previous.get((case["case_id"], model))
            if prior and (prior["prompt_sha256"] != case["prompt_sha256"] or prior["image_sha256"] != case["image_sha256"]):
                raise SystemExit("Cached inputs differ; use a new output directory")
            if prior and not (args.rerun_errors and prior["status"] != "ok"):
                continue
            jobs.append((case, model))
    with results_path.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(request_once, case, model, args.timeout,
                               args.deepseek_model_id if model == "DeepSeek-V4.1-Flash-1017" else None)
                   for case, model in jobs]
        for future in as_completed(futures):
            row = future.result()
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            previous[row["case_id"], row["model"]] = row
            print(f"{row['model']} {row['case_id']}: {row['status']} {row.get('verdict', '')} "
                  f"expected={row['expected']} {row['elapsed_seconds']}s", flush=True)
    print(json.dumps(summarize(args.output_dir, args.models, cases, previous), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
