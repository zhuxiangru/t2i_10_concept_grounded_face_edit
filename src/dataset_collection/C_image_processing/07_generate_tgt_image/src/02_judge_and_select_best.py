# encoding=utf-8
"""读 target_image_info.candidates，全部判完，选分数最高的那张。

流程：
  1. 读 01 产出的 target_image_info.candidates（[{"image_id", "image_path"}, ...]）
  2. 全部判完
  3. 选 min_score 最高的那张
  4. 写进 select_edited_image_info

输出到 --output_file：原记录 + select_edited_image_info。**不删记录**

    python3 -m src.02_judge_and_select_best \\
        --input_file  .../01_.../hc_labeled.jsonl \\
        --input_image_dir .../images \\
        --min_short_side 1024 \\
        --min_aesthetic_clip 5.5 \\
        --min_aesthetic_portrait 6 \\
        --output_scan_root outputs/02_judge_and_select_best/<source_name> \\
        --output_file outputs/02_judge_and_select_best/.../hc_labeled.jsonl \\
        --min_score 7
"""
import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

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
    """检查记录是否有完整的 select_edited_image_info 字段"""
    if not isinstance(r, dict):
        return False
    if "select_edited_image_info" not in r:
        return False
    select_edited_image_info = r["select_edited_image_info"]
    if not isinstance(select_edited_image_info, dict):
        return False
    # select_edited_image_info 必须有 status 和 judged_candidates 字段
    return ("status" in select_edited_image_info and
            "judged_candidates" in select_edited_image_info and
            isinstance(select_edited_image_info["judged_candidates"], list))


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """拆分交集（已有且完整）和差集（待处理）

    返回：
      - has_complete: 在输入中、在输出中且字段完整的记录（用输出中的版本）
      - to_process: 需要处理的记录（用输入中的版本）
    """
    has_complete = []
    to_process = []

    for r in input_records:
        uid = r.get(uid_key)
        if not uid:
            to_process.append(r)
            continue

        existing = completed_uid2info_dict.get(uid)
        if existing and has_complete_field(existing):
            # 已有且完整，用输出文件中的版本
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整）
            to_process.append(r)

    return has_complete, to_process


# ---------------------------------------------------------------------------
# 跨 subset 去重
# ---------------------------------------------------------------------------

