# encoding=utf-8
"""改写指令，并写出反向指令。要开 VLM。

三种活儿，一次调用里一起干（图是同一张 A，拆开跑等于把图片开销翻倍；
而且反向指令应该是**改写后**那条 forward 的逆，同一次调用里天然自洽）：

  1. **多轮按净效果合成** —— 多步序列里后面的步骤会覆盖前面的（辛普森动画风
     → 1980 年代风，净效果只剩 1980）。被覆盖的步骤不能留在改写结果里，
     否则指令描述的和目标图长的不是一回事。不冲突的步骤照常累加。

  2. **修 grounding 失败的点** —— 03 判 fail 时 fail_reasons 已经点名了哪个
     对象图里找不到，这里按它改成图里真有的那个；实在没有就丢掉这个点，
     记在 dropped 里。

  3. **写反向指令 I_reverse** —— 我们真正要的训练样本是 A' → A（生成图进、
     自然图出，输出侧是高质量自然图），而记录里只有 forward: A → A'。
     取反缺的信息是"A 原来长什么样"，而 A 就在眼前，所以这步必须读图。
     三个坑：
       - 目标状态要从 A 里读**具体**："改成深棕、齐肩、微卷"，不是"恢复原来
         的发色" —— 后者配着 A' 用的时候根本复原不出 A。
       - 指代对象按 A' 写：凡是被 forward 改掉的属性都不能再当锚点
         （forward 把年轻人变老人，reverse 里就不能出现"年轻女子"）。
       - 去雀斑/去胡茬这类删信息的单向操作，取反是欠定的 —— 靠把 A 的细节
         写进去来补，补不动就标 reversibility=low。

classify_info.categories 里那几个点是我们负责保证准确的部分。扩边、裁剪、
换讲台这些非体系操作**照原样保留**在改写后的指令里 —— 它们在目标图上生效了，
指令不写就和图对不上；而且编辑种类太单一会引起灾难性遗忘，多样性要留着。
但它们会让 A' 和 A 画幅不一致，这种记录标 geometry_changed=true，不删。

所有到得了这一步的记录都要跑：单步且 03 判 pass 的记录 forward 没活儿干，
但 reverse 照样得写，绕不开 VLM。

**筛选规则**（与 03 相同）：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy 的，
    不调 VLM 直接原样写出（不加 fix_info/reverse_info）
  - 不是人像（is_portrait=False）的，跳过
  - 美感分低于 --min_image_aesthetic 的，跳过
  - 没有 judge_info 的（03 没判过），跳过

输出到 --output_file：原记录 + fix_info（forward 最终版）+ reverse_info。
**不删记录**，forward 改没改看 fix_info.changed。

    python3 -m src.04_fix_invalid_instruction \
        --input_file       outputs/03_judge_valid_instruction/.../hc_labeled.jsonl \
        --image_key        real_image_ref \
        --input_image_dir  .../pico_download/outputs/source_images \
        --min_short_side 512 \
        --min_aesthetic_clip 5.0 \
        --min_image_aesthetic 6 \
        --output_file      outputs/04_fix_invalid_instruction/.../hc_labeled.jsonl

注意：这一步产出的反向指令是**预测的** —— 模型没见过 A'。真正的验收要等 A'
生成之后，拿 A' + I_reverse 再判一次指代对不对得上，那是下游模块的事。
"""
import argparse
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import FIX_INVALID_INSTRUCTION_PROMPT, TAXONOMY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

ENGINE = "gpt-5.4"


# ========== 工具函数（统一） ==========

