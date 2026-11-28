# encoding=utf-8
"""历史实现：已迁入 08，仍使用旧版输入字段；当前 v10 格式尚未接入。

拿 A（自然图）和 A'（07 判过合格的那张）两张真图，复核 06 写的反向指令。

06 的 05_verify_reverse_instruction 只有 A 一张图——`restored_state.in_target`
是 04 对 A' 的**推测**，写的时候 A' 还不存在。07 把 A' 判出来之后，这份推测
第一次能被真图核对。这一步就做这个核对，不干净就照真图改。

**跟 06 的 05 是同一套 reviewer / generator 结构**（审 → 改 → 再审，最多
`--max_rounds` 轮，两次独立生成不合在一起——理由见 05 的 docstring），
但多了一步：reviewer 先把 `in_source`/`in_target` 两条印出来的猜测，改成
它自己对着两张真图写的 `in_source_actual`/`in_target_actual`；后面的清晰度、
指代、方向判断，全部对着这两条改过的值算，不再看印出来的猜测。
**错在哪一层就修哪一层**：04 猜错的地方，这一步纠正的是猜测本身
（`corrected_text`），不是绕开猜测直接改指令。

**只改文本，不碰图**：A' 是 02 判过合格、花过钱的图，这一步无论怎么重跑
都不会碰它、不会触发重新生成。断点续传按 uid 认，跟 02 的状态完全解耦。

**产出字段是 `verify_on_target_info`，不是覆盖 `verify_info`**：06 写的
`verify_info.instruction` 保留在记录里不动，方便回头对比"06 猜的" vs
"07 用真图纠正后的"。下游谁读哪个字段，这份脚本不管——它只多写一份产出。

**缺 A' 默认当场报错退出**，不是悄悄跳过。跳过是这个流水线最阴的一类错——
不报错、不花钱、日志里一行"跳过"滑过去，产出少了一批却看不出来。要在缺图的
情况下先复核手上那批，得显式加 `--allow_missing_target`。A' 是 01/02 的活
（判池子 → 判生成，要花钱），这一步只改文本，缺了就回去跑 01/02。

**两种跳过性质不同，处理也不同**：
  没有 `reverse_info`（06 压根没写反向指令）  永久没条件，原样写出、记进 done
  有 `reverse_info` 但缺 A'（02 还没跑到它）  **暂时**没条件，绝不写出
断点续传按 uid 认，把"暂时没条件"写出去就等于宣布它永远不用复核——等 02
补上 A' 之后再也不会看它一眼。

输出到 --output_file：原记录 + verify_on_target_info。**不删记录**，
改满 --max_rounds 轮还没干净的留着，`verify_on_target_info.clean=false`
标出来，别在这里删。

    python3 -m src.old_03_verify_on_target \\
        --input_file      ../06_match_src_image_instruction/outputs/05_verify_reverse_instruction/.../hc_labeled.jsonl \\
        --selected_file   ../07_generate_tgt_image/outputs/pico-banana-400k/pico/sft/selected_images.jsonl \\
        --input_image_dir .../pico_download/outputs/source_images \\
        --image_key       real_image_ref \\
        --output_file     outputs/pico-banana-400k/pico/sft/verify_on_target.jsonl
"""
import argparse
import json
import logging
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# 使用完整包名复用 07 的模型客户端，不复制凭证，也不占用另一套 src 包。
from importlib import import_module

pipeline_root = str(Path(__file__).resolve().parents[2])
if pipeline_root not in sys.path:
    sys.path.insert(0, pipeline_root)
call_mllm_refine = import_module("07_generate_tgt_image.src.llm_client.llm_client").call_mllm_refine

if __package__:
    from .verify_prompts import (VERIFY_REVERSE_ON_TARGET_REVIEW_PROMPT,
                                 VERIFY_REVERSE_ON_TARGET_REWRITE_PROMPT)
else:
    from verify_prompts import (VERIFY_REVERSE_ON_TARGET_REVIEW_PROMPT,
                                VERIFY_REVERSE_ON_TARGET_REWRITE_PROMPT)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 跟 06 的 05 一样：两头都用 gpt-5.4，拆开的收益在"审的和改的是两次独立生成"，
# 不在换模型。
REVIEWER_ENGINE = "gpt-5.4"
GENERATOR_ENGINE = "gpt-5.4"

MAX_ROUNDS = 3

VALID_KINDS = ("self_sufficiency", "subject_ref", "grounding", "side_ambiguity",
              "direction")

