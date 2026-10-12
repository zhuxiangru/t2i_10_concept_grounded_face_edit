# encoding=utf-8
"""复核 04 写出来的反向指令，不干净就重写。要开 VLM。

反向指令是最终拿去训练的那条，配着 A' 用、A 不在场。所以它必须**自足** ——
"恢复原来的色调"这种话，只看得见 A' 的人根本不知道原来是哪种色调，是废指令。

**审的和改的拆成两次调用**（reviewer / generator），来回最多 3 轮。合在一次
里干过，出过这个错：pico_sft_80868_v0 的 reason 明写 "no rewrite was needed"、
side_ambiguity 也判"措辞正确"，可输出的指令把方向翻反了（正向"往内移"，反向
也写成"往内移"）。判的和改的是同一次生成，自相矛盾没人拦。拆开之后 reviewer
压根不产出指令 —— 它说 ok 就没有任何东西被改写，这类矛盾在结构上没了。
两头都用 gpt-5.4：501 条实测下来判得挺准（284 条报出问题、40 条揪出左右分歧）。
拆开图的是"判的和改的是两次独立生成"，不是换个模型。

**为什么不用规则拦**：试过禁词表（restore / original / back to），两头都不准。
`turn his head back to face the camera` 是标准的 head_pose 编辑却被拦下，
`bring back her natural look` 是彻头彻尾的废指令却放行。误伤比漏网更糟 ——
那个词本来就没错，模型改不掉，只会空转重试直到耗光。措辞干不干净是语义问题，
拼写层面做不了，只能让模型读一遍。

**为什么要读图**：修复的时候得填具体值。体系内的点 04 的 restored_state 里
有，但非体系操作（调色、颗粒、背景物件、景别）的具体值只在 A 里，不读图补不出。

reviewer 查五件事：
  1. 自足性 —— 逐句看，有没有指向读者看不见的状态
  2. 指代 —— subject_ref 有没有拿被 forward 改掉的属性当锚点
  3. 落地 —— 指令里写的目标值，和图里实际的对不对得上
  4. 左右 —— "她的右脸"是解剖学的还是画面的？这是最后一次能看到 A 的机会，
     03 换算错了也只能在这里推翻。一律改成读者视角（"画面左侧那侧脸"）。
  5. 方向 —— 反向指令得朝 restored_state 的 in_source 去、离开 in_target。
     正向"往内移"、反向也"往内移"就是没反过来。这一条最容易读过去，因为
     这种句子措辞具体、也自足，只是指反了。

**筛选规则**（与 04 相同）：
  - 不满足 is_human_centric + short_side + aesthetic_clip + in_taxonomy +
    is_portrait + image_aesthetic 的，不调 VLM 直接原样写出（不加 verify_info）
  - 没有 judge_info 的（03 没判过），跳过
  - 没有 fix_info 的（04 没处理过），跳过
  - 没有 reverse_info 的（04 没写反向指令），跳过

输出到 --output_file：原记录 + verify_info。**不删记录**，
下游取 verify_info.instruction 作为最终反向指令。3 轮还没修干净的留着，
verify_info.clean=false 标出来，别在这里删。

    python3 -m src.05_verify_reverse_instruction \
        --input_file       outputs/04_fix_invalid_instruction/.../hc_labeled.jsonl \
        --image_key        real_image_ref \
        --input_image_dir  .../pico_download/outputs/source_images \
        --min_short_side 512 \
        --min_aesthetic_clip 5.0 \
        --min_image_aesthetic 6 \
        --output_file      outputs/05_verify_reverse_instruction/.../hc_labeled.jsonl
"""
import argparse
import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from jsonschema import Draft7Validator
from jsonschema.exceptions import best_match

from .llm_client.llm_client import call_mllm_refine
from .taxonomy import VERIFY_REVERSE_REVIEW_PROMPT, VERIFY_REVERSE_REWRITE_PROMPT

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 两头都用 gpt-5.4。拆开的收益在"判的和改的是两次独立生成"，不在用两个模型。
REVIEWER_ENGINE = "gpt-5.4"
GENERATOR_ENGINE = "gpt-5.4"

# 最多改几轮。一轮 = generator 写一次 + reviewer 再审一次，所以最坏
# 情况是 1 + 2×3 = 7 次调用。修不干净的极少，别为它把上限调大。
MAX_ROUNDS = 3

VALID_KINDS = ("self_sufficiency", "subject_ref", "grounding", "side_ambiguity",
               "direction")

# edit 落点跟问题指的那几个词允许差多少。语法要补个介词、要连上前面的冠词，
# 都得多吃一两个词，卡死了只会逼它重试。
SPAN_SLACK = 3

# ends_at 退化成标签的几种写法（比对前先过 _norm，标点已经掉了）。
# ⚠ 这条检查是给 schema 配的，不是历史遗留。发了 schema 之后模型会朝"把字段
# 填满"走，自由文本字段最先退化 —— 探测里 gpt-5.4 两次都把 ends_at 填成 "A"，
# 形状完全合规。可 ends_at 的全部作用就是"先说落到什么状态、再去对号"，填成
# 标签等于跳过了这一步，后面那条方向校验也就白做了。写完当场测出来的。
DEGENERATE_ENDS_AT = re.compile(
    r"^(a|aprime|aprimes|state\s*\d+|point\s*\d+|\d+|insource|intarget|"
    r"source|target|unclear|none)$")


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