def load_jsonl_records(filepath):
    """读取 JSONL → list，文件不存在返回 []"""
    if not Path(filepath).exists():
        return []
    records = []
    for line in open(filepath, encoding="utf-8"):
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
    # 新增字段：r["fix_info"] + r["reverse_info"]
    if "fix_info" not in r or not isinstance(r["fix_info"], dict):
        return False
    if "reverse_info" not in r or not isinstance(r["reverse_info"], dict):
        return False
    # fix_info 必须有 instruction 和 changed
    fix_info = r["fix_info"]
    if "instruction" not in fix_info or "changed" not in fix_info:
        return False
    # reverse_info 必须有 instruction
    reverse_info = r["reverse_info"]
    if "instruction" not in reverse_info:
        return False
    return True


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


# ========== 业务逻辑 ==========

def load_seen_uid_to_fix_info(own_path, scan_root):
    """扫描 scan_root 底下所有 subset 的输出文件，构建 uid → (fix_info, reverse_info) 映射。

    每次运行都能重建，内容随各 subset 产出增加而增加。自己那份也包含在内（最后加载，
    优先级最高）。

    我们关注的关键是 (real_image_ref, instructions) 这个 pair —— 一个 uid 唯一对应
    一个 pair，但同一个 pair 在极少数情况下（实测 614/50165，约 1.2%）对应两个 uid。
    用 uid 作键在这 1.2% 的情况下可能漏掉另一条重复记录的缓存，但简洁性和一致性
    收益更大，且影响极小，所以采用 uid。

    键：uid 字符串
    值：{"fix_info": {...}, "reverse_info": {...}}
    """
    uid_to_info = {}
    own = Path(own_path).resolve()

    # 先读别的 subset
    for p in sorted(Path(scan_root).rglob(Path(own_path).name)):
        if p.resolve() == own:
            continue
        for r in load_jsonl_records(str(p)):
            if "fix_info" not in r or "reverse_info" not in r or not r.get("uid"):
                continue
            if r["uid"] not in uid_to_info:
                uid_to_info[r["uid"]] = {
                    "fix_info": r["fix_info"],
                    "reverse_info": r["reverse_info"]
                }
        log.info("  读 %s（映射累计 %d 条）", p, len(uid_to_info))

    # 自己的最后加载，覆盖别人的（优先级最高）
    if own.exists():
        n_before = len(uid_to_info)
        for r in load_jsonl_records(str(own)):
            if "fix_info" not in r or "reverse_info" not in r or not r.get("uid"):
                continue
            uid_to_info[r["uid"]] = {
                "fix_info": r["fix_info"],
                "reverse_info": r["reverse_info"]
            }
        log.info("  读自己 %s（覆盖优先，映射累计 %d 条，新增 %d 条）",
                 own, len(uid_to_info), len(uid_to_info) - n_before)

    return uid_to_info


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
                # 冗余过滤（复制自 01，在 04 里不影响正确性但也不必要）：
                # filter_records 已经把 in_taxonomy=false 的记录挡在 to_process_records 之外，
                # 就算放进 seen_map，has_complete_field 也会因为缺 fix_info/reverse_info 而把它们重新打回差集。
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


