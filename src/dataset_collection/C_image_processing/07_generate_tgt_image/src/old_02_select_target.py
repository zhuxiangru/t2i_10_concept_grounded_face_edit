# encoding=utf-8
"""给每条记录挑出一张**判过且合格**的 A'：候选阶梯 + 质量判定 + 判不过就重生成。

阶梯顺序是固定的，先便宜的后贵的：

    1. edited_ref    数据集自带那张下载图（nano-banana）      不花钱
    2. source_hash   我们以前用 gpt-image-2 生成过的那张      不花钱
    3. gen1..genN    现在调 gpt-image-2 生成（默认最多 3 次）   要花钱

每一档都要过 `judge_one`（rubric_learning_v6 那套 ROI 级判定）。**头一个判过的
就赢**，记录进 `selected_images.jsonl`（含图在池子里的绝对路径），后面的档一律不再试。
两个池子那档判不过不消耗生成次数 —— 它们本来就是白捡的。

新生成的图直接落进池子（`--gen_pool_dir/<uid>/gen<N>.png`），不再复制一份到本地。
`selected_images.jsonl` 记录的是池子里的原路径，下游按路径取图。

所以最多判 2 + N 次（默认 5 次）。全判不过就跳过这条记录，`targets.jsonl` 里
`done = "exhausted"`，`attempted_paths` 记下所有试过的图的地址。

--- 判定用哪条指令 -----------------------------------------------------------

`--instruction_key`，默认 `fix_info.instruction` —— 和生成用的是**同一条**，
不给第二个参数，免得两边漂移。

这条指令是 06 的 03 改写后的 forward。池子里那两张图实际执行的是 pico 原句
（`instructions[0]`），所以**改写幅度大的池子图会被判掉**。这是有意的：下游
训练用的反向指令 `verify_info.instruction` 是照 `fix_info.instruction` 推的，
图必须和它对得上，不然反向指令描述的就不是这张图。

--- 报错 ≠ 判失败（这是最容易踩的一处）---------------------------------------

实测 `reverified_pass_v6.jsonl` 7291 条里有 4763 条（65%）是
`Phase A failed: All Detector runs failed` —— 端点挂了，不是图不合格。

判定报错有两个入口：`res["error"]` 非空（整体崩了），以及 `aggregated.verdict
== "errored"` / `min_score is None`（正常返回但里面写着「没评分」—— judge 那边
只要有一个 ROI 出错就整个 case 不打分）。**两个都不消耗次数**。

**判定报错不消耗任何次数**，也不触发重新生成：那一档留在「没结算」状态，
这条记录当次直接停下，等下次重跑。否则赶上一次端点抖动，就会白白多调一堆
图像生成去重生本来没问题的图。生成侧同理：429 / 5xx / 超时算没结算留着重跑，
4xx（内容策略拒绝那种）算永久失败、结算掉不再重试。

--- 断点续传 ---------------------------------------------------------------

读 `targets.jsonl`（append，同 uid 最后一行为准）：

  done == "accepted"   → 跳过
  done == "exhausted"  → 跳过（阶梯走完了还是没合格的）
  其它                 → 从第一个「没结算」的档接着走

每判完 / 生成完一档就写一行，中途被 kill 最多丢一档，不会重复付钱。
池子里的 gen<N>.png 已经在盘上的话直接判、不重新生成。

    python3 -m src.select_target \\
        --input_file .../hc_labeled.jsonl --input_image_dir .../images \\
        --output_dir outputs/pico-banana-400k/pico/sft \\
        --gen_pool_dir .../generated_image_pool/pico-banana-400k/sft/attempts/generator/gpt-image-2/round0/png \\
        --gen_concurrency 1 --judge_concurrency 12
"""
import argparse
import json
import logging
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from tqdm import tqdm

from .generate_targets import (DEFAULT_API_KEY, DEFAULT_BASE_URL, DEFAULT_MODEL,
                               DEFAULT_TIMEOUT, RETRY_STATUSES,
                               append_jsonl, generate_one)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# judge 那套代码在另一个项目下，import 得先把它的根加进 sys.path
