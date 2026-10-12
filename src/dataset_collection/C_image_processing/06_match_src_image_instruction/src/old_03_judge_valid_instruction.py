# encoding=utf-8
"""读图 + 读指令，判这条编辑在这张图上能不能落地。要开 VLM。

判两件事，逐个编辑点报：
  1. **grounded** —— 指令说 "the speaker's right hand"，图里得真有这个人、
     右手真没被挡住。（依赖指令文本）
  2. **区域够不够编** —— 那块区域在图里的哪儿、多大、撑不撑得起这个类别，
     符不符合 TAXONOMY 的 input_requirements。（依赖 01 划的类别）

两件事并在同一个 grounding[] 数组里，不并排放两个数组 —— 它们本来就是同一个
列表（都是一个体系点一条，条数一样），分开写等于把 category/subcategory 写两遍。

第 2 件事一度挪去 02，现在挪回来了：它依赖类别 → 依赖指令，是记录级的，
而 02 已经改成纯图片级（按图去重，41% 的记录共图），留在那儿就去不了重。

位置和大小要**用话说**，不要 bbox —— 坐标和百分比模型基本靠编。同理只问要求、
不问景别：让模型从 close-up / half-body / full-body 里挑标签的那版实测 5 条全判
half-body、全 ok，从没拒过谁。

只查 01 判定在体系内的那些编辑点。multi-turn 父记录挂 6 步，其中扩边、裁剪、
换讲台不是我们关心的编辑 —— 不拿它们去问图。

不许只回一个总 pass/fail。fail 时要指名道姓说哪个对象找不到、哪块区域太小，
04 才知道该改哪里。

**筛选规则**：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，
    不调 VLM 直接原样写出（不加 judge_info）
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_aesthetic_portrait 的，跳过

输出到 --output_file：原记录 + judge_info。**不删记录**，fail 的留给 04 去修，
判定看 judge_info.verdict；没有 judge_info 就是上一步没过、这一步跳过了。

    python3 -m src.03_judge_valid_instruction \
        --input_file       outputs/02_judge_image_quality/.../hc_labeled.jsonl \
        --image_key        real_image_ref \
        --input_image_dir  .../pico_download/outputs/source_images \
        --min_short_side 512 \
        --min_aesthetic_clip 5.0 \
        --min_aesthetic_portrait 6 \
        --output_file      outputs/03_judge_valid_instruction/.../hc_labeled.jsonl
"""
import argparse
import copy
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import JUDGE_VALID_INSTRUCTION_PROMPT, TAXONOMY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ENGINE = "gpt-5.4"


# ---------------------------------------------------------------------------
# JSONL 工具函数（与 01 共享同一套约定）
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
    """检查本步骤新增字段是否完整"""
    # 新增字段：r["judge_info"]
    judge_info = r.get("judge_info")
    if not judge_info or not isinstance(judge_info, dict):
        return False
    # 必须有 verdict 和 grounding
    if "verdict" not in judge_info or "grounding" not in judge_info:
        return False
    return True


