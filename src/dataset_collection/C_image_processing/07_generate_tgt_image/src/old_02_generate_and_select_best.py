# encoding=utf-8
"""生成若干张候选图，全部判完，选分数最高的那张。

流程：
  1. 收集候选图（池子1 + 池子2，从 01 的 reuse_info 读）
  2. 生成 N 张（N = --num_gen，默认 10）
  3. 全部判完（池子图 + 生成图）
  4. 选 min_score 最高的那张
  5. 写进记录的 select_info

与旧 02 的差异：
  - 旧：阶梯式，第一个判过（>= min_score）就赢，后面不再试
  - 新：全部生成，全部判完，选最高分

判定用哪条指令：
  - `--instruction_key`，默认 `fix_info.instruction`
  - 和生成用的是**同一条**（06 的 03 改写后的 forward）

报错处理：
  - 判定报错：不消耗生成次数，留着重跑
  - 生成报错：4xx 永久失败、429/5xx 留着重跑

断点续传：
  - 读输出文件已有的 select_info，跳过已完成的记录
  - 生成图落盘后就不再重新生成（除非手动删除）

输出到 --output_file：原记录 + select_info。**不删记录**

    python3 -m src.02_generate_and_select_best \\
        --input_file  .../01_.../hc_labeled.jsonl \\
        --input_image_dir .../images \\
        --gen_pool_dir .../generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png \\
        --output_file outputs/pico-banana-400k/pico/sft/hc_labeled.jsonl \\
        --num_gen 10 --min_score 7
"""
import argparse
import json
import logging
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .generate_targets import (DEFAULT_API_KEY, DEFAULT_BASE_URL, DEFAULT_MODEL,
                               DEFAULT_TIMEOUT, RETRY_STATUSES, generate_one)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# judge 那套代码在另一个项目下，import 得先把它的根加进 sys.path
DEFAULT_JUDGE_ROOT = ("/home/featurize/work/t2i_10_concept_grounded_face_edit/"
                      "src/verifier_skill_refinement/sampling_and_filter")

TASK_CONTEXT = "precision_edit"


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 06 的 01/02/03 共享同一套约定）
# ---------------------------------------------------------------------------

def load_jsonl_records(filepath):
    """加载 JSONL 文件为列表；若文件不存在则返回空列表"""
    p = Path(filepath)
    if not p.exists():
        return []
    records = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def load_jsonl_file_uid2info_map(filepath, key_field="uid"):
    """读取 JSONL 文件，返回 {key: record} 字典"""
    existing_records = load_jsonl_records(filepath)
    existing_values = {}
    for item in existing_records:
        if key_field in item:
            existing_values[item[key_field]] = item
    return existing_values