TOWARD_A, TOWARD_TARGET, TOWARD_UNCLEAR = "A", "A-prime", "unclear"


# --- 文本工具：跟 06 的 05_verify_reverse_instruction.py 里的同名函数逐字一致。
# 复制不是偷懒——这几个函数是纯文本比对，不依赖任何领域状态，07 没有理由
# import 06 的内部模块去共用它们（那会让 07 依赖 06 的目录结构）。跟 llm_client
# 一样的处理方式：复制一份，各自维护。

def _norm(s):
    """压掉空白和标点差异再比对——模型引用时经常把换行变空格、改标点。"""
    return "".join(c for c in " ".join(s.split()).lower() if c.isalnum() or c == " ")


def _norm_toward(v):
    """归一化 goes_toward。收不下的返回 None，交给校验器打回。

    ⚠ A-prime 那几种写法必须先认掉。撇号是 A 和 A' 唯一的区别，先
    replace("'", "") 再比就把 "A'" 认成了 "A"。
    """
    if not isinstance(v, str):
        return None
    t = " ".join(v.split()).lower().replace("_", "-").replace("’", "'")
    if t in ("", "none", "n/a"):
        return ""
    if t in ("a'", "a-prime", "a prime", "aprime", "a'-prime", "target",
             "toward a'", "toward-a-prime", "a-target"):
        return TOWARD_TARGET
    if t in ("a", "source", "toward a", "toward-a", "a-source"):
        return TOWARD_A
    if t in ("unclear", "unknown", "neither", "ambiguous", "none-of-these"):
        return TOWARD_UNCLEAR
    return None


STOPWORDS = frozenset("""
a an the this that these those and or but of in on at to from with into onto over
under above below is are was were be been being has have had do does did it its
their his her them they he she him you your i we our as by for so than then there
here more most less least very much any all some each both either only just still
already yet also same other another such if while when where
""".split())


def _content(s):
    """内容词集合。虚词和单字母扣掉——它们撑不起"这句引自那一行"。"""
    return {w for w in _norm(s).split() if w not in STOPWORDS and len(w) > 1}


ELLIPSIS = ("...", "…", " .. ")


def quotes_from(quote, audited_norm):
    """stated_as 是不是真从被审那条里引的？逐字命中，或按省略号切开后每段都命中。"""
    q = _norm(quote)
    if q and q in audited_norm:
        return True
    t = quote
    for e in ELLIPSIS:
        t = t.replace(e, "\x00")
    if "\x00" not in t:
        return False
    parts = [_norm(p) for p in t.split("\x00")]
    parts = [p for p in parts if p]
    return bool(parts) and all(p in audited_norm for p in parts)


def which_side_for_point(quote, in_source_actual, in_target_actual):
    """matched_value 引的是这一个点的 in_source_actual 还是 in_target_actual？

    跟 06 的 which_side 同一套内容词比较法，但只在**这一个点自己的两条**
    里判——不像 06 那样要在全部点里搜，因为这两条是 reviewer 这次响应里
    现写的，跟 matched_value 天然是同一个点，不存在"引错点"的问题。
    """
    q = _content(quote)
    if not q:
        return None
    src, tgt = _content(in_source_actual), _content(in_target_actual)
    if len(q & (src | tgt)) * 2 < len(q):   # 这句压根不像是从这两条里引的
        return None
    ns, nt = len(q & (src - tgt)), len(q & (tgt - src))
    if ns == nt:                            # 区分不开：全是两条共有的词
        return None
    return TOWARD_A if ns > nt else TOWARD_TARGET


def point_decidable(in_source_actual, in_target_actual):
    """这个点的两条描述够不够区分，能不能靠引文判方向。跟 06 的 states_decidable
    同一个自检法：拿两条自己去问 which_side_for_point，答不对就是判不了。
    """
    return (which_side_for_point(in_source_actual, in_source_actual, in_target_actual) == TOWARD_A
            and which_side_for_point(in_target_actual, in_source_actual, in_target_actual) == TOWARD_TARGET)


def build_restored_text(record):
    """reverse_info.restored_state → prompt 里"预测，未经核实"那一段。
    04 写的猜测，原样印出来给 reviewer 去核对、纠正。
    """
    lines = []
    for e in record["reverse_info"]["restored_state"]:
        lines.append(
            "  - {0} / {1}\n      in this photo (A): {2}\n      after the forward edit (A'): {3}"
            .format(e["category"], e["subcategory"], e["in_source"], e["in_target"]))
    return "\n".join(lines) if lines else "  (none)"