def load_subset_seen_uid2info_map(own_path, scan_root):
    if not scan_root:
        return {}

    seen_map = {}
    target_name = Path(own_path).name  # 用 own_path 提取目标文件名（如 hc_labeled.jsonl）

    for p in sorted(Path(scan_root).rglob(target_name)):
        n = n_skip = 0
        with open(p, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                # 冗余过滤（复制自 06/01-03 和 07/01，保持代码风格一致）：
                # filter_records 已经把不符合条件的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 select_edited_image_info 而把它们重新打回差集。
                # 但为了与其他步骤保持一致，这里仍然主动跳过 in_taxonomy=false 的记录。
                if not r.get("classify_info", {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1

        log.info("  读整个subset 产出 %s（收下 %d 条，跳过不在体系内的 %d 条，累计 %d 个键）",
                 p, n, n_skip, len(seen_map))

    return seen_map


def merge_and_deduplicate_uid_dicts(first_class_dict, second_class_dict):
    """
    合并两个 uid 字典并去重。
    如果存在相同的 uid，以 first_class_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict


# ---------------------------------------------------------------------------
# 筛选工具函数
# ---------------------------------------------------------------------------

def filter_records(input_records, min_short_side, min_aesthetic_clip, min_aesthetic_portrait):
    """按阈值筛选记录，返回 (满足条件的列表, 不满足条件的列表, 各类筛除统计)。
    不满足条件的记录原样保留，由调用方直接写出——输入多少条，输出就多少条。

    级联过滤：沿用 07/01 的 7 级（06 的 6 级 + forward_verdict != "pass"），
    07/02 再加自己的一级——candidates 为空的不判（01 生成全失败那种）。
    """
    passed_records = []
    filtered_out_records = []
    filter_stats = {
        "non_human": 0, "short_side": 0, "aesthetic_clip": 0,
        "not_in_taxonomy": 0, "not_portrait": 0, "aesthetic_portrait": 0,
        "forward_fail": 0, "no_candidates": 0
    }
    for r in input_records:
        if not r.get("label", {}).get("is_human_centric"):
            filter_stats["non_human"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            filter_stats["short_side"] += 1
            filtered_out_records.append(r)
        elif r.get("real_image_ref_info", {}).get("aesthetic_score", 0) < min_aesthetic_clip:
            filter_stats["aesthetic_clip"] += 1
            filtered_out_records.append(r)
        elif not r.get("classify_info", {}).get("in_taxonomy"):
            filter_stats["not_in_taxonomy"] += 1
            filtered_out_records.append(r)
        elif not r.get("image_info", {}).get("is_portrait"):
            filter_stats["not_portrait"] += 1
            filtered_out_records.append(r)
        elif r.get("image_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            filter_stats["aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        elif r.get("forward_info", {}).get("summary", {}).get("forward_verdict") != "pass":
            filter_stats["forward_fail"] += 1
            filtered_out_records.append(r)
        elif not extract_candidates(r):
            filter_stats["no_candidates"] += 1
            filtered_out_records.append(r)
        else:
            passed_records.append(r)

    log.info("阈值筛选：读入 %d 条", len(input_records))
    log.info("  非人像               砍 %6d", filter_stats["non_human"])
    log.info("  短边 < %-5d         砍 %6d", min_short_side, filter_stats["short_side"])
    log.info("  CLIP美学 < %-5.2f     砍 %6d", min_aesthetic_clip, filter_stats["aesthetic_clip"])
    log.info("  不在taxonomy体系内     砍 %6d", filter_stats["not_in_taxonomy"])
    log.info("  不是人像               砍 %6d", filter_stats["not_portrait"])
    log.info("  VLM美感 < %-5d        砍 %6d", min_aesthetic_portrait, filter_stats["aesthetic_portrait"])
    log.info("  forward判定fail        砍 %6d", filter_stats["forward_fail"])
    log.info("  没有候选图             砍 %6d", filter_stats["no_candidates"])
    log.info("  保留                 %6d (%.2f%%)", len(passed_records), len(passed_records) / max(len(input_records), 1) * 100)

    return passed_records, filtered_out_records, filter_stats


# ---------------------------------------------------------------------------
# 判定逻辑
# ---------------------------------------------------------------------------

def extract_candidates(rec):
    """取 01 写的候选图列表。

    01 的形状是 target_image_info = {"candidates": [{"image_id", "image_path"}, ...]}，
    见 01_collect_and_generate_candidates.py 的 process_one_record 返回值。
    只收有 image_path 的元素。
    """
    target_image_info = rec.get("target_image_info") or {}
    if not isinstance(target_image_info, dict):
        return []
    candidates = target_image_info.get("candidates")
    if not isinstance(candidates, list):
        return []
    return [c for c in candidates if isinstance(c, dict) and c.get("image_path")]
def _extract_instruction(rec):
    """提取指令字段：从 forward_info.summary.instruction 提取"""
    forward_info = rec.get("forward_info", {})
    summary = forward_info.get("summary", {})
    instruction = summary.get("instruction")

    if instruction and str(instruction).strip():
        return str(instruction).strip()

    return None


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


class SelectJudge:
    """判定所有候选图，选最高分"""

    def __init__(self, args, judge_one):
        self.a = args
        self.judge_one = judge_one
        self.counts = {}

    def bump(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

    def do_judge(self, uid, op, instruction, src_path, cand):
        """判一张。返回 {"image_id": ..., "status": ..., "min_score": ... 或 "error": ...}。

        判定报错有**两个**入口，都得当「没结算」：
          1. `res["error"]` 非空 —— judge_one 整体崩了（端点挂、超时那种）
          2. `aggregated.verdict == "errored"` / `min_score is None` ——
             judge_one 正常返回了，但里面写着「没评分」
        """
        t0 = time.time()
        image_id = cand["image_id"]
        img_path = cand["image_path"]

        try:
            res = self.judge_one(uid=uid, op=op,
                                 instruction=instruction,
                                 src_path=src_path, tgt_path=img_path,
                                 task_context=TASK_CONTEXT, verbose=False)
        except Exception as e:                                   # noqa: BLE001
            return {"image_id": image_id, "image_path": img_path, "status": "judge_crash",
                    "error": "{0}: {1}".format(type(e).__name__, e),
                    "elapsed_s": round(time.time() - t0, 1)}

        if res.get("error"):
            return {"image_id": image_id, "image_path": img_path, "status": "judge_error",
                    "error": str(res["error"])[:300],
                    "elapsed_s": round(time.time() - t0, 1)}

        agg = res.get("aggregated") or {}
        ms = agg.get("min_score")

        if ms is None or agg.get("verdict") == "errored":
            errs = agg.get("errored_rois") or []
            return {"image_id": image_id, "image_path": img_path, "status": "judge_error",
                    "error": "case not scored: {0}".format(
                        agg.get("notes") or agg.get("verdict") or "min_score is None"),
                    "n_errored_rois": len(errs),
                    "elapsed_s": round(time.time() - t0, 1)}

        return {"image_id": image_id, "image_path": img_path, "status": "judged",
                "verdict": agg.get("verdict"), "severity": agg.get("severity"),
                "min_score": ms, "min_score_dp": agg.get("min_score_dp"),
                "elapsed_s": round(time.time() - t0, 1)}

    def judge_and_select(self, rec, image_key, input_image_dir):
        """判定所有候选图，选最高分

        返回：select_edited_image_info = {
            "status": "accepted" / "exhausted" / "all_judge_failed" / "no_candidates" / "no_src" / "error",
            "judged_candidates": [{"image_id": ..., "image_path": ..., "judge": {...}}, ...],
            "selected": {"image_id": ..., "image_path": ..., "min_score": ...,
                         "verdict": ..., "severity": ...} 或 None,
        }
        """
        uid = rec.get("uid")
        image_key_val = rec.get(image_key)
        instruction = _extract_instruction(rec)
        op = rec.get("hc_pre_operation_type") or ""

        # 检查必要字段
        if not uid or not image_key_val or not instruction:
            log.warning("跳过记录 %s：缺 uid / %s / instruction", uid, image_key)
            self.bump("missing_field")
            return {
                "status": "error",
                "error": "缺必要字段",
                "judged_candidates": [],
                "selected": None,
            }

        src_path = str(Path(input_image_dir) / image_key_val) if input_image_dir else image_key_val

        # 检查源图
        if not Path(src_path).exists():
            self.bump("no_src")
            return {
                "status": "no_src",
                "error": "自然图 A 不在：{0}".format(src_path),
                "judged_candidates": [],
                "selected": None,
            }

        # 读 target_image_info.candidates（01 产出的候选图列表）
        valid_candidates = extract_candidates(rec)

        if not valid_candidates:
            self.bump("no_candidates")
            return {
                "status": "no_candidates",
                "error": "没有可判定的候选图",
                "judged_candidates": [],
                "selected": None,
            }

        # 判定所有候选图
        judged = []
        for cand in valid_candidates:
            judge_result = self.do_judge(uid, op, instruction, src_path, cand)
            judged.append({
                "image_id": cand["image_id"],
                "image_path": cand["image_path"],
                "judge": judge_result,
            })
            if judge_result["status"] == "judged":
                self.bump("judged:{0}".format(cand["image_id"]))
            else:
                self.bump("judge_error:{0}".format(cand["image_id"]))

        # 只保留成功判定的
        successfully_judged = [j for j in judged if j["judge"]["status"] == "judged"]

        # 选最高分
        selected = None
        status = "exhausted"

        if successfully_judged:
            # 按 min_score 降序排序，取第一个
            successfully_judged.sort(key=lambda x: x["judge"]["min_score"], reverse=True)
            best = successfully_judged[0]
            best_score = best["judge"]["min_score"]

            if best_score >= self.a.min_score:
                selected = {
                    "image_id": best["image_id"],
                    "image_path": best["image_path"],
                    "min_score": best_score,
                    "verdict": best["judge"]["verdict"],
                    "severity": best["judge"].get("severity"),
                }
                status = "accepted"
                self.bump("accepted:{0}".format(best["image_id"]))
                log.info("%s ✓ 选中 %s (min_score=%.1f)", uid, best["image_id"], best_score)
            else:
                # 所有图都低于阈值
                status = "exhausted"
                self.bump("exhausted")
                log.info("%s ✗ 全部低于阈值 (最高 %.1f < %d)", uid, best_score, self.a.min_score)
        else:
            # 所有判定都失败了
            status = "all_judge_failed"
            self.bump("all_judge_failed")
            log.warning("%s ✗ 所有候选图判定都失败", uid)

        return {
            "status": status,
            "judged_candidates": judged,
            "selected": selected,
        }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="读 target_image_info.candidates，全部判完，选分数最高的那张")
    ap.add_argument("--input_file", required=True, help="01 的产物 hc_labeled.jsonl（含 target_image_info）")
    ap.add_argument("--input_image_dir", default=None,
                    help="自然图 A 的目录；不给则把 --image_key 那个字段当完整路径")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--output_scan_root", default=None,
                    help="扫描其他 subset 的产出，跨 subset 去重")
    ap.add_argument("--output_file", required=True,
                    help="产出文件，原记录 + select_edited_image_info")

    # 阈值参数（级联过滤，必须与 06 / 07-01 跑的时候一致）
    ap.add_argument("--min_short_side", type=int, required=True,
                    help="图片短边下限（像素）。来自 05 步 real_image_ref_info.size.short_side")
    ap.add_argument("--min_aesthetic_clip", type=float, required=True,
                    help="CLIP 美学分下限（1-10）。来自 05 步 real_image_ref_info.aesthetic_score")
    ap.add_argument("--min_aesthetic_portrait", type=int, required=True,
                    help="06/02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑。来自 image_info.aesthetic_score")

    # 判定
    ap.add_argument("--judge_root", default=DEFAULT_JUDGE_ROOT,
                    help="sampling_and_filter 的根，import rubric_learning_v6 用")
    ap.add_argument("--min_score", type=int, default=7,
                    help="min-of-DP 分数线。7 = 严格 pass；5 = 连 border-pass 一起收")

    # 并发控制
    ap.add_argument("--workers", type=int, default=12,
                    help="外层：同时处理几条记录")

    args = ap.parse_args()

    # =====================================================================
    # 原子写入：先写到临时文件，最后 rename
    # =====================================================================
    timestamp = int(time.time())
    out_path_tmp = Path(f"{args.output_file}.tmp_{timestamp}")
    out_path_tmp.parent.mkdir(parents=True, exist_ok=True)

    log.info("临时输出文件: %s", out_path_tmp)
    log.info("最终输出文件: %s", args.output_file)

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录 ← %s", len(input_records), args.input_file)

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    log.info("读取输出文件已有记录...")
    completed_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file, "uid")
    log.info("输出文件已有 %d 条记录", len(completed_uid2info_dict.keys()))
    # 2.2 读取跨 subset 已有记录
    log.info("读取输出文件跨 subset 已有记录...")
    subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    log.info("输出文件跨 subset 已有 %d 条记录", len(subset_seen_uid2info_dict.keys()))
    # 2.3 合并
    all_seen_uid2info_dict = merge_and_deduplicate_uid_dicts(
        first_class_dict=completed_uid2info_dict,
        second_class_dict=subset_seen_uid2info_dict)
    # 2.4 拆分交集/差集
    has_complete, to_process = split_has_complete_and_todo(input_records, all_seen_uid2info_dict, "uid")
    log.info("需要处理 %d 条记录", len(to_process))
    # 2.5 【写文件】写入交集
    log.info("写入交集（已有且完整的记录）...")
    write_new_jsonl_file(out_path_tmp, has_complete)
    log.info("已写入交集 %d 条", len(has_complete))

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足的原样写出
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process,
        args.min_short_side,
        args.min_aesthetic_clip,
        args.min_aesthetic_portrait,
    )
    # 3.2 【写文件】筛掉的原样写出
    log.info("写入没有通过筛选的记录 ...")
    append_new_jsonl_file(out_path_tmp, filtered_out_records)
    log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))

    # =====================================================================
    # 原子写入：rename 临时文件到最终文件
    # =====================================================================
    log.info("正在将临时文件重命名为最终文件...")
    os.replace(str(out_path_tmp), args.output_file)
    log.info("✓ 完成：%s", args.output_file)

    # 3.3 处理真-差集（边判定边追加写入，防止中途中断丢失数据）
    # 初始化 judge
    judge_one = load_judge(args.judge_root)
    selector = SelectJudge(args, judge_one)

    n_error = 0

    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(selector.judge_and_select, r, args.image_key, args.input_image_dir): r
                       for r in passed_records}
            for i, fut in enumerate(as_completed(futures), 1):
                r = futures[fut]
                try:
                    select_edited_image_info = fut.result()
                except Exception as e:                                   # noqa: BLE001
                    n_error += 1
                    log.error("[%d/%d] %s 处理失败：%s", i, len(passed_records), r["uid"], e)
                    select_edited_image_info = {
                        "status": "error",
                        "error": "{0}: {1}".format(type(e).__name__, e),
                        "judged_candidates": [],
                        "selected": None,
                    }
                    selector.bump("error")

                # 新增字段：r["select_edited_image_info"]
                r["select_edited_image_info"] = select_edited_image_info

                # 【写文件】不论成功失败都写，保证「不删记录」
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                fout.flush()

    log.info("→ %s", args.output_file)
    log.info("统计：%s", " / ".join("{0}={1}".format(k, v)
                                     for k, v in sorted(selector.counts.items())))
    log.info("失败 %d 条", n_error)
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             len(has_complete) + len(filtered_out_records) + len(passed_records),
             len(has_complete), len(filtered_out_records), len(passed_records))
    if len(input_records) == len(has_complete) + len(filtered_out_records) + len(passed_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