def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_image_aesthetic):
    """筛选满足阈值的记录

    04 的筛选条件（与 03 相同）：
      - is_human_centric = True（布尔值，来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（01 的分类结果）
      - is_portrait = True（02 的图片质量判断）
      - aesthetic_score >= min_image_aesthetic（02 的美感分）
      - judge_info 存在（03 的判定结果）

    返回：
      - passed_records: 满足所有条件的记录
      - filtered_out_records: 不满足条件的记录（原样）
      - filter_stats: 统计信息 dict
    """
    passed_records = []
    filtered_out_records = []
    stats = {
        "total": len(input_records),
        "fail_human_centric": 0,
        "fail_short_side": 0,
        "fail_aesthetic_clip": 0,
        "fail_in_taxonomy": 0,
        "fail_is_portrait": 0,
        "fail_image_aesthetic": 0,
        "fail_no_judge_info": 0,
        "passed": 0,
    }

    for r in input_records:
        reasons = []

        # 检查 is_human_centric（布尔值，来自 label）
        if "label" not in r or "is_human_centric" not in r["label"] \
                or not r["label"]["is_human_centric"]:
            reasons.append("human_centric")
            stats["fail_human_centric"] += 1

        # 检查 short_side
        size_info = (r.get("real_image_ref_info") or {}).get("size")
        if size_info:
            short_side = min(size_info.get("width", 0), size_info.get("height", 0))
            if short_side < min_short_side:
                reasons.append("short_side")
                stats["fail_short_side"] += 1
        else:
            reasons.append("short_side")
            stats["fail_short_side"] += 1

        # 检查 aesthetic_clip
        aesthetic_clip = (r.get("real_image_ref_info") or {}).get("aesthetic_score", 0)
        if aesthetic_clip < min_aesthetic_clip:
            reasons.append("aesthetic_clip")
            stats["fail_aesthetic_clip"] += 1

        # 检查 in_taxonomy
        if not (r.get("classify_info") or {}).get("in_taxonomy"):
            reasons.append("in_taxonomy")
            stats["fail_in_taxonomy"] += 1

        # 检查 is_portrait
        if not (r.get("image_info") or {}).get("is_portrait"):
            reasons.append("is_portrait")
            stats["fail_is_portrait"] += 1

        # 检查 image_aesthetic
        image_aesthetic = (r.get("image_info") or {}).get("aesthetic_score", 0)
        if image_aesthetic < min_image_aesthetic:
            reasons.append("image_aesthetic")
            stats["fail_image_aesthetic"] += 1

        # 检查 judge_info（04 特有）
        if "judge_info" not in r:
            reasons.append("no_judge_info")
            stats["fail_no_judge_info"] += 1

        if not reasons:
            passed_records.append(r)
            stats["passed"] += 1
        else:
            filtered_out_records.append(r)

    return passed_records, filtered_out_records, stats


def build_prompt(record):
    """一条记录 → fix prompt。带上 03 的逐点核查结果，模型才知道要修哪。"""
    steps = record["instructions"]
    if len(steps) == 1:
        edit_text = steps[0]
    else:
        edit_text = "(a sequence of {0} steps applied in order)\n{1}".format(
            len(steps),
            "\n".join("  step {0}: {1}".format(j + 1, s)
                      for j, s in enumerate(steps)))

    # 目标点带 details，和 03 一样 —— 光写类名模型不知道这个类指什么。
    cats = record["classify_info"]["categories"]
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
    targets = "\n".join(target_lines)

    # 把 03 的逐点结论摊给模型 —— 只说"有个点 fail 了"它不知道往哪改，
    # 得看到"找的是 X、图里实际是 Y"。
    j = record["judge_info"]
    lines = ["verdict: {0}".format(j["verdict"])]
    for g in j["grounding"]:
        lines.append(
            "  - {0} / {1}: looked for \"{2}\" -> present={3}, visible={4}, "
            "workable={5}"
            .format(g["category"], g["subcategory"], g["looked_for"],
                    g["present"], g["visible"], g.get("workable")))
        if g.get("where") or g.get("how_big"):
            lines.append("      where: {0} / how big: {1}".format(
                g.get("where", ""), g.get("how_big", "")))
        if g.get("note"):
            lines.append("      what the photo shows: {0}".format(g["note"]))
    for reason in j.get("fail_reasons") or []:
        lines.append("  - FAILED: {0}".format(reason))
    judge_text = "\n".join(lines)

    return FIX_INVALID_INSTRUCTION_PROMPT.format(
        edit_text=edit_text, targets=targets, judge_text=judge_text)