def build_corrected_text(review):
    """review 里 reviewer 自己写的 in_source_actual/in_target_actual → generator
    要对齐的那段。这是**纠正后**的值，取代 04 的猜测——错在 restored_state
    那一层，就在这里把它换掉，指令照换掉之后的值改。
    """
    lines = []
    for e in review["taxonomy_clarity"]:
        tag = "  [unchanged in both photos — nothing to restore]" if e.get("unchanged_in_pair") else ""
        lines.append(
            "  - {0} / {1}\n      in this photo (A): {2}\n      after the forward edit (A'): {3}{4}"
            .format(e["category"], e["subcategory"],
                    e["in_source_actual"], e["in_target_actual"], tag))
    return "\n".join(lines) if lines else "  (none)"


def build_review_prompt(record, instruction, subject_ref, restored_text):
    """审的 prompt。forward 摆进去是给 reviewer 一个"应该改成什么"的预期，
    真正核对靠的是两张图，不是这句话。
    """
    return VERIFY_REVERSE_ON_TARGET_REVIEW_PROMPT.format(
        forward_text=record["fix_info"]["instruction"],
        reverse_text=instruction,
        subject_ref=subject_ref,
        restored_text=restored_text)


def format_problems(review):
    """reviewer 的两个列表 → 给 generator 看的问题清单。

    跟 06 的 format_problems 同一个思路，只是方向判断现在引用的是
    in_source_actual/in_target_actual（reviewer 自己纠正过的），不是
    04 的猜测。unchanged_in_pair 的点额外补一条——generator 不会自己去
    对两条状态是否相同，得直接告诉它"这条没什么可恢复的，别让指令去改它"。
    """
    lines = []
    for e in review["taxonomy_clarity"]:
        if e.get("unchanged_in_pair") and e.get("stated_as"):
            lines.append(
                "  - [unchanged: {0} / {1}] the clause {2!r} tells the reader to "
                "change something that is identical in both photos — there is "
                "nothing to restore here, drop the clause"
                .format(e["category"], e["subcategory"], e["stated_as"]))
        if not e["clear"]:
            lines.append(
                "  - [taxonomy: {0} / {1}] the clause {2} does not pin this down: {3}"
                .format(e["category"], e["subcategory"],
                        "{0!r}".format(e["stated_as"]) if e["stated_as"]
                        else "(the instruction never expresses this point)",
                        e["why"]))
        elif e.get("goes_toward") == TOWARD_TARGET:
            lines.append(
                "  - [direction: {0} / {1}] the clause {2!r} points at the post-edit "
                "value instead of the value in this photo (A): {3}"
                .format(e["category"], e["subcategory"], e["stated_as"], e["why"]))
        elif e.get("goes_toward") == TOWARD_UNCLEAR:
            lines.append(
                "  - [direction: {0} / {1}] the clause {2!r} names no direction, so it "
                "is unclear whether it undoes the edit or repeats it: {3}"
                .format(e["category"], e["subcategory"], e["stated_as"], e["why"]))
    for e in review["other_issues"]:
        lines.append("  - [{0}] {1!r}: {2}".format(e["kind"], e["quote"], e["problem"]))
    return "\n".join(lines) if lines else "  (none)"


def build_rewrite_prompt(record, instruction, subject_ref, corrected_text, review):
    """改的 prompt。只在 reviewer 判 needs_rewrite 时才建。"""
    return VERIFY_REVERSE_ON_TARGET_REWRITE_PROMPT.format(
        forward_text=record["fix_info"]["instruction"],
        reverse_text=instruction,
        subject_ref=subject_ref,
        corrected_text=corrected_text,
        problems_text=format_problems(review))