DEFAULT_JUDGE_ROOT = ("/home/featurize/work/t2i_10_concept_grounded_face_edit/"
                      "src/verifier_skill_refinement/sampling_and_filter")

POOL_SLOTS = ("edited_ref", "source_hash")
TASK_CONTEXT = "precision_edit"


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


# --------------------------------------------------------------------------
# 输入：记录 + 两个池子的索引 + 上次跑到哪
# --------------------------------------------------------------------------

def load_records(input_file, image_key, image_dir, instruction_key):
    """读 06 的产物，归一成这一步要的样子。

    op 取 `hc_pre_operation_type` —— 就是当初喂给 sampling_and_filter 的
    `_operation_type`（见 hc_rule_filter.py），词表和 judge 认的 12 类完全对上。
    multi-turn 那批是关键词命中进来的（`hc_verdict = "pending"`），这个字段是
    None，只能传空串：op 只喂 3 个 override 分支和 stylize hint，空串不会崩，
    少的是那几条豁免规则。记 `op_missing` 留个痕，别当成"判过就等价"。
    """
    out = []
    for i, line in enumerate(open(input_file, encoding="utf-8"), 1):
        if not line.strip():
            continue
        rec = json.loads(line)
        uid = rec.get("uid")
        name = rec.get(image_key)
        instruction = _dig(rec, instruction_key)
        if not uid or not name or not str(instruction or "").strip():
            log.warning("跳过第 %d 行：缺 uid / %s / %s", i, image_key, instruction_key)
            continue
        op = rec.get("hc_pre_operation_type")
        out.append({
            "uid": uid,
            "src_path": str(Path(image_dir) / name) if image_dir else name,
            "instruction": instruction,
            "op": op or "",
            "op_missing": not op,
        })
    log.info("读入 %d 条记录 ← %s", len(out), input_file)
    return out