def make_verifier(n_steps, original_steps, expected_points):
    """校验改写回包。

    n_steps         —— 原记录有几步，用来查 overwritten_steps 越界、算 changed
    original_steps  —— 原指令列表，用来算 changed（比字面）
    expected_points —— 体系内有几个编辑点，反向指令要逐点报满
    """
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        ins = json_obj.get("instruction")
        if not isinstance(ins, str) or not ins.strip():
            return False, None, "'instruction' must be a non-empty string"

        ov = json_obj.get("overwritten_steps")
        if not isinstance(ov, list):
            return False, None, (
                "'overwritten_steps' must be a list (use [] when nothing was "
                "cancelled out)")
        for s in ov:
            if not isinstance(s, int) or not 1 <= s <= n_steps:
                return False, None, (
                    "'overwritten_steps' contains {0!r}; must be 1-based step "
                    "numbers within 1..{1}".format(s, n_steps))
        # 单步的编辑不存在"被后一步覆盖"
        if n_steps == 1 and ov:
            return False, None, (
                "this edit has a single step, so 'overwritten_steps' must be []")

        if not isinstance(json_obj.get("dropped"), list):
            return False, None, "'dropped' must be a list (empty if nothing dropped)"
        if not str(json_obj.get("reason", "")).strip():
            return False, None, "'reason' must say what you changed and why"

        # side_checks 是可选的：没有左右要判的编辑压根不该有这个字段，
        # 缺了不打回（打回等于逼模型给每条都编一个）。给了就查形状。
        sc = json_obj.get("side_checks")
        if sc is not None:
            if not isinstance(sc, list):
                return False, None, (
                    "'side_checks' must be a list ([] when the edit says no "
                    "left/right)")
            for i, e in enumerate(sc):
                if not isinstance(e, dict):
                    return False, None, (
                        "side_checks[{0}] must be an object".format(i))
                for k in ("thing", "instruction_said", "you_see"):
                    if not str(e.get(k, "")).strip():
                        return False, None, (
                            "side_checks[{0}]: '{1}' must be a non-empty "
                            "string".format(i, k))
                if not isinstance(e.get("agrees"), bool):
                    return False, None, (
                        "side_checks[{0}]: 'agrees' must be true or "
                        "false".format(i))

        ok, err = _verify_reverse(json_obj.get("reverse"), expected_points)
        if not ok:
            return False, None, err

        # changed 不问模型 —— Python 比一下就知道。曾经问过，还拿模型的答案对
        # 这里算出来的结果、不一致就打回：白送一条会答错的约束。多步的必然算改
        # （几条合成一条），模型没理由猜到这个约定，正是它最容易答错的地方。
        json_obj["changed"] = (
            n_steps > 1
            or json_obj["instruction"].strip() != original_steps[0].strip()
            or bool(json_obj["dropped"])
        )

        return True, json_obj, None

    return _verify


def _verify_reverse(rev, expected_points):
    """校验反向指令。返回 (ok, err_msg)。

    只查**结构**，不查措辞。曾经试过用禁词表拦"restore/original/back to"，
    实测两头都不准：`turn his head back to face the camera` 是标准的
    head_pose 编辑却被拦，`bring back her natural look` 是废指令却放行。
    误伤比漏网更糟 —— 模型改不掉那个词，只会空转重试。

    措辞干不干净是语义问题，交给 05 读图复核，这里不做规则修正。
    """
    if not isinstance(rev, dict):
        return False, "'reverse' must be an object holding the reverse instruction"

    ins = rev.get("instruction")
    if not isinstance(ins, str) or not ins.strip():
        return False, "'reverse.instruction' must be a non-empty string"

    if not str(rev.get("subject_ref", "")).strip():
        return False, (
            "'reverse.subject_ref' must say how to point at the subject in A' "
            "using only attributes the edit did not change")

    st = rev.get("restored_state")
    if not isinstance(st, list):
        return False, (
            "'reverse.restored_state' must be a list, one entry per taxonomy point")
    if len(st) != expected_points:
        return False, (
            "'reverse.restored_state' has {0} entries but there are {1} taxonomy "
            "points; report every point separately".format(len(st), expected_points))

    for i, e in enumerate(st):
        if not isinstance(e, dict):
            return False, "reverse.restored_state[{0}] must be an object".format(i)
        for k in ("category", "subcategory", "in_source", "in_target"):
            if not str(e.get(k, "")).strip():
                return False, (
                    "reverse.restored_state[{0}] is missing '{1}'".format(i, k))

    r = rev.get("reversibility")
    if r not in ("high", "low"):
        return False, "'reverse.reversibility' must be exactly 'high' or 'low'"
    if r == "low" and not str(rev.get("reversibility_reason", "")).strip():
        return False, (
            "'reverse.reversibility' is 'low' but 'reversibility_reason' is empty; "
            "say what cannot be pinned down from A' alone")

    if not isinstance(rev.get("geometry_changed"), bool):
        return False, "'reverse.geometry_changed' must be true or false"

    return True, None