def make_review_verifier(audited_instruction, expected_points):
    """校验 reviewer 回包。

    结构跟 06 的 make_review_verifier 一样，多了 CHECK 0 那几个字段
    （in_source_actual/in_target_actual/in_source_ok/in_target_ok/
    unchanged_in_pair），并且方向判断现在拿 in_source_actual/in_target_actual
    当权威，不再依赖 record 里那份猜测。
    """
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        if json_obj.get("images_swapped") is True:
            return False, None, (
                "you reported images_swapped=true, but the image order is fixed: "
                "IMAGE 1 is always A' (the edited picture), IMAGE 2 is always A "
                "(the original). Look again — the forward instruction goes from "
                "IMAGE 2 to IMAGE 1. Re-check which photo is which and answer "
                "against the fixed order, do not report a swap")

        tc = json_obj.get("taxonomy_clarity")
        if not isinstance(tc, list):
            return False, None, (
                "'taxonomy_clarity' must be a list with one entry per taxonomy "
                "point ({0} of them)".format(expected_points))
        if len(tc) < expected_points:
            return False, None, (
                "'taxonomy_clarity' has {0} entries but there are {1} points to "
                "audit; report every one. You may report a point more than once "
                "(e.g. once per person when it applies to several), but every "
                "point must appear at least once".format(len(tc), expected_points))

        audited_norm = _norm(audited_instruction)
        for i, e in enumerate(tc):
            if not isinstance(e, dict):
                return False, None, "taxonomy_clarity[{0}] must be an object".format(i)
            for k in ("category", "subcategory", "why"):
                if not str(e.get(k, "")).strip():
                    return False, None, (
                        "taxonomy_clarity[{0}] is missing '{1}'".format(i, k))

            # --- CHECK 0: 纠正后的两条描述本身 -----------------------------
            for k in ("in_source_actual", "in_target_actual"):
                if not str(e.get(k, "")).strip():
                    return False, None, (
                        "taxonomy_clarity[{0}] is missing '{1}' — describe what "
                        "you actually see in that photo, in named values"
                        .format(i, k))
            for k in ("in_source_ok", "in_target_ok", "unchanged_in_pair"):
                if not isinstance(e.get(k), bool):
                    return False, None, (
                        "taxonomy_clarity[{0}]: '{1}' must be true or false"
                        .format(i, k))

            if not isinstance(e.get("clear"), bool):
                return False, None, (
                    "taxonomy_clarity[{0}]: 'clear' must be true or false".format(i))
            if "stated_as" not in e or not isinstance(e["stated_as"], str):
                return False, None, (
                    "taxonomy_clarity[{0}]: 'stated_as' must be a string (use \"\" "
                    "when the instruction never expresses this point)".format(i))

            quote = e["stated_as"].strip()
            if quote:
                if not quotes_from(quote, audited_norm):
                    return False, None, (
                        "taxonomy_clarity[{0}]: 'stated_as' is not a run of words "
                        "taken from the reverse instruction under audit. Copy one "
                        "uninterrupted stretch of it, character for character — do "
                        "not quote the printed guess lines or your own "
                        "in_source_actual/in_target_actual (those are not the "
                        "instruction). Use \"\" if the point is never expressed "
                        "there".format(i))
            elif e["clear"]:
                return False, None, (
                    "taxonomy_clarity[{0}]: 'stated_as' is empty, so the instruction "
                    "never expresses this point; 'clear' cannot be true".format(i))

            toward = _norm_toward(e.get("goes_toward"))
            if toward is None:
                return False, None, (
                    "taxonomy_clarity[{0}]: 'goes_toward' must be 'A' ('ends_at' "
                    "matches your in_source_actual), 'A-prime' (it matches your "
                    "in_target_actual) or 'unclear'".format(i))
            if quote and not toward:
                return False, None, (
                    "taxonomy_clarity[{0}]: 'goes_toward' is empty but 'stated_as' "
                    "quotes a clause; say which value that clause lands on"
                    .format(i))
            e["goes_toward"] = toward

            if quote and not str(e.get("ends_at", "")).strip():
                return False, None, (
                    "taxonomy_clarity[{0}]: 'ends_at' must say what state this "
                    "clause drives the picture to, decided from the clause alone, "
                    "before you compare it with in_source_actual/in_target_actual"
                    .format(i))

            # matched_value 必须真是 in_source_actual / in_target_actual 里的
            # 一句，Python 自己认它引的是哪一句，跟 goes_toward 对不上就打回。
            # 只在这个点自己够格分辨时查——分不开的点上模型怎么引都过不去。
            mv = str(e.get("matched_value", "")).strip()
            decidable = point_decidable(e["in_source_actual"], e["in_target_actual"])
            if quote and toward != TOWARD_UNCLEAR and decidable:
                if not mv:
                    return False, None, (
                        "taxonomy_clarity[{0}]: 'matched_value' must quote, "
                        "verbatim, whichever of your own two values 'ends_at' "
                        "matches".format(i))
                side = which_side_for_point(mv, e["in_source_actual"], e["in_target_actual"])
                if side is None:
                    return False, None, (
                        "taxonomy_clarity[{0}]: 'matched_value' is not a quote from "
                        "either of your own two values for this point. Copy "
                        "'in_source_actual' or 'in_target_actual' exactly as you "
                        "wrote it".format(i))
                if side != toward:
                    return False, None, (
                        "taxonomy_clarity[{0}]: 'matched_value' quotes the {1} value "
                        "but 'goes_toward' says {2}. Look at the two values again "
                        "and set 'goes_toward' to the one you actually quoted"
                        .format(i, side, toward))

        issues = json_obj.get("other_issues")
        if not isinstance(issues, list):
            return False, None, (
                "'other_issues' must be a list (empty when nothing else fails)")
        for i, e in enumerate(issues):
            if not isinstance(e, dict):
                return False, None, "other_issues[{0}] must be an object".format(i)
            for k in ("quote", "kind", "problem"):
                if not str(e.get(k, "")).strip():
                    return False, None, "other_issues[{0}] is missing '{1}'".format(i, k)
            if e["kind"] not in VALID_KINDS:
                return False, None, (
                    "other_issues[{0}]: 'kind' is {1!r}, must be one of {2}".format(
                        i, e["kind"], ", ".join(VALID_KINDS)))
            if not isinstance(e.get("must_change"), bool):
                return False, None, (
                    "other_issues[{0}]: 'must_change' must be true or false — say "
                    "outright whether this clause has to be changed. If your "
                    "'problem' text concludes the clause is actually correct, this "
                    "is false".format(i))

        kept, dropped = [], []
        for e in issues:
            (kept if e["must_change"] else dropped).append(e)
        json_obj["other_issues"] = issues = kept
        json_obj["dropped_issues"] = dropped

        if not str(json_obj.get("reason", "")).strip():
            return False, None, (
                "'reason' must say why it holds up, or the single most important "
                "thing wrong with it")

        for i, e in enumerate(issues):
            if e["kind"] != "direction":
                continue
            q = _norm(e["quote"])
            for pt in tc:
                sa = _norm(pt["stated_as"])
                if sa and (q in sa or sa in q):
                    return False, None, (
                        "other_issues[{0}] reports 'direction' on {1!r}, but that "
                        "clause is taxonomy point {2} / {3}, whose direction you "
                        "already judged as goes_toward={4!r}. Judge each taxonomy "
                        "point's direction once, in 'taxonomy_clarity' only; "
                        "'other_issues' is for the clauses that are NOT taxonomy "
                        "points".format(i, e["quote"], pt["category"],
                                        pt["subcategory"], pt["goes_toward"]))

        json_obj["verdict"] = "ok" if not needs_rewrite(json_obj) else "needs_rewrite"

        return True, json_obj, None

    return _verify