def load_jsonl_values(filepath, uid_key):
    """读取 JSONL → (list, {uid: record} dict)

    返回：
      - records: 所有记录的列表
      - uid_dict: uid → record 的字典，用于快速查找
    """
    records = load_jsonl_records(filepath)
    uid_dict = {r[uid_key]: r for r in records if uid_key in r}
    return records, uid_dict


def write_jsonl_file(path, records, mode="w"):
    """写入 JSONL，mode="w" 覆盖，mode="a" 追加"""
    with open(path, mode, encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def has_complete_field(r):
    """检查本步骤新增字段是否完整"""
    # 新增字段：r["verify_info"]
    if "verify_info" not in r or not isinstance(r["verify_info"], dict):
        return False
    verify_info = r["verify_info"]
    # verify_info 必须有 instruction 和 clean
    if "instruction" not in verify_info or "clean" not in verify_info:
        return False
    return True


def split_has_complete_and_todo(input_records, existing_uid_dict, uid_key):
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

        existing = existing_uid_dict.get(uid)
        if existing and has_complete_field(existing):
            # 已有且完整，用输出文件中的版本
            has_complete.append(existing)
        else:
            # 需要处理（输出中不存在，或存在但字段不完整）
            to_process.append(r)

    return has_complete, to_process


# ========== 业务逻辑 ==========

def load_seen_uid_to_verify_info(own_path, scan_root):
    """扫描 scan_root 底下所有 subset 的输出文件，构建 uid → verify_info 映射。

    每次运行都能重建，内容随各 subset 产出增加而增加。自己那份也包含在内（最后加载，
    优先级最高）。

    我们关注的关键是 (real_image_ref, instructions) 这个 pair —— 一个 uid 唯一对应
    一个 pair，但同一个 pair 在极少数情况下（实测 614/50165，约 1.2%）对应两个 uid。
    用 uid 作键在这 1.2% 的情况下可能漏掉另一条重复记录的缓存，但简洁性和一致性
    收益更大，且影响极小，所以采用 uid。

    键：uid 字符串
    值：verify_info dict
    """
    uid_to_info = {}
    own = Path(own_path).resolve()

    # 先读别的 subset
    for p in sorted(Path(scan_root).rglob(Path(own_path).name)):
        if p.resolve() == own:
            continue
        for r in load_jsonl_records(str(p)):
            if "verify_info" not in r or not r.get("uid"):
                continue
            if r["uid"] not in uid_to_info:
                uid_to_info[r["uid"]] = r["verify_info"]
        log.info("  读 %s（映射累计 %d 条）", p, len(uid_to_info))

    # 自己的最后加载，覆盖别人的（优先级最高）
    if own.exists():
        n_before = len(uid_to_info)
        for r in load_jsonl_records(str(own)):
            if "verify_info" not in r or not r.get("uid"):
                continue
            uid_to_info[r["uid"]] = r["verify_info"]
        log.info("  读自己 %s（覆盖优先，映射累计 %d 条，新增 %d 条）",
                 own, len(uid_to_info), len(uid_to_info) - n_before)

    return uid_to_info


def filter_records(input_records, min_short_side,
                   min_aesthetic_clip, min_image_aesthetic):
    """筛选满足阈值的记录

    05 的筛选条件（与 04 相同）：
      - is_human_centric = True（布尔值，来自 label）
      - short_side >= min_short_side
      - aesthetic_clip >= min_aesthetic_clip
      - in_taxonomy = True（01 的分类结果）
      - is_portrait = True（02 的图片质量判断）
      - aesthetic_score >= min_image_aesthetic（02 的美感分）
      - judge_info 存在（03 的判定结果）
      - fix_info 存在（04 的改写结果）
      - reverse_info 存在（04 的反向指令）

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
        "fail_no_fix_info": 0,
        "fail_no_reverse_info": 0,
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

        # 检查 judge_info（03 判过）
        if "judge_info" not in r:
            reasons.append("no_judge_info")
            stats["fail_no_judge_info"] += 1

        # 检查 fix_info（04 改写过）
        if "fix_info" not in r:
            reasons.append("no_fix_info")
            stats["fail_no_fix_info"] += 1

        # 检查 reverse_info（04 写过反向指令）
        if "reverse_info" not in r:
            reasons.append("no_reverse_info")
            stats["fail_no_reverse_info"] += 1

        if not reasons:
            passed_records.append(r)
            stats["passed"] += 1
        else:
            filtered_out_records.append(r)

    return passed_records, filtered_out_records, stats


def _norm(s):
    """压掉空白和标点差异再比对 —— 模型引用时经常把换行变空格、改标点。"""
    return "".join(c for c in " ".join(s.split()).lower() if c.isalnum() or c == " ")


def tokenize(text):
    """指令 → 词表。编号从 1 开始，0 留给"没有这一段"。

    按空白切，不按句切。切句是模糊活儿（"—" 算不算断句、缩写里的点算不算），
    切词不是 —— 同一条指令切几次都一样，模型报的编号 Python 能无条件复原。
    """
    return text.split()


def number_words(words):
    """词表 → prompt 里那段带编号的指令。"""
    return " ".join("[{0}]{1}".format(i, w) for i, w in enumerate(words, 1))


def span_text(words, e):
    """词编号区间 → 原文那一段。

    引文由 Python 切，模型只报编号，所以"引文对不对得上原文"这个问题
    在构造上就不存在了 —— 它没有机会重打一遍那些词。
    """
    if not e["span_start"]:
        return ""
    return " ".join(words[e["span_start"] - 1:e["span_end"]])


def spans_overlap(a, b):
    """两段词编号有没有交集。0/0 不参与（那是"没有这一段"）。"""
    if not a["span_start"] or not b["span_start"]:
        return False
    return a["span_start"] <= b["span_end"] and b["span_start"] <= a["span_end"]


def state_ids(point_id):
    """点号 → (in_source 的状态号, in_target 的状态号)。

    状态号在整张清单里连续排，所以模型报一个号就同时定死了"哪个点"和"哪一侧"。
    读串行不再是"引文像另一个点的描述"这种要去猜的事，是个越界的整数。
    """
    return 2 * point_id - 1, 2 * point_id


def build_restored_text(record):
    """restored_state → prompt 里那段。reviewer 和 generator 都要，只建一次。"""
    lines = []
    for pid, e in enumerate(record["reverse_info"]["restored_state"], 1):
        sid_src, sid_tgt = state_ids(pid)
        lines.append(
            "  point {0}: {1} / {2}\n"
            "      [state {3}] in this photo (A): {4}\n"
            "      [state {5}] after the forward edit (A'): {6}"
            .format(pid, e["category"], e["subcategory"],
                    sid_src, e["in_source"], sid_tgt, e["in_target"]))
    return "\n".join(lines) if lines else "  (none)"


def build_review_prompt(record, instruction, words, subject_ref, restored_text):
    """审的 prompt。

    要把 forward 也摆进去：模型看不到 A'，只能靠 forward 推 A' 长什么样，
    才判得了"这个指代在 A' 里成不成立"、"这句是不是朝反方向去的"。

    instruction / subject_ref 从参数进来，不从 record 里取 —— 第 2 轮之后
    审的是 generator 刚写的那条，不是 04 的原稿。
    """
    return VERIFY_REVERSE_REVIEW_PROMPT.format(
        forward_text=record["fix_info"]["instruction"],
        reverse_text=instruction,
        numbered_text=number_words(words),
        subject_ref=subject_ref,
        restored_text=restored_text)


def collect_problems(review, states):
    """reviewer 的两个列表 → 一张编号的问题清单。

    体系点和体系外的问题合成一张单子，每条带着自己的词编号区间。generator
    不再自己审一遍，只照这张单子改，所以这里漏掉的就是不会被改的 —— 这一点
    跟以前一样。变的是每条问题现在有编号：generator 按编号答，Python 按编号
    核，"哪条被改了、哪条没人管"是数出来的，不用去读它 reason 里的措辞。

    subject_scoped —— 这条问题出在 subject_ref 上，不在指令的任何一段词上。
    它要靠改 subject_ref 字段来答，不靠 edit。
    """
    problems = []
    for e in review["taxonomy_clarity"]:
        st = states[e["point_id"] - 1]
        label = "{0} / {1}".format(st["category"], st["subcategory"])
        if not e["clear"]:
            text = ("[taxonomy: {0}] does not pin this point down: {1}. In this "
                    "photo (A) it is: {2}".format(label, e["why"], st["in_source"]))
        elif e["matched_state_id"] == state_ids(e["point_id"])[1]:
            text = ("[direction: {0}] points at the post-edit value instead of the "
                    "value in this photo (A): {1}. In this photo (A) it is: {2}"
                    .format(label, e["why"], st["in_source"]))
        elif e["matched_state_id"] != state_ids(e["point_id"])[0]:
            text = ("[direction: {0}] names no end state, so it is unclear whether "
                    "it undoes the edit or repeats it: {1}. In this photo (A) it "
                    "is: {2}".format(label, e["why"], st["in_source"]))
        else:
            continue
        problems.append({"span_start": e["span_start"], "span_end": e["span_end"],
                         "subject_scoped": False, "text": text})
    for e in review["other_issues"]:
        problems.append({"span_start": e["span_start"], "span_end": e["span_end"],
                         "subject_scoped": not e["span_start"],
                         "text": "[{0}] {1}".format(e["kind"], e["problem"])})
    return problems


def format_problems(problems, words):
    """问题清单 → prompt 里那段。落点用词编号写，generator 照编号答。"""
    lines = []
    for i, p in enumerate(problems, 1):
        if p["span_start"]:
            where = "words {0}-{1}, {2!r}".format(
                p["span_start"], p["span_end"], span_text(words, p))
        elif p["subject_scoped"]:
            where = "not a clause of the instruction — this is about HOW IT REFERS " \
                    "TO THE SUBJECT"
        else:
            where = "the instruction never expresses this point; append a clause " \
                    "for it (span 0 to 0)"
        lines.append("  problem {0} — {1}\n      {2}".format(i, where, p["text"]))
    return "\n".join(lines) if lines else "  (none)"


def build_rewrite_prompt(record, instruction, words, subject_ref, restored_text,
                         problems):
    """改的 prompt。只在 reviewer 判 needs_rewrite 时才建。"""
    return VERIFY_REVERSE_REWRITE_PROMPT.format(
        forward_text=record["fix_info"]["instruction"],
        reverse_text=instruction,
        numbered_text=number_words(words),
        subject_ref=subject_ref,
        restored_text=restored_text,
        problems_text=format_problems(problems, words))


def apply_edits(words, edits):
    """一串替换 → 拼回一条指令。

    没被点名的词逐字保留，这是整套编号的全部意义 —— "只改该改的"不再是
    prompt 里的一句请求，是拼装方式决定的。span 0/0 是追加，replacement
    为空是删掉那一段。
    """
    out, cursor = [], 0
    for e in sorted((e for e in edits if e["span_start"]),
                    key=lambda e: e["span_start"]):
        out.extend(words[cursor:e["span_start"] - 1])
        if e["replacement"].strip():
            out.append(e["replacement"].strip())
        cursor = e["span_end"]
    out.extend(words[cursor:])
    for e in edits:
        if not e["span_start"] and e["replacement"].strip():
            out.append(e["replacement"].strip())
    return " ".join(out).strip()


def schema_error(schema, json_obj):
    """按 schema 查形状。合规返回 None，不合规返回给模型看的一句话。

    形状（字段在不在、类型对不对、枚举收不收、整数越不越界）全交给 schema。
    同一个 schema 还作为 response_format 发出去，所以这里是兜底，不是主防线。
    留在 Python 里手写的只有 schema 表达不了的：跨字段、跨列表的自洽。
    """
    err = best_match(Draft7Validator(schema).iter_errors(json_obj))
    if err is None:
        return None
    where = "/".join(str(p) for p in err.absolute_path)
    return "{0}{1}".format("at '{0}': ".format(where) if where else "", err.message)


# response_format 只收 OpenAI strict 那个关键字子集，取值范围类的它不认，
# 发过去可能直接 400。本地校验要用全套，所以发出去之前先滤一遍：
# 界限在 Python 这头照查不误，重试提示里也说得出是哪个数越界了。
_WIRE_DROP = ("minItems", "maxItems", "minLength", "maxLength", "minimum", "maximum")


def wire_schema(schema):
    """schema → 能塞进 response_format 的那一份。"""
    if isinstance(schema, dict):
        return {k: wire_schema(v) for k, v in schema.items() if k not in _WIRE_DROP}
    if isinstance(schema, list):
        return [wire_schema(v) for v in schema]
    return schema


def strict_json(name, schema):
    """schema → call_mllm_refine 的 response_format。

    中转站认这个：实测 gpt-5.4 三次探测，字段名、类型、enum、嵌套数组、
    整数 enum 全部严格符合。回包前面仍带 <think> 块，_safe_json_loads 会剥掉。
    """
    return {"type": "json_schema",
            "json_schema": {"name": name, "strict": True,
                            "schema": wire_schema(schema)}}


def _span_props(n_words):
    """词编号区间那两个字段。0 表示"没有这一段"，所以下界是 0 不是 1。"""
    return {
        "span_start": {"type": "integer", "minimum": 0, "maximum": n_words},
        "span_end": {"type": "integer", "minimum": 0, "maximum": n_words},
    }


def review_schema(n_points, n_words):
    """reviewer 回包的形状。

    点号、状态号、词编号全是有界整数，界限写在 schema 里 —— 以前那些
    "这个引文是从哪儿抄的"要靠猜的问题，现在是 maximum 一行。
    """
    tc_props = {
        "analysis": {"type": "string", "minLength": 1},
        "point_id": {"type": "integer", "minimum": 1, "maximum": n_points},
        "clear": {"type": "boolean"},
        "ends_at": {"type": "string"},
        "matched_state_id": {"type": "integer", "minimum": 0,
                             "maximum": 2 * n_points},
        "why": {"type": "string", "minLength": 1},
    }
    tc_props.update(_span_props(n_words))
    oi_props = {
        "analysis": {"type": "string", "minLength": 1},
        "kind": {"type": "string", "enum": list(VALID_KINDS)},
        "problem": {"type": "string", "minLength": 1},
        "must_change": {"type": "boolean"},
    }
    oi_props.update(_span_props(n_words))
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["taxonomy_clarity", "other_issues", "reason"],
        "properties": {
            "taxonomy_clarity": {
                "type": "array",
                # 每个点至少报一条。多报不拦：一张图两个人时一个点管着俩，
                # 模型按人各报一条。逐点报齐由下面 point_id 的覆盖检查兜。
                "minItems": n_points,
                "items": {"type": "object", "additionalProperties": False,
                          "required": sorted(tc_props), "properties": tc_props},
            },
            "other_issues": {
                "type": "array",
                "items": {"type": "object", "additionalProperties": False,
                          "required": sorted(oi_props), "properties": oi_props},
            },
            "reason": {"type": "string", "minLength": 1},
        },
    }


def rewrite_schema(n_problems, n_words):
    """generator 回包的形状。它不产出判定，只产出一串替换。"""
    edit_props = {
        "analysis": {"type": "string", "minLength": 1},
        "answers": {"type": "array", "minItems": 1,
                    "items": {"type": "integer", "minimum": 1,
                              "maximum": n_problems}},
        "replacement": {"type": "string"},
    }
    edit_props.update(_span_props(n_words))
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["edits", "subject_ref", "reason"],
        "properties": {
            "edits": {
                "type": "array",
                "items": {"type": "object", "additionalProperties": False,
                          "required": sorted(edit_props),
                          "properties": edit_props},
            },
            "subject_ref": {"type": "string", "minLength": 1},
            "reason": {"type": "string", "minLength": 1},
        },
    }


def span_error(e, what):
    """词编号区间本身讲不讲得通。两个数在不在界内 schema 管了，配对要自己查。"""
    if bool(e["span_start"]) != bool(e["span_end"]):
        return ("{0}: 'span_start' and 'span_end' are {1} and {2}; a range needs "
                "both numbers, and 0 for both means there is no such range"
                .format(what, e["span_start"], e["span_end"]))
    if e["span_end"] < e["span_start"]:
        return ("{0}: 'span_end' ({1}) is before 'span_start' ({2}); the range runs "
                "left to right".format(what, e["span_end"], e["span_start"]))
    return None


def make_review_verifier(schema, words, states):
    """校验 reviewer 回包。

    形状（字段在不在、类型对不对、枚举收不收、编号越不越界）全归 schema，
    同一份 schema 还当 response_format 发出去。这里只留 schema 表达不了的：
    跨字段的自洽、跨列表的重复、以及"每个点都得报到"。

    措辞一概不查 —— 措辞正是这一步要让模型自己判的东西，再用规则去卡就
    绕回 04 那个坑了。

    卡的东西要克制。实测过一版更严的：多要一个 changed 字段（Python 自己
    算得出来）、还要求每个 clear=false 的点在 issues 里再写一遍。模型顶不住，
    连着几轮回散文不回 JSON，重试打到 4/5。能自己算的不要问，同一个发现
    不要让它写两遍。verdict 和方向标签现在压根不问 —— 前者照两个列表算，
    后者照 matched_state_id 算。

    schema —— 同一份还当 response_format 发出去，两头查的是同一个东西
    words  —— 被送去审的那条切出来的词表，模型报的编号都对着它
    states —— restored_state，点号和状态号都由它的次序定
    """
    def _verify(json_obj, **kwargs):
        err = schema_error(schema, json_obj)
        if err:
            return False, None, err

        # --- 体系内的点逐点查 ---------------------------------------------
        tc = json_obj["taxonomy_clarity"]
        for i, e in enumerate(tc):
            where = "taxonomy_clarity[{0}]".format(i)
            err = span_error(e, where)
            if err:
                return False, None, err

            sid_src, sid_tgt = state_ids(e["point_id"])
            if not e["span_start"]:
                # 指不出承载句，却说这个点说清楚了 —— 自相矛盾
                if e["clear"]:
                    return False, None, (
                        "{0}: 'span_start' is 0, so the instruction never expresses "
                        "this point; 'clear' cannot be true".format(where))
                if e["matched_state_id"]:
                    return False, None, (
                        "{0}: 'span_start' is 0, so there is no clause to land "
                        "anywhere; 'matched_state_id' must be 0 as well"
                        .format(where))
                continue

            # 先说落到什么状态，再去对号。顺序反了就是先挑答案再找理由，
            # 311 条里 5 条方向判反全是这么来的。
            ends_at = _norm(e["ends_at"])
            if not ends_at:
                return False, None, (
                    "{0}: 'ends_at' must say what state this clause drives the "
                    "picture to, decided from the clause alone, before you compare "
                    "it with the two numbered states".format(where))
            if DEGENERATE_ENDS_AT.match(ends_at.replace(" ", "")):
                return False, None, (
                    "{0}: 'ends_at' is {1!r}, which is a label rather than a state. "
                    "Say what the picture actually ends up looking like, in your own "
                    "words, and only then pick the number of the state it matches"
                    .format(where, e["ends_at"]))

            # 状态号必须是这个点自己那两个之一。以前这里要拿词集合交集去猜
            # 引文抄的是哪一行，读串行（抄了 A' 的描述却报 A）根本判不出来；
            # 现在就是个整数属不属于这一对。
            if e["matched_state_id"] and e["matched_state_id"] not in (sid_src,
                                                                      sid_tgt):
                return False, None, (
                    "{0}: 'matched_state_id' is {1}, which is not one of the two "
                    "states printed for point {2} ({3} is the value in this photo, "
                    "{4} the post-edit value). Reread those two lines and give the "
                    "number of the one 'ends_at' matches".format(
                        where, e["matched_state_id"], e["point_id"],
                        sid_src, sid_tgt))

        # 每个点都得报到。schema 只卡了条数，卡不住"报的是不同的点" ——
        # 一个点报三遍、另两个点没人管，条数照样够。
        missing = [p for p in range(1, len(states) + 1)
                   if not any(e["point_id"] == p for e in tc)]
        if missing:
            return False, None, (
                "no entry in 'taxonomy_clarity' has 'point_id' {0}; every point has "
                "to be audited. Reporting a point more than once is fine (once per "
                "person when it applies to several), leaving one out is not"
                .format(", ".join(str(p) for p in missing)))

        # --- 体系外的问题 --------------------------------------------------
        issues = json_obj["other_issues"]
        for i, e in enumerate(issues):
            where = "other_issues[{0}]".format(i)
            err = span_error(e, where)
            if err:
                return False, None, err
            # 0/0 只留给 subject_ref 那一类 —— 它不落在指令的任何一段词上，
            # 靠改 subject_ref 字段来答。别的 kind 报 0/0 就是没指落点。
            if not e["span_start"] and e["kind"] != "subject_ref":
                return False, None, (
                    "{0}: 'span_start' is 0, which is reserved for a problem with "
                    "HOW IT REFERS TO THE SUBJECT, but 'kind' is {1!r}. Give the "
                    "word range of the clause you examined".format(where, e["kind"]))

        # must_change=false 的直接扔掉，不打回重试 —— 跟 02 收分数一个道理：
        # 自己判得出来的不要多花一轮调用。留着会拿好句子去换新的。
        #
        # 早先这里靠关键词表匹配 problem（"no issue"、"correctly aims back at A"…），
        # 是错的：枚举不完，模型换个说法就漏，卡宽了又误伤真问题 —— 跟 04 那个
        # 禁词表一个坑。改成让模型自己填一个布尔字段。
        kept, dropped = [], []
        for e in issues:
            (kept if e["must_change"] else dropped).append(e)
        json_obj["other_issues"] = issues = kept
        json_obj["dropped_issues"] = dropped

        # 体系点的方向 CHECK 1 已经逐点判过了，不许在 other_issues 里以 direction
        # 再报一遍。实测过：pico_sft_19301_v0 逐点全判朝 A 去，却又在 other_issues
        # 里报了两条 direction 说"这句朝着 A 去所以不对" —— 同一句两种结论，
        # generator 照着单子改，把已经对的句子越改越远，3 轮修不干净。
        # 只拦 direction：同一句话的左右指代不清是另一回事，那个得让它报。
        # 认这个重复以前要拿归一化的引文互相找子串，现在是两段词编号有没有交集。
        for i, e in enumerate(issues):
            if e["kind"] != "direction":
                continue
            for pt in tc:
                if not spans_overlap(e, pt):
                    continue
                return False, None, (
                    "other_issues[{0}] reports 'direction' on words {1}-{2}, but "
                    "those words are taxonomy point {3}, whose direction you already "
                    "judged in 'taxonomy_clarity'. Judge each taxonomy point's "
                    "direction once, there only; 'other_issues' is for the clauses "
                    "that are NOT taxonomy points".format(
                        i, e["span_start"], e["span_end"], pt["point_id"]))

        # 把每段词编号对应的原文填回去。模型没打过这些字，是 Python 从词表切的，
        # 所以存出来的 stated_as 跟原文对不上这件事在构造上不可能发生 —— 以前
        # 那条逐字核对的检查，现在是一次赋值。留着是为了事后翻记录时看得懂。
        for e in tc + issues + dropped:
            e["stated_as"] = span_text(words, e)

        # verdict 照两个列表算，压根不问模型 —— 它跟列表打架的时候列表才是账，
        # 问出来再拿去对自洽只是白添一类重试。
        json_obj["verdict"] = "ok" if not needs_rewrite(json_obj) else "needs_rewrite"

        return True, json_obj, None

    return _verify


def needs_rewrite(review):
    """这份审计结果要不要交给 generator。

    三种要改：体系点没说清楚、体系点指反了或没指方向、体系外报了问题。
    """
    for e in review["taxonomy_clarity"]:
        if not e["clear"]:
            return True
        if e["matched_state_id"] != state_ids(e["point_id"])[0]:
            return True
    return bool(review["other_issues"])


def make_rewrite_verifier(schema, words, problems):
    """校验 generator 回包。它不产出判定，只产出一串替换。

    收到的是逐条替换而不是一整条新指令，能查的东西就比以前多一档。以前只
    拿得到成品，唯一问得出口的是"跟上一版一样不一样"；至于有没有顺手把
    没人抱怨的句子也润色了，事后 diff 也分不清那是修复的连带还是多余的手笔。
    现在每条替换自己说了落在哪几个词、答的是哪条问题，于是：
      - 该改的都改了没有 —— 数问题编号
      - 改的是不是点名那处 —— 比词编号
      - 没点名的地方动没动 —— 不用查。那些词根本不经过模型的手，
        apply_edits 从原词表里原样拼回去。

    schema   —— 同一份还当 response_format 发出去，两头查的是同一个东西
    words    —— 上一版切出来的词表，模型报的编号都对着它
    problems —— collect_problems 那张单子，次序就是 prompt 里的编号
    """
    def _verify(json_obj, **kwargs):
        err = schema_error(schema, json_obj)
        if err:
            return False, None, err

        edits = json_obj["edits"]
        for i, e in enumerate(edits):
            err = span_error(e, "edits[{0}]".format(i))
            if err:
                return False, None, err

        # 两条 edit 不许压在同一批词上：apply_edits 按 span_start 顺序拼，
        # 重叠会把中间那几个词吃掉或者吐两遍。
        for i, a in enumerate(edits):
            for j, b in enumerate(edits[i + 1:], i + 1):
                if spans_overlap(a, b):
                    return False, None, (
                        "edits[{0}] covers words {1}-{2} and edits[{3}] covers words "
                        "{4}-{5}; they overlap. Each word can be replaced once — "
                        "merge them into one edit".format(
                            i, a["span_start"], a["span_end"],
                            j, b["span_start"], b["span_end"]))

        # 每条 edit 得落在它自称要答的那条问题指的地方。不查这个，"只改该改的"
        # 就只剩 prompt 里一句请求 —— 它可以挂着 1 号问题的名去改别处的词。
        for i, e in enumerate(edits):
            for num in e["answers"]:
                p = problems[num - 1]
                where = "edits[{0}] answers problem {1}".format(i, num)
                if p["subject_scoped"]:
                    return False, None, (
                        "{0}, which is about HOW IT REFERS TO THE SUBJECT and is "
                        "not a clause of the instruction. Fix it in the "
                        "'subject_ref' field and drop this edit".format(where))
                if not p["span_start"]:
                    if e["span_start"]:
                        return False, None, (
                            "{0}, which says the instruction never expresses that "
                            "point, so there is nothing to replace. Answer it with "
                            "an edit whose range is 0 to 0 — the 'replacement' is "
                            "appended as a new clause".format(where))
                    continue
                if not e["span_start"]:
                    return False, None, (
                        "{0}, which sits on words {1}-{2}, but this edit's range is "
                        "0 to 0 (append). Replace those words instead".format(
                            where, p["span_start"], p["span_end"]))
                if (e["span_start"] < p["span_start"] - SPAN_SLACK
                        or e["span_end"] > p["span_end"] + SPAN_SLACK):
                    return False, None, (
                        "{0}, which sits on words {1}-{2}, but this edit replaces "
                        "words {3}-{4}. Stay on the words the audit named; a word or "
                        "two either side is fine when the grammar needs it, the rest "
                        "of the instruction is not yours to touch".format(
                            where, p["span_start"], p["span_end"],
                            e["span_start"], e["span_end"]))

        # 单子上每条都得有人答。漏掉的那条问题原样留在指令里，下一轮 reviewer
        # 照样报出来，白烧一轮。
        answered = {n for e in edits for n in e["answers"]}
        missing = [i + 1 for i, p in enumerate(problems)
                   if not p["subject_scoped"] and i + 1 not in answered]
        if missing:
            return False, None, (
                "no edit answers problem {0}. Every problem on the list needs an "
                "edit naming its number in 'answers'".format(
                    ", ".join(str(n) for n in missing)))

        instruction = apply_edits(words, edits)
        if not instruction:
            return False, None, (
                "your edits delete every word of the instruction. Fix the clauses "
                "the audit named; the rest of it has to survive")
        if _norm(instruction) == _norm(" ".join(words)):
            return False, None, (
                "your edits leave the instruction exactly as it was, so the problems "
                "listed above are still in it. Rewrite the clauses they name, or "
                "delete an offending clause outright with an empty 'replacement'")

        json_obj["instruction"] = instruction
        return True, json_obj, None

    return _verify


def review_once(record, image_path, instruction, words, subject_ref, restored_text,
                engine):
    """审一次。失败抛异常。"""
    states = record["reverse_info"]["restored_state"]
    schema = review_schema(len(states), len(words))
    return call_mllm_refine(
        prompt=build_review_prompt(record, instruction, words, subject_ref,
                                   restored_text),
        image_paths=[str(image_path)],
        engine=engine,
        temperature=0.0,
        response_format=strict_json("review", schema),
        post_verification_func=make_review_verifier(schema, words, states),
    )


def rewrite_once(record, image_path, instruction, words, subject_ref, restored_text,
                 review, engine):
    """改一次。失败抛异常。"""
    states = record["reverse_info"]["restored_state"]
    problems = collect_problems(review, states)
    schema = rewrite_schema(len(problems), len(words))
    result = call_mllm_refine(
        prompt=build_rewrite_prompt(record, instruction, words, subject_ref,
                                    restored_text, problems),
        image_paths=[str(image_path)],
        engine=engine,
        temperature=0.0,
        response_format=strict_json("rewrite", schema),
        post_verification_func=make_rewrite_verifier(schema, words, problems),
    )
    # verifier が apply_edits 済みの instruction を埋め込んでいる
    return result


def verify(record, image_path, reviewer_engine, generator_engine, max_rounds):
    """審 → 改 → 再審，最多 max_rounds 轮。失败抛异常。

    产出字段跟以前兼容：taxonomy_clarity / other_issues / instruction /
    subject_ref / reason / changed / clean / n_rewrites / rounds。
    tc 里多了 stated_as（词编号区间对应的原文），方便事后翻记录。
    """
    original = record["reverse_info"]["instruction"]
    restored_text = build_restored_text(record)

    instruction = original
    subject_ref = record["reverse_info"]["subject_ref"]
    words = tokenize(instruction)
    rounds = []
    review = review_once(record, image_path, instruction, words, subject_ref,
                         restored_text, reviewer_engine)
    reason = review["reason"]

    for n in range(1, max_rounds + 1):
        if not needs_rewrite(review):
            break
        states = record["reverse_info"]["restored_state"]
        problems = collect_problems(review, states)
        rounds.append({
            "round": n,
            "reviewed": instruction,
            "verdict": review["verdict"],
            "problems": format_problems(problems, words),
            "review_reason": review["reason"],
        })
        fix = rewrite_once(record, image_path, instruction, words, subject_ref,
                           restored_text, review, generator_engine)
        instruction = fix["instruction"].strip()
        subject_ref = fix["subject_ref"].strip()
        reason = fix["reason"]
        words = tokenize(instruction)
        rounds[-1]["rewritten_to"] = instruction
        rounds[-1]["rewrite_reason"] = reason
        review = review_once(record, image_path, instruction, words, subject_ref,
                             restored_text, reviewer_engine)

    return {
        "taxonomy_clarity": review["taxonomy_clarity"],
        "other_issues": review["other_issues"],
        "instruction": instruction,
        "subject_ref": subject_ref,
        "reason": reason,
        "changed": _norm(instruction) != _norm(original),
        "clean": not needs_rewrite(review),
        "n_rewrites": len(rounds),
        "rounds": rounds,
    }


def main():
    ap = argparse.ArgumentParser(description="读图复核反向指令，不干净就重写")
    ap.add_argument("--input_file", required=True,
                    help="04 的产物 hc_labeled.jsonl")
    ap.add_argument("--input_image_dir", required=True,
                    help="图片目录，文件名为 <ImageID>.jpg")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--image_key", default="real_image_ref",
                    help="记录里存图片文件名的字段名")

    # 阈值参数（与 04 相同）
    ap.add_argument("--min_short_side", type=int, default=512,
                    help="短边 >= 这个值才处理")
    ap.add_argument("--min_aesthetic_clip", type=float, default=5.0,
                    help="CLIP 美感分 >= 这个值才处理")
    ap.add_argument("--min_image_aesthetic", type=int, default=6,
                    help="02 的 VLM 美感分 >= 这个值才处理")

    ap.add_argument("--output_scan_root",
                    help="扫描根：递归找所有 subset 的 hc_labeled.jsonl，"
                         "从中构建 (图,指令) → verify_info 映射，已处理过的直接复用。"
                         "指到 <source_name> 那一层，与 --output_file 同源。不传则不复用")
    ap.add_argument("--reviewer_engine", default=REVIEWER_ENGINE,
                    help="审的那个。判断力够就行，不用最强的")
    ap.add_argument("--generator_engine", default=GENERATOR_ENGINE,
                    help="改的那个。错都出在动笔，强模型放这儿")
    ap.add_argument("--max_rounds", type=int, default=MAX_ROUNDS,
                    help="最多改几轮。一轮 = 改一次 + 再审一次")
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

    # 2. 读取输出文件已有记录
    existing_records, existing_uid_dict = load_jsonl_values(args.output_file, "uid")
    if existing_records:
        log.info("输出文件已有 %d 条记录", len(existing_records))

    # 3. 阈值筛选 —— 不满足的原样写出
    passed_records, filtered_out_records, filter_stats = filter_records(
        input_records,
        args.min_short_side,
        args.min_aesthetic_clip,
        args.min_image_aesthetic,
    )
    log.info("阈值筛选：%d 条通过，%d 条筛掉（人像检测 %d，短边 %d，CLIP美感 %d，"
             "分类 %d，肖像判断 %d，VLM美感 %d，无judge_info %d，无fix_info %d，无reverse_info %d）",
             filter_stats["passed"], len(filtered_out_records),
             filter_stats["fail_human_centric"],
             filter_stats["fail_short_side"],
             filter_stats["fail_aesthetic_clip"],
             filter_stats["fail_in_taxonomy"],
             filter_stats["fail_is_portrait"],
             filter_stats["fail_image_aesthetic"],
             filter_stats["fail_no_judge_info"],
             filter_stats["fail_no_fix_info"],
             filter_stats["fail_no_reverse_info"])

    # 4. 拆分交集/差集
    has_complete_results, to_process_records = split_has_complete_and_todo(
        passed_records, existing_uid_dict, "uid")
    log.info("交集/差集拆分：%d 条已有且完整（交集），%d 条待处理（差集）",
             len(has_complete_results), len(to_process_records))

    # 5. 写交集（w 模式，一次性写入）
    write_jsonl_file(args.output_file, has_complete_results, mode="w")
    log.info("写入交集 %d 条（覆盖模式）", len(has_complete_results))

    # 6. 追加筛掉的记录（a 模式）
    if filtered_out_records:
        write_jsonl_file(args.output_file, filtered_out_records, mode="a")
        log.info("追加筛选掉的记录 %d 条", len(filtered_out_records))

    # 7. 从所有 subset 已有输出读盘构建 (图,指令) → verify_info 映射
    uid_to_info_map = {}
    if args.output_scan_root:
        log.info("构建记录级 verify 映射（扫描 %s）...", args.output_scan_root)
        uid_to_info_map = load_seen_uid_to_verify_info(
            out_path, args.output_scan_root)
        log.info("记录级 verify 映射：已有 %d 条", len(uid_to_info_map))

    # 8. 找出需要处理的记录（差集里还没有 verify_info 的记录）
    already_verified_records = []
    need_verify_records = []
    for r in to_process_records:
        uid = r.get("uid")
        if uid and uid in uid_to_info_map:
            r["verify_info"] = uid_to_info_map[uid]
            already_verified_records.append(r)
        else:
            need_verify_records.append(r)

    log.info("映射命中：%d 条已复核（贴 verify_info），%d 条需要处理",
             len(already_verified_records), len(need_verify_records))

    # 9. 追加映射命中的记录（a 模式）
    if already_verified_records:
        write_jsonl_file(args.output_file, already_verified_records, mode="a")
        log.info("追加映射命中的记录 %d 条", len(already_verified_records))

    # 10. 并发处理需要 VLM 的记录
    if not need_verify_records:
        log.info("所有记录已处理完毕，无需调用 VLM")
        return

    log.info("开始处理 %d 条记录（reviewer=%s / generator=%s / 最多 %d 轮）",
             len(need_verify_records), args.reviewer_engine, args.generator_engine,
             args.max_rounds)

    images_dir = Path(args.input_image_dir)
    processed_count = 0
    error_count = 0
    clean_count = 0
    rewritten_count = 0
    unresolved_count = 0
    lock = threading.Lock()

    def verify_one_record(r):
        image_path = images_dir / r[args.image_key]
        try:
            verify_info = verify(r, image_path, args.reviewer_engine,
                               args.generator_engine, args.max_rounds)
            return r, verify_info, None
        except Exception as exc:
            return r, None, str(exc)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(verify_one_record, r) for r in need_verify_records]
        for fut in as_completed(futures):
            record, verify_info, error = fut.result()

            with lock:
                if error:
                    error_count += 1
                    log.error("处理失败 %s: %s", record.get("uid"), error)
                    # 错误的记录不写出，下次重跑会再试
                    continue

                record["verify_info"] = verify_info
                processed_count += 1

                if verify_info["clean"]:
                    clean_count += 1
                if verify_info["changed"]:
                    rewritten_count += 1
                if not verify_info["clean"]:
                    unresolved_count += 1

                # 边处理边追加写入（a 模式）
                write_jsonl_file(args.output_file, [record], mode="a")

                log.info("[%d/%d] %s: %s（改了 %d 轮）",
                        processed_count, len(need_verify_records),
                        record.get("uid"),
                        "干净" if verify_info["clean"] else "仍有问题",
                        verify_info["n_rewrites"])

    log.info("处理完成：成功 %d 条（一次过 %d / 重写 %d / 改不干净 %d），失败 %d 条",
             processed_count, clean_count, rewritten_count, unresolved_count, error_count)
    log.info("→ %s", out_path)


if __name__ == "__main__":
    main()