def process_one_fix(record, images_dir, image_key, engine):
    """处理单条记录：调用 VLM 改写指令并生成反向指令

    输入：单条记录
    输出：(fix_info, reverse_info)（失败抛异常）
    """
    image_path = images_dir / record[image_key]
    log.info("→ %s", record.get("uid"))
    result = call_mllm_refine(
        prompt=build_prompt(record),
        image_paths=[str(image_path)],
        engine=engine,
        temperature=0.0,
        post_verification_func=make_verifier(
            len(record["instructions"]),
            record["instructions"],
            len(record["classify_info"]["categories"])),
    )
    # 分离 fix_info 和 reverse_info
    reverse_info = result.pop("reverse")
    fix_info = result
    return fix_info, reverse_info


def main():
    ap = argparse.ArgumentParser(description="按净效果 + grounding 结果改写指令,并写出反向指令")
    ap.add_argument("--input_file", required=True,
                    help="03 judge 的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录,文件名为 <ImageID>.jpg")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")

    # 阈值参数（与 03 相同，但 is_human_centric 是布尔值，无需阈值）
    ap.add_argument("--min_short_side", type=int, default=512,
                    help="短边 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_clip", type=float, default=5.0,
                    help="CLIP 美感分 >= 这个值才处理")
    ap.add_argument("--min_image_aesthetic", type=int, default=6,
                    help="02 的 VLM 美感分 >= 这个值才处理")

    ap.add_argument("--output_scan_root",
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，"
                         "从中构建 (图,指令) → fix_info/reverse_info 映射，已处理过的直接复用。"
                         "指到 <source_name> 那一层，与 --output_file 同源。不传则不复用")
    ap.add_argument("--engine", default=ENGINE)
    ap.add_argument("--workers", type=int, default=4,
                    help="并发线程数。IO 密集型，4-8 合适；太高容易触发 429")
    args = ap.parse_args()

    out_path = Path(args.output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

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
        to_process_records,
        args.min_short_side,
        args.min_aesthetic_clip,
        args.min_image_aesthetic,
    )
    log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美感 %d，"
             "分类 %d，肖像判断 %d，VLM美感 %d，无judge_info %d）",
             filter_stats["passed"], len(filtered_out_records),
             filter_stats["fail_human_centric"],
             filter_stats["fail_short_side"],
             filter_stats["fail_aesthetic_clip"],
             filter_stats["fail_in_taxonomy"],
             filter_stats["fail_is_portrait"],
             filter_stats["fail_image_aesthetic"],
             filter_stats["fail_no_judge_info"])
    # 3.2 【写文件】筛掉的原样写出
    if filtered_out_records:
        append_new_jsonl_file(out_path, filtered_out_records)
        log.info("追加筛选掉的记录 %d 条", len(filtered_out_records))
    # 3.3 处理真-差集（边处理边追加写入）
    if not passed_records:
        log.info("没有需要处理的记录")
        log.info("→ %s", out_path)
        return

    images_dir = Path(args.input_image_dir)
    log.info("开始处理 %d 条记录...", len(passed_records))

    # 统计计数器
    counters = {
        "changed": 0,
        "same": 0,
        "low_reversibility": 0,
        "all_dropped": 0,
        "side_flip": 0,
        "error": 0,
    }
    lock = threading.Lock()

    # 并发处理差集并逐条追加写入（防止中断丢数据）
    with open(args.output_file, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(process_one_fix, r, images_dir, args.image_key, args.engine): r
                      for r in passed_records}
            for i, fut in enumerate(as_completed(futures), 1):
                original_r = futures[fut]
                try:
                    fix_info, reverse_info = fut.result()

                    # 检查是否所有体系点都被丢弃
                    n_points = len(original_r["classify_info"]["categories"])
                    if len(fix_info.get("dropped", [])) >= n_points:
                        log.info("[%d/%d] %s 所有体系点都被丢弃",
                                 i, len(passed_records), original_r.get("uid"))
                        for d in fix_info.get("dropped", []):
                            log.info("    丢弃: %s", d)
                        with lock:
                            counters["all_dropped"] += 1
                        # 仍然写出记录，但标记为 all_dropped
                        # （这里保留 fix_info 和 reverse_info，让下游决定是否使用）

                    # 新增字段：r["fix_info"] + r["reverse_info"]
                    original_r["fix_info"] = fix_info
                    original_r["reverse_info"] = reverse_info

                    # 日志
                    with lock:
                        log.info("[%d/%d] %s ← %s (%d step)",
                                 i, len(passed_records), original_r.get("uid"),
                                 (images_dir / original_r[args.image_key]).name,
                                 len(original_r["instructions"]))
                        if fix_info["changed"]:
                            log.info("    改写: %s", fix_info["instruction"])
                            if fix_info.get("overwritten_steps"):
                                log.info("    被覆盖的步骤: %s", fix_info["overwritten_steps"])
                            for d in fix_info.get("dropped", []):
                                log.info("    丢弃: %s", d)
                            counters["changed"] += 1
                        else:
                            counters["same"] += 1

                        log.info("    反向: %s", reverse_info["instruction"])
                        if reverse_info["reversibility"] == "low":
                            log.info("    可逆性低: %s",
                                     reverse_info.get("reversibility_reason", ""))
                            counters["low_reversibility"] += 1
                        if reverse_info.get("geometry_changed"):
                            log.info("    画幅有变（扩边/裁剪/缩放），反向要复原景别")

                        # 记录左右分歧
                        for e in (fix_info.get("side_checks") or []):
                            if e.get("agrees") is False:
                                log.info("    左右分歧: %s —— 指令说「%s」，03 判「%s」，"
                                         "本步看到「%s」，按本步的写",
                                         e.get("thing"), e.get("instruction_said"),
                                         e.get("judge_said") or "（没说）", e.get("you_see"))
                                counters["side_flip"] += 1

                except Exception as e:
                    with lock:
                        counters["error"] += 1
                        log.error("[%d/%d] %s 处理失败：%s",
                                  i, len(passed_records), original_r.get("uid"), e)
                    # 失败的记录不添加 fix_info/reverse_info，原样写出

                with lock:
                    fout.write(json.dumps(original_r, ensure_ascii=False) + "\n")
                    fout.flush()

    log.info("→ %s", out_path)
    log.info("处理完成：改写 %d，原样 %d，可逆性低 %d，体系点全丢 %d，错误 %d",
             counters["changed"], counters["same"], counters["low_reversibility"],
             counters["all_dropped"], counters["error"])
    if counters["side_flip"]:
        log.info("左右：推翻 03 的判断 %d 处（按本步看图的结果写）",
                 counters["side_flip"])
    log.info("总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d",
             len(has_complete_results) + len(filtered_out_records) + len(passed_records),
             len(has_complete_results), len(filtered_out_records), len(passed_records))


if __name__ == "__main__":
    main()