def needs_rewrite(review):
    """这份审计结果要不要交给 generator。

    四种要改：体系点没说清楚、体系点指反了或没指方向、unchanged 的点却被
    要求改、体系外报了问题。
    """
    for e in review["taxonomy_clarity"]:
        if not e["clear"]:
            return True
        if e.get("unchanged_in_pair") and e.get("stated_as"):
            return True
        if not e.get("unchanged_in_pair") and e.get("goes_toward") != TOWARD_A:
            return True
    return bool(review["other_issues"])


def make_rewrite_verifier(previous_instruction):
    """校验 generator 回包。跟 06 一样，只卡三个字段 + 必须真的改了。"""
    def _verify(json_obj, **kwargs):
        if json_obj is None:
            return False, None, "response is None or unparseable"
        if not isinstance(json_obj, dict):
            return False, None, (
                "expected a JSON object, got {0}".format(type(json_obj).__name__))

        ins = json_obj.get("instruction")
        if not isinstance(ins, str) or not ins.strip():
            return False, None, "'instruction' must be a non-empty string"
        if not str(json_obj.get("subject_ref", "")).strip():
            return False, None, "'subject_ref' must be a non-empty string"
        if not str(json_obj.get("reason", "")).strip():
            return False, None, "'reason' must say what you changed"

        if _norm(ins) == _norm(previous_instruction):
            return False, None, (
                "you returned the instruction unchanged; the problems listed above "
                "are still in it. Rewrite it so they are gone, or drop the "
                "offending clause")

        return True, json_obj, None

    return _verify