def split_has_complete_and_todo(input_records, completed_uid2info_dict, uid_key="uid"):
    """根据已有记录比对并校验字段完整性，拆分为交集（已有且完整）和差集（待处理）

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
# 筛选工具函数
# ---------------------------------------------------------------------------
def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_aesthetic_portrait):
    """筛选满足阈值的记录

    03 的筛选条件：
      - is_human_centric = True（布尔值，来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（01 的分类结果）
      - is_portrait = True（02 的图片质量判断）
      - aesthetic_score >= min_aesthetic_portrait（02 的美感分）

    返回：
      - passed_records: 满足所有条件的记录
      - filtered_out_records: 不满足条件的记录（原样）
      - filter_stats: 统计信息 dict
    """
    passed_records = []
    filtered_out_records = []
    stats = {
        "total": len(input_records), "fail_human_centric": 0, "fail_short_side": 0, "fail_aesthetic_clip": 0,
        "fail_in_taxonomy": 0, "fail_is_portrait": 0, "fail_aesthetic_portrait": 0, "passed": 0,
    }

    for r in input_records:
        # 检查 is_human_centric（布尔值，来自 label）
        if "label" not in r or "is_human_centric" not in r["label"] or not r["label"]["is_human_centric"]:
            stats["fail_human_centric"] += 1
            filtered_out_records.append(r)
        # 检查 short_side（从 real_image_ref_info.size 读取）
        elif r.get("real_image_ref_info", {}).get("size", {}).get("short_side", 0) < min_short_side:
            stats["fail_short_side"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_clip
        elif r.get("real_image_ref_info", {}).get("aesthetic_score", 0) < min_aesthetic_clip:
            stats["fail_aesthetic_clip"] += 1
            filtered_out_records.append(r)
        # 检查 in_taxonomy（01 的分类结果）
        elif not (r.get("classify_info") or {}).get("in_taxonomy"):
            stats["fail_in_taxonomy"] += 1
            filtered_out_records.append(r)
        # 检查 is_portrait（02 的判断）
        elif not (r.get("image_info") or {}).get("is_portrait"):
            stats["fail_is_portrait"] += 1
            filtered_out_records.append(r)
        # 检查 aesthetic_portrait（02 的美感分）
        elif r.get("image_info", {}).get("aesthetic_score", 0) < min_aesthetic_portrait:
            stats["fail_aesthetic_portrait"] += 1
            filtered_out_records.append(r)
        else:
            stats["passed"] += 1
            passed_records.append(r)

    log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美感 %d，分类 %d，肖像判断 %d，VLM美感 %d）",
             stats["passed"], len(filtered_out_records), stats["fail_human_centric"], 
             stats["fail_short_side"], stats["fail_aesthetic_clip"], stats["fail_in_taxonomy"],
             stats["fail_is_portrait"], stats["fail_aesthetic_portrait"])
    
    return passed_records, filtered_out_records, stats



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
                # 冗余过滤（复制自 01，在 03 里不影响正确性但也不必要）：
                # filter_records 已经把 in_taxonomy=false 的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 judge_info 而把它们重新打回差集。
                if not (r.get("classify_info") or {}).get("in_taxonomy"):
                    n_skip += 1
                    continue
                uid = r.get("uid")
                if uid:
                    seen_map[uid] = r  # 存入字典，key 是 uid，value 是整条 r
                    n += 1

        log.info("  读整个subset 产出 %s（收下 %d 条，跳过判 fail 的 %d 条，累计 %d 个键）",
                 p, n, n_skip, len(seen_map))

    return seen_map


def merge_and_deduplicate_uid_dicts(first_class_dict, second_class_dict):
    """
    合并两个 uid 字典并去重。
    如果存在相同的 uid，以 existing_dict 为准。
    """
    # 先把优先级低的 second_class_dict 放进去，再用 first_class_dict 覆盖
    # 这样如果有重复的 uid，first_class_dict 里的 value 会把前面的替换掉
    merged_dict = {**second_class_dict, **first_class_dict}
    return merged_dict

# ---------------------------------------------------------------------------
# LLM 分类
# ---------------------------------------------------------------------------

def build_prompt(record):
    """一条记录 → judge prompt。只把体系内的编辑点摆进去。"""
    steps = record["instructions"]
    if len(steps) == 1:
        edit_text = steps[0]
    else:
        edit_text = "(a sequence of {0} steps applied in order)\n{1}".format(
            len(steps),
            "\n".join("  step {0}: {1}".format(j + 1, s)
                      for j, s in enumerate(steps)))

    cats = record["classify_info"]["categories"]

    # 只把选中的那几个点摆进去，不摊开整棵 TAXONOMY —— 01 要摊开是因为模型得
    # 从全表里选，这里已经选完了，摊开只是噪音。但 details 要带上：光写
    # "body_limbs_editing / gesture" 模型不知道这个类具体指什么，
    # 带上"比心、比赞、握拳…"它才知道该在图里找什么。
    # input_requirements 挂在各自的点下面 —— 判 workable 要用，而且挂在点下面
    # 才不会串：一条 face + whole_person 的编辑，"全身入镜"成立不代表脸够大。
    target_lines = []
    for c in cats:
        cat, sub = c["category"], c["subcategory"]
        details = ""
        for s in TAXONOMY.get(cat, {}).get("subcategories", []):
            if isinstance(s, dict) and s.get("label") == sub:
                details = s.get("details", "")
                break
        target_lines.append("  - {0} / {1}{2}".format(
            cat, sub, " ({0})".format(details) if details else ""))
        req = TAXONOMY.get(cat, {}).get("input_requirements")
        if req:
            target_lines.append("      requires: {0}".format(req))
    targets = "\n".join(target_lines)

    return JUDGE_VALID_INSTRUCTION_PROMPT.format(
        edit_text=edit_text, targets=targets)


def make_verifier(expected_points):
    """校验 judge 回包。expected_points 是这条记录该报几个编辑点。

    要防的是模型只回一个笼统结论 —— grounding 必须逐点报满，
    fail 必须给出具体理由。
    """
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        g = json_obj.get("grounding")
        # 单点编辑时模型偶尔回一个 dict 而不是 1-element list —— 归一化掉。
        if isinstance(g, dict):
            g = [g]
            json_obj["grounding"] = g
        if not isinstance(g, list):
            return False, None, "'grounding' must be a list, one entry per target point"
        if len(g) != expected_points:
            return False, None, (
                "'grounding' has {0} entries but there are {1} target points; "
                "report every point separately".format(len(g), expected_points))

        for i, e in enumerate(g):
            if not isinstance(e, dict):
                return False, None, "grounding[{0}] must be an object".format(i)
            for k in ("category", "subcategory", "looked_for", "present",
                      "visible", "where", "how_big", "workable"):
                if k not in e:
                    return False, None, (
                        "grounding[{0}] is missing '{1}'".format(i, k))
            for k in ("present", "visible", "workable"):
                if not isinstance(e[k], bool):
                    return False, None, (
                        "grounding[{0}]: '{1}' must be true or false".format(i, k))
            if not str(e.get("looked_for", "")).strip():
                return False, None, (
                    "grounding[{0}]: 'looked_for' must name the concrete thing you "
                    "searched the photo for".format(i))
            # where / how_big only make sense when the region is actually there.
            # When present=false the model has nothing to measure, don't require them.
            if e["present"] and e["visible"]:
                for k in ("where", "how_big"):
                    if not str(e.get(k, "")).strip():
                        return False, None, (
                            "grounding[{0}]: '{1}' must be filled in, in words — where "
                            "the region sits / how much of the picture it takes up"
                            .format(i, k))
            if not (e["present"] and e["visible"] and e["workable"]) \
                    and not str(e.get("note", "")).strip():
                return False, None, (
                    "grounding[{0}]: not usable — 'note' must say what you see "
                    "instead".format(i))

        verdict = json_obj.get("verdict")
        if verdict not in ("pass", "fail"):
            return False, None, "'verdict' must be exactly 'pass' or 'fail'"

        reasons = json_obj.get("fail_reasons")
        if not isinstance(reasons, list):
            return False, None, "'fail_reasons' must be a list (empty when passing)"

        # verdict 和逐点结果必须自洽 —— 模型经常逐点都说找不到、最后却给 pass。
        all_ok = all(e["present"] and e["visible"] and e["workable"] for e in g)
        if all_ok and verdict != "pass":
            return False, None, (
                "every point is grounded and workable, but verdict is 'fail'")
        if not all_ok and verdict != "fail":
            return False, None, (
                "at least one point is missing, occluded or too small to edit, "
                "but verdict is 'pass'")
        if verdict == "fail" and not reasons:
            return False, None, (
                "verdict is 'fail' but 'fail_reasons' is empty; name the object "
                "that could not be found or the region that is too small, for "
                "each failing point")

        return True, json_obj, None

    return _verify


def judge_one(record, images_dir, image_key, engine):
    """处理单条记录：调用 VLM 判断，返回 judge_info

    输入：单条记录
    输出：judge_info dict（失败抛异常）
    """
    n_points = len(record["classify_info"]["categories"])
    image_path = images_dir / record[image_key]
    log.info("→ %s", record.get("uid"))
    return call_mllm_refine(
        prompt=build_prompt(record),
        image_paths=[str(image_path)],
        engine=engine,
        temperature=0.0,
        post_verification_func=make_verifier(n_points),
    )


def main():
    ap = argparse.ArgumentParser(description="读图判编辑点在图里有没有、够不够编")
    ap.add_argument("--input_file", required=True,
                    help="02 判图的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")

    # 阈值参数
    ap.add_argument("--min_short_side", type=int, default=512,
                    help="短边 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_clip", type=float, default=5.0,
                    help="CLIP 美感分 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_portrait", type=int, default=6,
                    help="02 的 VLM 美感分 >= 这个值才处理。5 分是不美不丑")
    ap.add_argument("--output_scan_root",
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，"
                         "从中构建 (图,指令) → judge_info 映射，已判过的直接复用。"
                         "指到 <source_name> 那一层，与 --output_file 同源。不传则不复用")
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--workers", type=int, default=4,
                    help="并发线程数。IO 密集型，4-8 合适；太高容易触发 429")
    args = ap.parse_args()

    out_path = Path(args.output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    images_dir = Path(args.input_image_dir)

    # 1. 读取输入
    input_records = load_jsonl_records(args.input_file)
    log.info("读入 %d 条记录", len(input_records))
    if not input_records:
        log.info("输入文件为空，无需处理")
        return

    # 2. 查找已有的结果
    # 2.1 读取输出文件已有记录
    log.info("读取输出文件已有记录...")
    existing_output_uid2info_dict = load_jsonl_file_uid2info_map(args.output_file)
    log.info("输出文件已有 %d 条记录", len(existing_output_uid2info_dict.keys()))
    # 2.2 读取跨 subset 已有记录
    log.info("读取输出文件跨 subset 已有记录...")
    subset_seen_uid2info_dict = load_subset_seen_uid2info_map(args.output_file, args.output_scan_root)
    log.info("输出文件跨 subset 已有 %d 条记录", len(subset_seen_uid2info_dict.keys()))
    # 2.3 合并
    merged_output_uid2info_dict = merge_and_deduplicate_uid_dicts(first_class_dict=existing_output_uid2info_dict, second_class_dict=subset_seen_uid2info_dict)
    # 2.4 拆分交集/差集
    has_complete_results, to_process_records = split_has_complete_and_todo(input_records, merged_output_uid2info_dict)
    log.info("需要处理 %d 条记录", len(to_process_records))
    # 2.5 【写文件】写入交集
    if has_complete_results:
        log.info("写入交集（已有且完整的记录）...")
        write_new_jsonl_file(out_path, has_complete_results)
        log.info("已写入交集 %d 条", len(has_complete_results))

    # 3. 处理没有见过的数据
    # 3.1 阈值筛选 —— 不满足的原样写出
    passed_records, filtered_out_records, filter_stats = filter_records(
        to_process_records, args.min_short_side, args.min_aesthetic_clip, args.min_aesthetic_portrait)
    log.info("阈值筛选：保留 %d 条，筛掉 %d 条", len(passed_records), len(filtered_out_records))
    # 3.2 【写文件】筛掉的原样写出
    if filtered_out_records:
        log.info("写入没有通过筛选的记录 ...")
        append_new_jsonl_file(out_path, filtered_out_records)
        log.info("已写入没有通过筛选的记录 %d 条", len(filtered_out_records))
    # 3.3 处理真-差集：按图去重，边判边追加写入，防止中途中断丢失数据
    n_pass = 0
    n_fail = 0
    n_error = 0
    lock = threading.Lock()
    log.info("开始处理 %d 条记录...", len(passed_records))
    with open(args.output_file, "a", encoding="utf-8") as fout:
        # 并发判新图，边判边写
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(judge_one, r, images_dir, args.image_key, args.engine): r for r in passed_records}
            for i, fut in enumerate(as_completed(futures), 1):
                original_r = futures[fut]
                try:
                    judge_info = fut.result()
                except Exception as e:
                    with lock:
                        n_error += 1
                        log.error("[%d/%d] %s 处理失败：%s", i, len(passed_records), original_r.get("uid"), e)
                        # 【写文件】补救措施-模型崩了时，把这一批原始记录直接原样写进文件，保住总数不丢
                        fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                        fout.flush()
                    continue

                with lock:
                    verdict = judge_info["verdict"]
                    with lock:
                        if verdict == "pass":
                            n_pass += 1
                        elif verdict == "fail":
                            n_fail += 1
                        log.info("[%d/%d] %s → %s", i, len(passed_records), original_r.get("uid"), verdict)
                        if verdict == "fail":
                            for msg in judge_info.get("fail_reasons", []):
                                log.info("    fail: %s", msg)

                    # 【写文件】处理完的数据写入
                    # 新增字段：r["judge_info"]
                    original_r["judge_info"] = judge_info
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()

    log.info("→ %s", out_path)
    log.info("处理完成：pass %d，fail %d，错误 %d", n_pass, n_fail, n_error)
    log.info("总计输入：%d 条", len(input_records))
    log.info("总计输出：%d 条（交集）+ %d 条（筛掉）+ %d 条（差集）= %d 条",
             len(has_complete_results), len(filtered_out_records), len(passed_records),
             len(has_complete_results) + len(filtered_out_records) + len(passed_records))
    if len(input_records) == len(has_complete_results) + len(filtered_out_records) + len(passed_records):
        log.info("输入输出数目匹配")
    else:
        log.info("输入输出数目不匹配！！！")
        

if __name__ == "__main__":
    main()