def load_pool_candidates(state_dir):
    """{uid: {slot: 池子里那张图的路径}}，来自 pipeline_state/reuse_<slot>.jsonl。

    那两步只写索引不复制图，所以这里拿到的是池子里的原路径 —— judge 直接读它，
    通过了才写进 selected_images.jsonl。索引文件缺了就当这个池子一张都没有（照样
    能跑，只是所有记录都得自己生成）。
    """
    cands = {}
    for slot in POOL_SLOTS:
        f = Path(state_dir) / "reuse_{0}.jsonl".format(slot)
        if not f.exists():
            log.warning("没有 %s —— %s 这个池子当空的算", f.name, slot)
            continue
        n = 0
        for line in open(f, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("pool_path"):
                cands.setdefault(r["uid"], {})[slot] = r["pool_path"]
                n += 1
        log.info("池子索引 %-12s: %d 条有图", slot, n)
    return cands


def load_state(targets_path):
    """{uid: 上次的状态}。append 写的，同 uid 最后一行为准。"""
    state = {}
    if not Path(targets_path).exists():
        return state
    for line in open(targets_path, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            state[r["uid"]] = r
    log.info("续传：targets.jsonl 里已有 %d 条", len(state))
    return state


# --------------------------------------------------------------------------
# 阶梯
# --------------------------------------------------------------------------

def settled_slots(st):
    """已经结算掉的档 —— 判过了（不管过没过）、池子里没有、或生成被永久拒。

    没结算的是「报错待重跑」那种：判定报错、429、超时。这类不消耗次数。
    """
    return {a["slot"] for a in st.get("attempts", [])
            if a["status"] in ("judged", "absent", "gen_rejected")}


def next_slot(st, max_gen):
    """下一个该试的档，都结算完了返回 None（= exhausted）。"""
    settled = settled_slots(st)
    for slot in POOL_SLOTS:
        if slot not in settled:
            return slot
    for i in range(1, max_gen + 1):
        if "gen{0}".format(i) not in settled:
            return "gen{0}".format(i)
    return None


def is_permanent_gen_failure(res):
    """4xx（内容策略拒绝那种）永久失败；429 / 5xx / 超时算没结算，留着重跑。"""
    if res.get("status") != "http_error":
        return False
    code = res.get("http_code")
    return isinstance(code, int) and 400 <= code < 500 and code != 429 \
        and code not in RETRY_STATUSES


def record_selected(selected_path, uid, img, slot, score):
    """把判过合格的 A' 写进 selected_images.jsonl（append）。

    图留在池子原路径，不复制。下游按 pool_path 取图。
    """
    selected_path.parent.mkdir(parents=True, exist_ok=True)
    entry = json.dumps({
        "uid": uid, "pool_path": str(img),
        "accepted_from": slot, "min_score": score,
    }, ensure_ascii=False) + "\n"
    with selected_path.open("a", encoding="utf-8") as f:
        f.write(entry)


class Runner(object):
    """一条记录走一遍阶梯。判定按 --judge_concurrency 条并行，生成另有一道闸。

    两个数不一样：判定是纯花时间（p50 ~184 s），并发开大只是多占带宽；生成
    要花钱，而且它在阶梯里是**判定的下游** —— 这一张判不过才生成下一张，
    所以并发默认 1，开大只会让同一条记录的后几张白生成出来又被判掉。
    """

    def __init__(self, args, judge_one, cands, state, paths):
        self.a = args
        self.judge_one = judge_one
        self.cands = cands
        self.state = state
        self.p = paths
        self.gen_gate = threading.Semaphore(args.gen_concurrency)
        self.counts = {}
        self.n_gen_calls = 0
        self.lock = threading.Lock()

    def bump(self, key):
        with self.lock:
            self.counts[key] = self.counts.get(key, 0) + 1

    def n_accepted(self):
        """进度条要读，得上锁 —— 不然和 bump 撞上会 RuntimeError。"""
        with self.lock:
            return sum(v for k, v in self.counts.items()
                       if k.startswith("accepted:"))

    # ---- 一档 ----

    def do_generate(self, rec, slot):
        """生成 <gen_pool_dir>/<uid>/gen<N>.png。盘上已经有了就不重新花钱。

        ⚠ 复用只认路径、不认指令。所以 06 改了 fix_info.instruction 之后，光挖
        targets.jsonl 不够 —— 那些 uid 会从 gen1 重来，在盘上捡到旧指令生成的图
        当新指令的结果，不花钱、不报错、产出里看不出来。挖状态时必须同步把这些
        uid 目录移出 png/（2026-08-29 隔离了 85 个 uid / 183 张，见 scripts/run.sh）。
        """
        out = self.p["gen_pool_dir"] / rec["uid"] / "{0}.png".format(slot)
        if out.exists() and out.stat().st_size > 0:
            return out, None
        out.parent.mkdir(parents=True, exist_ok=True)
        with self.gen_gate:
            res = generate_one(rec, out, self.a.base_url, self.a.api_key,
                               self.a.model, self.a.size, self.a.timeout,
                               self.a.max_retries)
        with self.lock:
            self.n_gen_calls += 1
        res = dict(res, slot=slot)
        append_jsonl(self.p["manifest"], res)
        if res.get("status") != "ok":
            append_jsonl(self.p["errors"], res)
            return None, res
        return out, None

    def do_judge(self, rec, slot, img):
        """判一张。返回写进 attempts 的那条 dict。

        判定报错有**两个**入口，都得当「没结算」：
          1. `res["error"]` 非空 —— judge_one 整体崩了（端点挂、超时那种）
          2. `aggregated.verdict == "errored"` / `min_score is None` ——
             judge_one 正常返回了，但里面写着「没评分」

        第二个入口容易漏。judge_one.py:748 的原则是「信息不完整时绝不打分」：
        只要有**一个** ROI 出错，整个 case 就 `verdict="errored"`、`min_score=None`。
        当成「判过没通过」就等于花钱生成一张、判定自己挂了、我们记成这张不行，
        再花钱生成下一张。
        """
        t0 = time.time()
        try:
            res = self.judge_one(uid=rec["uid"], op=rec["op"],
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
        append_jsonl(self.p["judge_detail"], {
            "uid": rec["uid"], "slot": slot, "tgt_path": str(img),
            "instruction": rec["instruction"], "op": rec["op"],
            "aggregated": agg,
        })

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
                "passed": bool(ms >= self.a.min_score),
                "elapsed_s": round(time.time() - t0, 1)}

    # ---- 一条记录 ----

    def run(self, rec):
        uid = rec["uid"]
        st = self.state.get(uid) or {
            "uid": uid, "op": rec["op"], "op_missing": rec["op_missing"],
            "instruction": rec["instruction"], "src_path": rec["src_path"],
            "attempts": [], "attempted_paths": [], "accepted": None,
            "accepted_from": None, "done": None,
        }

        if not Path(rec["src_path"]).exists():
            st["done"] = "no_src"
            st["error"] = "自然图 A 不在：{0}".format(rec["src_path"])
            append_jsonl(self.p["targets"], st)
            self.bump("no_src")
            return st

        while True:
            slot = next_slot(st, self.a.max_gen)
            if slot is None:
                st["done"] = "exhausted"
                self.bump("exhausted")
                break

            # 这一档的图从哪来
            if slot in POOL_SLOTS:
                path = (self.cands.get(uid) or {}).get(slot)
                if not path or not Path(path).exists():
                    st["attempts"].append({"slot": slot, "status": "absent",
                                           "why": "池子里没有"})
                    append_jsonl(self.p["targets"], st)
                    continue
                img = Path(path)
            else:
                img, gen_err = self.do_generate(rec, slot)
                if img is None:
                    permanent = is_permanent_gen_failure(gen_err)
                    st["attempts"].append({
                        "slot": slot,
                        "status": "gen_rejected" if permanent else "gen_error",
                        "error": str(gen_err.get("error"))[:300],
                        "http_code": gen_err.get("http_code"),
                    })
                    append_jsonl(self.p["targets"], st)
                    self.bump("gen_rejected" if permanent else "gen_error")
                    if permanent:
                        continue      # 这一档废了，换下一档
                    st["done"] = None  # 端点抖动，整条留着重跑
                    break

            att = self.do_judge(rec, slot, img)
            st["attempts"].append(att)
            if att["path"] not in st["attempted_paths"]:
                st["attempted_paths"].append(att["path"])

            if att["status"] != "judged":
                # 判定报错：不算次数、不重生成，这条停下等重跑
                self.bump(att["status"])
                st["done"] = None
                append_jsonl(self.p["targets"], st)
                break

            if att["passed"]:
                record_selected(self.p["selected"], uid, img, slot, att["min_score"])
                st["accepted"] = str(img)
                st["accepted_from"] = slot
                st["done"] = "accepted"
                self.bump("accepted:" + slot)
                append_jsonl(self.p["targets"], st)
                break

            self.bump("rejected:" + slot)
            append_jsonl(self.p["targets"], st)

        if st["done"] == "exhausted":
            append_jsonl(self.p["targets"], st)
        return st


# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="候选阶梯 + 质量判定，给每条记录挑一张判得过的 A'")
    ap.add_argument("--input_file", required=True, help="06 的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", default=None,
                    help="自然图 A 的目录；不给则把 --image_key 那个字段当完整路径")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--instruction_key", default="fix_info.instruction",
                    help="生成和判定共用这一条。必须是 forward（A → A'），"
                         "不是 verify_info.instruction 那条反向指令")
    ap.add_argument("--output_dir", required=True,
                    help="产出根目录；--selected_file / --state_dir 未给时从这里推导")
    ap.add_argument("--selected_file", default=None,
                    help="核心产出：判过合格的 A' 写在这里，每行 "
                         "{uid, pool_path, accepted_from, min_score}。"
                         "默认 <output_dir>/selected_images.jsonl")
    ap.add_argument("--state_dir", default=None,
                    help="中间产物目录：targets.jsonl、judge_detail.jsonl、"
                         "reuse_*.jsonl 都落这里。默认 <output_dir>/pipeline_state")
    ap.add_argument("--gen_pool_dir", required=True,
                    help="新生成图落盘的 png 目录，如 "
                         ".../generated_image_pool/pico-banana-400k/sft/"
                         "attempts/generator/gpt-image-2/round0/png。"
                         "每条记录生成的图落在 <gen_pool_dir>/<uid>/gen<N>.png")
    # 判定
    ap.add_argument("--judge_root", default=DEFAULT_JUDGE_ROOT,
                    help="sampling_and_filter 的根，import rubric_learning_v6 用")
    ap.add_argument("--min_score", type=int, default=7,
                    help="min-of-DP 分数线。7 = 严格 pass（border-pass 也算不过）；"
                         "5 = 连 border-pass 一起收")
    ap.add_argument("--judge_concurrency", type=int, default=12,
                    help="外层：同时判几条记录。实际压到端点的是它乘以内层 "
                         "worker 数，见 --max_inflight")
    ap.add_argument("--judge_workers", type=int, default=0,
                    help="内层：每条记录内部 judge 开几个 worker（Phase C 每 ROI "
                         "一个）。0 = 按 --max_inflight 自动算；>0 = 写死不自动算")
    ap.add_argument("--max_inflight", type=int, default=36,
                    help="判定请求的总在飞预算 = 外层 x 内层。端点在高压下返回过 "
                         "500，所以这是常量预算不是越大越好。默认 36 = 老的 12x3")
    ap.add_argument("--max_judge_workers", type=int, default=12,
                    help="内层自动算时的上限。judge 那边单条记录的 ROI 数有限，"
                         "开过头是空槽位")
    # 生成
    ap.add_argument("--max_gen", type=int, default=3, help="自己生成最多几次")
    ap.add_argument("--gen_concurrency", type=int, default=1,
                    help="同时生成几张。默认 1：生成是判定的下游（判不过才生成"
                         "下一张），开大只会让同一条记录的后几张白生成又被判掉")
    ap.add_argument("--base_url", default=DEFAULT_BASE_URL)
    ap.add_argument("--api_key", default=os.environ.get("OPENAI_API_KEY", DEFAULT_API_KEY))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--size", default="auto",
                    help="auto = 跟随原图长宽比。写死画幅等于给 A' 附加一个"
                         "我们没在指令里说的编辑")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--max_retries", type=int, default=3)
    ap.add_argument("--start_idx", type=int, default=0,
                    help="只做 [start_idx, end_idx) 这一段（按输入文件的行序）")
    ap.add_argument("--end_idx", type=int, default=0, help="0 = 做到末尾")
    ap.add_argument("--sample_n", type=int, default=0,
                    help="从**待处理**里随机抽这么多条做，0 = 全做。放量前先抽一小批"
                         "人工看，避免整批跑完才发现要重来。在 start/end 之后生效")
    ap.add_argument("--sample_seed", type=int, default=0,
                    help="抽样种子。固定住是有意的：同一份输入重跑抽到同一批，"
                         "「上次看着还行」和「这次不行」才可比。想换一批就换种子")
    ap.add_argument("--allow_unjudged_images", action="store_true",
                    help="盘上的生成图缺判定记录时，默认**当场报错退出**。"
                         "复用旧图只认路径不认指令，孤儿图会被静默当成本轮结果用掉。"
                         "加这个开关才允许照旧复用")
    args = ap.parse_args()

    if not args.api_key:
        log.error("没有 API key：设 OPENAI_API_KEY 或填 src/config.py 的 GPT_IMAGE_API_KEY")
        return 2

    output_dir  = Path(args.output_dir)
    state_dir   = Path(args.state_dir)  if args.state_dir  else output_dir / "pipeline_state"
    selected    = Path(args.selected_file) if args.selected_file else output_dir / "selected_images.jsonl"
    gen_pool_dir = Path(args.gen_pool_dir)
    round0_dir  = gen_pool_dir.parent   # .../round0/

    paths = {
        "gen_pool_dir": gen_pool_dir,
        "selected":     selected,
        "targets":      state_dir / "targets.jsonl",
        "judge_detail": state_dir / "judge_detail.jsonl",
        "manifest":     round0_dir / "manifest.jsonl",
        "errors":       round0_dir / "errors.jsonl",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    gen_pool_dir.mkdir(parents=True, exist_ok=True)

    log.info("=" * 60)
    log.info("input:         %s", args.input_file)
    log.info("images from:   %s / <%s>", args.input_image_dir, args.image_key)
    log.info("instruction:   %s（生成和判定共用）", args.instruction_key)
    log.info("selected_file: %s  ← 核心产出", selected)
    log.info("state_dir:     %s  ← 中间产物", state_dir)
    log.info("gen_pool_dir:  %s", gen_pool_dir)
    log.info("阶梯:          %s + gen1..gen%d（最多判 %d 次）",
             " → ".join(POOL_SLOTS), args.max_gen, len(POOL_SLOTS) + args.max_gen)
    log.info("分数线:        判定给每个检查点打 0~10 分，取最低那个，>= %d 才收",
             args.min_score)
    log.info("同时生成:      %d 张图（另一道闸，和判定那边互不影响）",
             args.gen_concurrency)
    log.info("这次做:        第 %d 条起，到 %s",
             args.start_idx, args.end_idx if args.end_idx > 0 else "末尾")
    log.info("model:         %s @ %s", args.model, args.base_url)
    log.info("=" * 60)

    # 先算出 pending 再 load_judge —— judge_one.py 是**模块级**读 JUDGE_WORKERS 的
    # （`JUDGE_WORKERS = int(os.environ.get(...))` 在 import 时就定死了），
    # 所以环境变量必须在 import 之前设好，而设多少又取决于有几条待判。
    records = load_records(args.input_file, args.image_key,
                           args.input_image_dir, args.instruction_key)
    if args.end_idx > 0:
        records = records[args.start_idx:args.end_idx]
    elif args.start_idx:
        records = records[args.start_idx:]

    cands = load_pool_candidates(state_dir)
    state = load_state(paths["targets"])

    pending = [r for r in records
               if (state.get(r["uid"]) or {}).get("done") not in ("accepted", "exhausted")]
    n_skip = len(records) - len(pending)
    log.info("待处理 %d 条（跳过 %d 条已经定了的）", len(pending), n_skip)

    # 抽样在**扣掉已定的之后**做 —— 抽之前扣，配额才全花在真要干的活上。
    # 反过来先抽后扣，抽中已经定了的那部分白占名额，说"跑 20 条"实际只跑了几条。
    # 按 uid 排序再抽，不吃输入文件的行序：换个种子是换一批样本，重排输入不是。
    if args.sample_n and len(pending) > args.sample_n:
        by_uid = sorted(pending, key=lambda r: r["uid"])
        picked = set(random.Random(args.sample_seed).sample(
            [r["uid"] for r in by_uid], args.sample_n))
        pending = [r for r in pending if r["uid"] in picked]
        log.info("随机抽 %d 条做（种子 %d）—— 剩下的不动，看完再放量",
                 len(pending), args.sample_seed)

    if not pending:
        log.info("没活干。")
        return 0

    # ---- 开跑前的闸：盘上的生成图必须都有判定记录 ----
    # 「有图必有分」。do_generate 复用旧图只认路径不认指令，所以一张没有判定
    # 记录的图躺在 <gen_pool_dir>/<uid>/gen<N>.png，重跑时会被静默捡起来当成
    # 这一轮的结果 —— 不花钱、不报错、产出里看不出来。
    #
    # 孤儿图从哪来：生成和判定之间没有原子性。do_generate 落盘、进程被 Ctrl-C
    # 或超时打断，这次 attempt 就没进 targets.jsonl，图成了孤儿。2026-08-31
    # 查出 4 张这样的（241144/gen2、241393/gen3、242052/gen2、243582/gen1，
    # 全是 done=None 的半路记录）。
    #
    # 只查**待处理**这批的 uid：已经结算的不会再走阶梯，它们目录下多出来的图
    # 碰不到（那种是别的问题，不在这一步管）。
    orphans = []
    judged_pairs = set()
    if paths["judge_detail"].exists():
        for line in open(paths["judge_detail"], encoding="utf-8"):
            if line.strip():
                jr = json.loads(line)
                judged_pairs.add((jr.get("uid"), jr.get("slot")))
    for r in pending:
        d = paths["gen_pool_dir"] / r["uid"]
        if not d.is_dir():
            continue
        for img in sorted(d.glob("gen*.png")):
            if (r["uid"], img.stem) not in judged_pairs:
                orphans.append(img)
    if orphans:
        log.error("盘上有 %d 张生成图没有判定记录 —— 这一步会静默把它们当成本轮"
                  "结果用掉：", len(orphans))
        for p in orphans[:20]:
            log.error("    %s", p)
        if len(orphans) > 20:
            log.error("    …… 还有 %d 张", len(orphans) - 20)
        if not args.allow_unjudged_images:
            log.error("")
            log.error("要么补判（判定结果会写进 judge_detail.jsonl），要么把这些图"
                      "移出 png/ 隔离掉。")
            log.error("确认就是要让它们被复用，加 --allow_unjudged_images。")
            return 1
        log.warning("--allow_unjudged_images：照旧复用这 %d 张，判定记录仍然缺着",
                    len(orphans))

    # ---- 并发：总在飞请求数是预算，两层分配 ----
    # 判定的并发是两层相乘的：外层 N 条记录同时判，每条内部 judge 自己再开 W 个
    # worker（Phase C 每个 ROI 一个），实际压到端点上的是 N x W。
    # 端点在高压下返回过 500，所以 N x W 是常量预算（--max_inflight），不是越大越好。
    #
    # 待判条数少于 --judge_concurrency 时，外层那些槽位是空的 —— 把省下的预算
    # 转给内层，单条记录的墙钟时间能明显下来（Phase C 曾占 case 延迟的 61%）。
    # 只跑 1 条时尤其明显：N=1，W 可以一路开到上限。
    n_outer = min(args.judge_concurrency, len(pending))
    if args.judge_workers > 0:
        n_inner = args.judge_workers                    # 手动指定，不自动算
    else:
        n_inner = max(3, min(args.max_judge_workers, args.max_inflight // n_outer))
    os.environ["JUDGE_WORKERS"] = str(n_inner)          # 必须在 load_judge 之前

    log.info("同时判:        %d 条记录 x 每条 %d 个 worker = 约 %d 个判定请求在飞",
             n_outer, n_inner, n_outer * n_inner)
    if args.judge_workers <= 0 and n_outer < args.judge_concurrency:
        log.info("               （待判只有 %d 条，外层用不满 %d，省下的预算给了内层）",
                 len(pending), args.judge_concurrency)

    judge_one = load_judge(args.judge_root)

    runner = Runner(args, judge_one, cands, state, paths)
    with ThreadPoolExecutor(max_workers=n_outer) as pool:
        futures = [pool.submit(runner.run, r) for r in pending]
        with tqdm(total=len(pending), desc="select", unit="rec",
                  dynamic_ncols=True, smoothing=0.05) as bar:
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as e:                            # noqa: BLE001
                    log.error("record failed: %s: %s", type(e).__name__, e)
                bar.update(1)
                bar.set_postfix(ok=runner.n_accepted())

    log.info("=" * 60)
    n_ok = runner.n_accepted()
    log.info("合格 %d / %d 条", n_ok, len(pending))
    for k in sorted(runner.counts):
        log.info("  %-24s %d", k, runner.counts[k])
    log.info("图像生成调用 %s %d 次", args.model, runner.n_gen_calls)
    log.info("→ %s", paths["selected"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