def write_new_jsonl_file(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()


def append_new_jsonl_file(path, records):
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()


def has_complete_field(r):
    """检查记录是否有完整的 select_info 字段"""
    # 新增字段：r["select_info"]
    if not isinstance(r, dict):
        return False
    if "select_info" not in r:
        return False
    select_info = r["select_info"]
    if not isinstance(select_info, dict):
        return False
    # select_info 必须有 status 和 candidates 字段
    return ("status" in select_info and
            "candidates" in select_info and
            isinstance(select_info["candidates"], list))


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete_results = []
    to_process_records = []
    for r in input_records:
        uid = r[uid_key]
        if uid in completed_uid2info_dict and has_complete_field(completed_uid2info_dict[uid]):
            has_complete_results.append(completed_uid2info_dict[uid])
        else:
            to_process_records.append(r)
    return has_complete_results, to_process_records


# ---------------------------------------------------------------------------
# 工具函数（复用旧 02 的逻辑）
# ---------------------------------------------------------------------------

def _dig(rec, dotted):
    """按点号路径取值：_dig(r, "fix_info.instruction")。取不到返回 None。"""
    cur = rec
    for k in dotted.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def load_judge(judge_root):
    """把 rubric_learning_v6 的 judge_one 拉进来，顺手把它的开关打出来。"""
    if judge_root not in sys.path:
        sys.path.insert(0, judge_root)
    from rubric_learning_v6.orchestrator.judge_one import judge_one
    from rubric_learning_v6.tools.llm_client import config as jcfg
    log.info("judge: engine=%s detector=%s arbiter=%s spatial=%s",
             jcfg.ENGINE, getattr(jcfg, "DETECTOR_ENGINE", None),
             jcfg.ENABLE_ARBITER, jcfg.ENABLE_SPATIAL_VERIFIER)
    return judge_one


def is_permanent_gen_failure(res):
    """4xx（内容策略拒绝那种）永久失败；429 / 5xx / 超时算没结算，留着重跑。"""
    if res.get("status") != "http_error":
        return False
    code = res.get("http_code")
    return isinstance(code, int) and 400 <= code < 500 and code != 429 \
        and code not in RETRY_STATUSES


def append_jsonl(path, rec):
    """单行 append，立即 flush。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()


# ---------------------------------------------------------------------------
# 主逻辑
# ---------------------------------------------------------------------------

class SelectRunner(object):
    """生成 N 张 + 收集池子图，全部判完，选最高分。"""

    def __init__(self, args, judge_one, gen_pool_dir, manifest_path, errors_path):
        self.a = args
        self.judge_one = judge_one
        self.gen_pool_dir = Path(gen_pool_dir)
        self.manifest_path = Path(manifest_path)
        self.errors_path = Path(errors_path)
        self.gen_gate = threading.Semaphore(args.gen_concurrency)
        self.lock = threading.Lock()
        self.n_gen_calls = 0
        self.counts = {}

    def bump(self, key):
        with self.lock:
            self.counts[key] = self.counts.get(key, 0) + 1

    def do_generate(self, rec, slot):
        """生成 <gen_pool_dir>/<uid>/gen<N>.png。盘上已经有了就不重新花钱。"""
        out = self.gen_pool_dir / rec["uid"] / "{0}.png".format(slot)
        if out.exists() and out.stat().st_size > 0:
            return out, None
        out.parent.mkdir(parents=True, exist_ok=True)
        with self.gen_gate:
            res = generate_one(rec, out, self.a.base_url, self.a.api_key,
                               self.a.model, self.a.size, self.a.timeout,
                               self.a.max_retries)
        with self.lock:
            self.n_gen_calls += 1
        res = dict(res, slot=slot, uid=rec["uid"])
        append_jsonl(self.manifest_path, res)
        if res.get("status") != "ok":
            append_jsonl(self.errors_path, res)
            return None, res
        return out, None

    def do_judge(self, rec, slot, img):
        """判一张。返回 {"slot": ..., "status": ..., "min_score": ... 或 "error": ...}。

        判定报错有**两个**入口，都得当「没结算」：
          1. `res["error"]` 非空 —— judge_one 整体崩了（端点挂、超时那种）
          2. `aggregated.verdict == "errored"` / `min_score is None` ——
             judge_one 正常返回了，但里面写着「没评分」

        第二个入口容易漏。judge_one.py:748 的原则是「信息不完整时绝不打分」：
        只要有**一个** ROI 出错，整个 case 就 `verdict="errored"`、`min_score=None`。
        """
        t0 = time.time()
        try:
            res = self.judge_one(uid=rec["uid"], op=rec.get("op", ""),
                                 instruction=rec["instruction"],
                                 src_path=rec["src_path"], tgt_path=str(img),
                                 task_context=TASK_CONTEXT, verbose=False)
        except Exception as e:                                   # noqa: BLE001
            return {"slot": slot, "path": str(img), "status": "judge_crash",
                    "error": "{0}: {1}".format(type(e).__name__, e),
                    "elapsed_s": round(time.time() - t0, 1)}

        if res.get("error"):
            return {"slot": slot, "path": str(img), "status": "judge_error",
                    "error": str(res["error"])[:300],
                    "elapsed_s": round(time.time() - t0, 1)}

        agg = res.get("aggregated") or {}
        ms = agg.get("min_score")

        if ms is None or agg.get("verdict") == "errored":
            errs = agg.get("errored_rois") or []
            return {"slot": slot, "path": str(img), "status": "judge_error",
                    "error": "case not scored: {0}".format(
                        agg.get("notes") or agg.get("verdict") or "min_score is None"),
                    "n_errored_rois": len(errs),
                    "elapsed_s": round(time.time() - t0, 1)}

        return {"slot": slot, "path": str(img), "status": "judged",
                "verdict": agg.get("verdict"), "severity": agg.get("severity"),
                "min_score": ms, "min_score_dp": agg.get("min_score_dp"),
                "elapsed_s": round(time.time() - t0, 1)}

    def run_one(self, rec):
        """处理一条记录：收集候选图（池子 + 生成），全部判完，选最高分。

        返回：新增字段 select_info = {
            "status": "accepted" / "exhausted" / "no_src" / "error",
            "candidates": [{"slot": ..., "path": ..., "judge": ...}, ...],
            "selected": {"slot": ..., "path": ..., "min_score": ...} 或 None,
        }
        """
        uid = rec["uid"]
        src_path = rec["src_path"]

        # 检查源图
        if not Path(src_path).exists():
            self.bump("no_src")
            return {
                "status": "no_src",
                "error": "自然图 A 不在：{0}".format(src_path),
                "candidates": [],
                "selected": None,
            }

        candidates = []

        # 1. 收集池子里的图（从 reuse_info 读）
        reuse_info = rec.get("reuse_info") or {}
        pools = reuse_info.get("pools") or {}
        for pool_name, pool_result in pools.items():
            if pool_result.get("status") == "found" and pool_result.get("pool_path"):
                pool_path = pool_result["pool_path"]
                if Path(pool_path).exists():
                    candidates.append({"slot": pool_name, "path": pool_path, "source": "pool"})
                    log.info("%s ← %s: %s", uid, pool_name, Path(pool_path).name)

        # 2. 生成 N 张
        for i in range(1, self.a.num_gen + 1):
            slot = "gen{0}".format(i)
            img, gen_err = self.do_generate(rec, slot)
            if img is None:
                permanent = is_permanent_gen_failure(gen_err)
                candidates.append({
                    "slot": slot,
                    "source": "generate",
                    "status": "gen_rejected" if permanent else "gen_error",
                    "error": str(gen_err.get("error", ""))[:300],
                    "http_code": gen_err.get("http_code"),
                })
                self.bump("gen_rejected" if permanent else "gen_error")
                if not permanent:
                    # 端点抖动，留着重跑（但已经生成的图还是会判）
                    break
            else:
                candidates.append({"slot": slot, "path": str(img), "source": "generate"})
                log.info("%s ← %s: %s", uid, slot, img.name)

        # 3. 全部判完
        judged = []
        for cand in candidates:
            if "path" not in cand:
                # 生成失败的，跳过
                continue
            judge_result = self.do_judge(rec, cand["slot"], cand["path"])
            cand["judge"] = judge_result
            if judge_result["status"] == "judged":
                judged.append(cand)
                self.bump("judged:{0}".format(cand["slot"]))
            else:
                self.bump("judge_error:{0}".format(cand["slot"]))

        # 4. 选最高分
        selected = None
        status = "exhausted"

        if judged:
            # 按 min_score 降序排序，取第一个
            judged_sorted = sorted(judged, key=lambda x: x["judge"]["min_score"], reverse=True)
            best = judged_sorted[0]
            best_score = best["judge"]["min_score"]

            if best_score >= self.a.min_score:
                selected = {
                    "slot": best["slot"],
                    "path": best["path"],
                    "min_score": best_score,
                    "verdict": best["judge"]["verdict"],
                    "severity": best["judge"].get("severity"),
                }
                status = "accepted"
                self.bump("accepted:{0}".format(best["slot"]))
                log.info("%s ✓ 选中 %s (min_score=%.1f)", uid, best["slot"], best_score)
            else:
                # 所有图都低于阈值
                status = "exhausted"
                self.bump("exhausted")
                log.info("%s ✗ 全部低于阈值 (最高 %.1f < %d)", uid, best_score, self.a.min_score)

        return {
            "status": status,
            "candidates": candidates,
            "selected": selected,
        }


def main():
    ap = argparse.ArgumentParser(
        description="生成若干张候选图，全部判完，选分数最高的那张")
    ap.add_argument("--input_file", required=True, help="01 的产物 hc_labeled.jsonl（含 reuse_info）")
    ap.add_argument("--input_image_dir", default=None,
                    help="自然图 A 的目录；不给则把 --image_key 那个字段当完整路径")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--instruction_key", default="fix_info.instruction",
                    help="生成和判定共用这一条。必须是 forward（A → A'），"
                         "不是 verify_info.instruction 那条反向指令")
    ap.add_argument("--output_file", required=True,
                    help="产出文件，原记录 + select_info")

    # 生成
    ap.add_argument("--gen_pool_dir", required=True,
                    help="新生成图落盘的 png 目录，如 "
                         ".../generated_image_pool/pico-banana-400k/sft/"
                         "attempts/generator/gpt-image-2/round0/png。"
                         "每条记录生成的图落在 <gen_pool_dir>/<uid>/gen<N>.png")
    ap.add_argument("--num_gen", type=int, default=10,
                    help="生成几张候选图（不包括池子里的）")
    ap.add_argument("--gen_concurrency", type=int, default=1,
                    help="同时生成几张")
    ap.add_argument("--base_url", default=DEFAULT_BASE_URL)
    ap.add_argument("--api_key", default=os.environ.get("OPENAI_API_KEY", DEFAULT_API_KEY))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--size", default="auto",
                    help="auto = 跟随原图长宽比")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)

    # 判定
    ap.add_argument("--judge_root", default=DEFAULT_JUDGE_ROOT,
                    help="sampling_and_filter 的根，import rubric_learning_v6 用")
    ap.add_argument("--min_score", type=int, default=7,
                    help="min-of-DP 分数线。7 = 严格 pass（border-pass 也算不过）；"
                         "5 = 连 border-pass 一起收")
    ap.add_argument("--judge_concurrency", type=int, default=12,
                    help="同时判几条记录")

    # 中间产物
    ap.add_argument("--manifest_file", default=None,
                    help="生成清单（append），记录每次生成的结果。"
                         "默认 <gen_pool_dir>/../manifest.jsonl")
    ap.add_argument("--errors_file", default=None,
                    help="生成错误清单（append）。默认 <gen_pool_dir>/../errors.jsonl")

    # 并发控制
    ap.add_argument("--workers", type=int, default=12,
                    help="外层：同时处理几条记录")

    args = ap.parse_args()

    if not args.api_key:
        log.error("没有 API key：设 OPENAI_API_KEY 或填 src/config.py 的 GPT_IMAGE_API_KEY")
        return 2

    gen_pool_dir = Path(args.gen_pool_dir)
    manifest_path = Path(args.manifest_file) if args.manifest_file else gen_pool_dir.parent / "manifest.jsonl"
    errors_path = Path(args.errors_file) if args.errors_file else gen_pool_dir.parent / "errors.jsonl"

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录 ← %s", len(input_records), args.input_file)

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    completed_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file, "uid")

    # 2.2/2.3 跨 subset 去重：02 不需要（只读自己的输出文件）

    # 2.4 拆分交集/差集
    has_complete_results, to_process_records = split_has_complete_and_todo(
        input_records, completed_uid2info_dict, "uid")

    log.info("断点续传：输出文件已有 %d 条完整记录", len(has_complete_results))
    log.info("待处理 %d 条", len(to_process_records))

    # 2.5 【写文件】写入交集
    write_new_jsonl_file(args.output_file, has_complete_results)

    if not to_process_records:
        log.info("没有待处理的记录。")
        return 0

    # 3. 处理差集
    # 3.1 阈值筛选：02 不需要（生成和判定都要花钱/花时间，但不筛选）

    # 3.2 初始化 judge
    judge_one = load_judge(args.judge_root)

    # 3.3 处理每条记录（并发）
    runner = SelectRunner(args, judge_one, gen_pool_dir, manifest_path, errors_path)

    # 补齐 rec 的字段（归一化）
    for rec in to_process_records:
        uid = rec.get("uid")
        image_key_val = rec.get(args.image_key)
        instruction = _dig(rec, args.instruction_key)
        if not uid or not image_key_val or not str(instruction or "").strip():
            log.warning("跳过记录：缺 uid / %s / %s", args.image_key, args.instruction_key)
            rec["select_info"] = {
                "status": "error",
                "error": "缺必要字段",
                "candidates": [],
                "selected": None,
            }
            continue
        rec["src_path"] = str(Path(args.input_image_dir) / image_key_val) if args.input_image_dir else image_key_val
        rec["instruction"] = instruction
        op = rec.get("hc_pre_operation_type")
        rec["op"] = op or ""

    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(runner.run_one, r): r for r in to_process_records}
            for fut in as_completed(futures):
                r = futures[fut]
                try:
                    select_info = fut.result()
                except Exception as e:                                   # noqa: BLE001
                    log.error("%s 处理失败：%s", r["uid"], e)
                    select_info = {
                        "status": "error",
                        "error": "{0}: {1}".format(type(e).__name__, e),
                        "candidates": [],
                        "selected": None,
                    }
                    runner.bump("error")

                # 新增字段：r["select_info"]
                r["select_info"] = select_info
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                fout.flush()

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v)
                                     for k, v in sorted(runner.counts.items())))
    log.info("共调用生成 API %d 次", runner.n_gen_calls)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