def review_once(record, image_paths, instruction, subject_ref, restored_text, engine):
    """审一次。失败抛异常。image_paths = [A' 的路径, A 的路径]，顺序固定，
    跟 prompt 里 IMAGE 1 / IMAGE 2 的说法对应。
    """
    return call_mllm_refine(
        prompt=build_review_prompt(record, instruction, subject_ref, restored_text),
        image_paths=image_paths,
        engine=engine,
        temperature=0.0,
        post_verification_func=make_review_verifier(
            instruction, len(record["reverse_info"]["restored_state"])),
    )


def rewrite_once(record, image_paths, instruction, subject_ref, corrected_text,
                 review, engine):
    """改一次。失败抛异常。"""
    return call_mllm_refine(
        prompt=build_rewrite_prompt(record, instruction, subject_ref,
                                    corrected_text, review),
        image_paths=image_paths,
        engine=engine,
        temperature=0.0,
        post_verification_func=make_rewrite_verifier(instruction),
    )


def verify(record, a_prime_path, a_path, reviewer_engine, generator_engine, max_rounds):
    """审 → 改 → 再审，最多 max_rounds 轮。失败抛异常。

    产出字段跟 06 的 verify_info 兼容：taxonomy_clarity / other_issues /
    instruction / subject_ref / reason / changed / clean / n_rewrites / rounds
    都在，含义是"最后一轮的"。
    """
    image_paths = [str(a_prime_path), str(a_path)]
    original = record["reverse_info"]["instruction"]
    restored_text = build_restored_text(record)

    instruction = original
    subject_ref = record["reverse_info"]["subject_ref"]
    rounds = []
    review = review_once(record, image_paths, instruction, subject_ref,
                         restored_text, reviewer_engine)
    reason = review["reason"]

    for n in range(1, max_rounds + 1):
        if not needs_rewrite(review):
            break
        corrected_text = build_corrected_text(review)
        rounds.append({
            "round": n,
            "reviewed": instruction,
            "verdict": review["verdict"],
            "problems": format_problems(review),
            "review_reason": review["reason"],
        })
        fix = rewrite_once(record, image_paths, instruction, subject_ref,
                           corrected_text, review, generator_engine)
        instruction = fix["instruction"].strip()
        subject_ref = fix["subject_ref"].strip()
        reason = fix["reason"]
        rounds[-1]["rewritten_to"] = instruction
        rounds[-1]["rewrite_reason"] = reason
        review = review_once(record, image_paths, instruction, subject_ref,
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


def load_selected(selected_file):
    """uid -> pool_path（A' 在盘上的路径）。02 的核心产出。"""
    out = {}
    for l in open(selected_file, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            out[r["uid"]] = r["pool_path"]
    return out


def load_done(out_path):
    """已写出的 uid（断点续传）。跟 06 的 05 一样，按 uid 认，不按字段判。"""
    if not Path(out_path).exists():
        return set()
    done = set()
    for line in open(out_path, encoding="utf-8"):
        if line.strip():
            uid = json.loads(line).get("uid")
            if uid:
                done.add(uid)
    return done


def main():
    ap = argparse.ArgumentParser(
        description="拿 A 和 A' 两张真图复核反向指令，不干净就照真图重写")
    ap.add_argument("--input_file", required=True,
                    help="06 的产物 hc_labeled.jsonl（已含 fix_info/reverse_info/verify_info）")
    ap.add_argument("--selected_file", required=True,
                    help="02 的核心产出 selected_images.jsonl，给出每个 uid 的 A' 路径")
    ap.add_argument("--input_image_dir", required=True,
                    help="自然图 A 所在目录，文件名为 record[image_key]")
    ap.add_argument("--image_key", default="real_image_ref")
    ap.add_argument("--output_file", required=True)
    ap.add_argument("--reviewer_engine", default=REVIEWER_ENGINE)
    ap.add_argument("--generator_engine", default=GENERATOR_ENGINE)
    ap.add_argument("--max_rounds", type=int, default=MAX_ROUNDS)
    ap.add_argument("--workers", type=int, default=4,
                    help="并发线程数。IO 密集型，4-8 合适；太高容易触发 429")
    ap.add_argument("--allow_missing_target", action="store_true",
                    help="有反向指令但 02 还没判出 A' 的，默认**当场报错退出** —— "
                         "缺图悄悄跳过是最难发现的一类错。加这个开关才允许跳过它们，"
                         "只复核手上已有 A' 的那批")
    args = ap.parse_args()

    out_path = Path(args.output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    records = [json.loads(l) for l in open(args.input_file, encoding="utf-8") if l.strip()]
    log.info("读入 %d 条记录", len(records))

    selected = load_selected(args.selected_file)
    log.info("selected_file 里有 %d 条判过合格的 A'", len(selected))

    # --- 开跑前把账算清 ---------------------------------------------------
    # 缺 A' 必须**当场吵出来**，不能跑的时候悄悄跳过。
    # 悄悄跳过是这个流水线最阴的一类错：不报错、不花钱、日志里一行 "跳过"
    # 滑过去，产出少了一批却看不出来 —— 跟 02 复用旧图那个坑同一个性质。
    #
    # 这里只报告 + 拦，**不生成**。A' 是 01/02 的活（判池子 → 判生成，要花钱），
    # 这一步只改文本。缺了就回去跑 01/02，别在这儿偷偷补。
    need = [r for r in records if "reverse_info" in r]
    have = [r for r in need if r.get("uid") in selected]
    missing = [r for r in need if r.get("uid") not in selected]
    log.info("06 给了 %d 条，其中 %d 条有反向指令要复核", len(records), len(need))
    log.info("  已有 A'，这一步能做的：%d 条", len(have))
    if missing:
        log.error("  **缺 A'，做不了的：%d 条** —— 02 还没给它们判出合格的编辑图",
                  len(missing))
        for uid in [r.get("uid") for r in missing[:10]]:
            log.error("      %s", uid)
        if len(missing) > 10:
            log.error("      …… 还有 %d 条", len(missing) - 10)
        if not args.allow_missing_target:
            log.error("")
            log.error("这一步只改文本，不生成图。A' 得回去跑 01/02：")
            log.error("    bash scripts/run.sh pico <subset>")
            log.error("跑完再回来。确认就是要先复核手上这 %d 条，加 "
                      "--allow_missing_target", len(have))
            return 1
        log.warning("  --allow_missing_target：跳过这 %d 条，只做手上的 %d 条。"
                    "它们**不写进产出**，等 02 补上 A' 后重跑会自动接上",
                    len(missing), len(have))

    # 没有 reverse_info 的（06 压根没写反向指令）是永久没条件，照 06 的规矩
    # 原样写出、记进 done。缺 A' 的是**暂时**没条件，绝不写出 —— 断点续传按
    # uid 认，写了就等于宣布它永远不用复核，等 02 补上 A' 也再不会看它一眼。
    skip_forever = [r for r in records if "reverse_info" not in r]
    records = have

    done = load_done(out_path)
    if done:
        before = len(records)
        records = [r for r in records if r.get("uid") not in done]
        skip_forever = [r for r in skip_forever if r.get("uid") not in done]
        log.info("断点续传：产出里已有 %d 条，本轮要复核 %d 条（原 %d）",
                 len(done), len(records), before)
    if not records and not skip_forever:
        log.info("没有要处理的记录。")
        return 0

    log.info("reviewer=%s / generator=%s / 最多 %d 轮",
             args.reviewer_engine, args.generator_engine, args.max_rounds)

    images_dir = Path(args.input_image_dir)

    def process_one(r):
        uid = r.get("uid")
        a_prime_path = Path(selected[uid])
        a_path = images_dir / r[args.image_key]
        if not a_prime_path.exists():
            return r, "error", "A' 不在盘上: {0}".format(a_prime_path)
        if not a_path.exists():
            return r, "error", "A 不在盘上: {0}".format(a_path)
        log.info("→ %s", uid)
        # 一条炸了不许带走剩下的，也不能写出——断点续传按 uid 认，写了就
        # 等于标成办完了。跟 06 的 05 同一个理由。
        try:
            info = verify(r, a_prime_path, a_path, args.reviewer_engine,
                          args.generator_engine, args.max_rounds)
        except Exception as exc:
            return r, "error", "{0}: {1}".format(type(exc).__name__, exc)
        return r, "done", info

    counters = {"clean": 0, "rewritten": 0, "unresolved": 0,
                "unclear_pt": 0, "wrong_dir": 0, "unchanged_kept": 0,
                "skip_forever": 0, "error": 0}
    errors = []
    round_hist = {}
    kind_count = {k: 0 for k in VALID_KINDS}
    lock = threading.Lock()

    with open(out_path, "a", encoding="utf-8") as fout:
        # 06 没写反向指令的，永久没条件，原样写出（跟 06 的 05 一个规矩：
        # 不删记录）。不进线程池，它们一次调用都不需要。
        if skip_forever:
            log.info("原样写出 %d 条：06 没写反向指令，永久没得复核", len(skip_forever))
            for r in skip_forever:
                counters["skip_forever"] += 1
                fout.write(json.dumps(r, ensure_ascii=False) + "\n")
            fout.flush()

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(process_one, r): r for r in records}
            for i, fut in enumerate(as_completed(futures), 1):
                r, status, info = fut.result()
                if status == "error":
                    log.error("[%d/%d] %s 失败，跳过不写出：%s",
                              i, len(records), r.get("uid"), info)
                    with lock:
                        counters["error"] += 1
                        errors.append((r.get("uid"), info))
                    continue
                else:
                    r["verify_on_target_info"] = info
                    log.info("[%d/%d] %s（改了 %d 轮）",
                             i, len(records), r.get("uid"), info["n_rewrites"])

                    with lock:
                        round_hist[info["n_rewrites"]] = \
                            round_hist.get(info["n_rewrites"], 0) + 1

                        for rd in info["rounds"]:
                            log.info("    第 %d 轮 %s: %s",
                                     rd["round"], rd["verdict"], rd["review_reason"])
                            for line in rd["problems"].splitlines():
                                log.info("    %s", line)
                            log.info("    → %s", rd.get("rewritten_to", "(没改成)"))

                        for e in info["taxonomy_clarity"]:
                            if not e["clear"]:
                                counters["unclear_pt"] += 1
                                log.info("    仍不清楚 %s/%s: %s",
                                         e["category"], e["subcategory"], e["why"])
                            elif e.get("unchanged_in_pair") and e.get("stated_as"):
                                counters["unchanged_kept"] += 1
                                log.info("    仍在改一个两图相同的点 %s/%s: %s",
                                         e["category"], e["subcategory"], e["stated_as"])
                            elif not e.get("unchanged_in_pair") and e["goes_toward"] != TOWARD_A:
                                counters["wrong_dir"] += 1
                                log.info("    仍指着 %s：%s/%s — %s",
                                         e["goes_toward"], e["category"],
                                         e["subcategory"], e["stated_as"])
                        for e in info["other_issues"]:
                            kind_count[e["kind"]] += 1
                            log.info("    仍有 [%s] %s", e["kind"], e["quote"])

                        if info["changed"]:
                            counters["rewritten"] += 1
                            log.info("    重写: %s", info["instruction"])
                        else:
                            counters["clean"] += 1
                            log.info("    一次过")
                        if not info["clean"]:
                            counters["unresolved"] += 1
                            log.warning("    改了 %d 轮还没干净，记录留着 "
                                        "(verify_on_target_info.clean=false)", info["n_rewrites"])

                with lock:
                    fout.write(json.dumps(r, ensure_ascii=False) + "\n")
                    fout.flush()

    n_done = counters["clean"] + counters["rewritten"]
    log.info("→ %s", out_path)
    log.info("写出 %d 条：复核了 %d（一次过 %d / 重写 %d），"
             "原样写出 %d（06 没写反向指令）",
             n_done + counters["skip_forever"], n_done,
             counters["clean"], counters["rewritten"], counters["skip_forever"])
    if missing and args.allow_missing_target:
        log.warning("另有 %d 条有反向指令但缺 A'，**没写进产出** —— "
                    "跑 01/02 把 A' 补出来，再重跑这一步会自动接上", len(missing))
    if round_hist:
        log.info("改写轮数分布：%s",
                 " ".join("{0}轮×{1}".format(k, round_hist[k])
                          for k in sorted(round_hist)))
    log.info("最后一轮仍留着的问题：体系点不清楚 %d / 方向不对 %d / 改了不该改的点 %d%s",
             counters["unclear_pt"], counters["wrong_dir"], counters["unchanged_kept"],
             "" if not any(kind_count.values()) else
             " / " + " ".join("{0}={1}".format(k, v)
                              for k, v in kind_count.items() if v))
    if counters["unresolved"]:
        log.warning("有 %d 条改满 %d 轮还没干净，没删，看 verify_on_target_info.clean",
                    counters["unresolved"], args.max_rounds)
    if counters["error"]:
        log.error("有 %d 条报错没写出，重跑这一步会自动再试它们：", counters["error"])
        for uid, msg in errors:
            log.error("    %s — %s", uid, msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
