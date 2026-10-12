# encoding=utf-8
"""03_filter_instruction_rule 冒烟测试。

跑法：
    cd 03_filter_instruction_rule && python3 -m pytest tests/test_rule_filter.py -v

所有 fixture 记录都照抄 unified_all.jsonl 里的真实形态（字段名和取值都是实测的），
不是编出来的。
"""

import sys
from pathlib import Path

import pytest

MODULE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MODULE_ROOT))

from src import filters, schema_adapter  # noqa: E402
from src.filters import BYPASS, DROP, KEEP, PENDING  # noqa: E402


def make_rec(**kwargs):
    """一条最小的 train_dev / single 记录，测试按需覆盖字段。"""
    rec = {
        "uid": "test_0_v0",
        "source_original_id": "0",
        "source_name": "test",
        "source_subset": "test/sub",
        "task_type": "edit",
        "role": "train_dev",
        "relation": "single",
        "instructions": ["change her hair to red curls"],
        "src_image_ref": "original.jpg",
        "tgt_image_ref": ["edited.jpg"],
        "turn_index": None,
        "source_edit_type": None,
        "source_info": {},
    }
    rec.update(kwargs)
    return rec


# ══════════════════════════════════════════════════════════════════════════
# schema_adapter.get_source_edit_type —— 本轮 bug 的核心
# ══════════════════════════════════════════════════════════════════════════

def test_edit_type_from_top_level():
    """pico/sft 的真实形态：值在顶层 source_edit_type，source_info 里没有 raw 键。

    上一轮的 bug 就是只去 source_info['raw']['edit_type'] 找，永远返回 None。
    """
    rec = make_rec(
        source_subset="pico/sft",
        source_edit_type="Remove an existing object",
        source_info={
            "open_image_input_url": "http://...",
            "text": "...",
            "output_image": "...",
            "edit_type": "Remove an existing object",
            "summarized_text": "...",
        },
    )
    assert schema_adapter.get_source_edit_type(rec) == "Remove an existing object"


def test_edit_type_from_source_info_raw_fallback():
    """sequential 记录额外有 source_info.raw，作兜底。"""
    rec = make_rec(
        source_edit_type=None,
        source_info={"raw": {"edit_type": "Change age / gender"}, "sequence": {}},
    )
    assert schema_adapter.get_source_edit_type(rec) == "Change age / gender"


def test_edit_type_absent_for_pico_multiturn():
    """pico/multi-turn 实测两处都没有：raw 里只有 files / metadata_edit_turn_prompts。"""
    rec = make_rec(
        source_subset="pico/multi-turn",
        source_edit_type=None,
        source_info={
            "raw": {"files": {}, "metadata_edit_turn_prompts": []},
            "sequence": {},
        },
    )
    assert schema_adapter.get_source_edit_type(rec) is None


# ══════════════════════════════════════════════════════════════════════════
# 判定：pico 预标注（bug 回归测试）
# ══════════════════════════════════════════════════════════════════════════

def test_pico_keep_activates_prelabel():
    """锁住本次 bug：pico 记录命中 PICO_KEEP 必须产出 keep + 预标注。

    上一轮 hc_keep.jsonl 产出 0 条，就是这条断言会失败的情形。
    """
    rec = make_rec(
        source_subset="pico/sft",
        source_edit_type="Modify expressions (smile, frown, neutral)",
        instructions=["make the person smile"],
    )
    verdict, reason, pair = filters.classify(rec)
    assert verdict == KEEP
    assert pair == ("expression", "face_edit")
    assert "Modify expressions" in reason


def test_pico_drop_type_is_dropped_even_with_human_keyword():
    """PICO_DROP 优先于关键词：全局调光即使指令里有 'person' 也不要。"""
    rec = make_rec(
        source_subset="pico/sft",
        source_edit_type="Adjust global lighting (golden hour/fluorescent)",
        instructions=["relight the person with golden hour light"],
    )
    verdict, reason, _ = filters.classify(rec)
    assert verdict == DROP
    assert reason.startswith("pico_drop:")


def test_pico_neutral_falls_back_to_keyword():
    rec = make_rec(
        source_subset="pico/sft",
        source_edit_type="Remove an existing object",
        instructions=["remove the hat from her head"],
    )
    assert filters.classify(rec)[0] == PENDING

    rec = make_rec(
        source_subset="pico/sft",
        source_edit_type="Remove an existing object",
        instructions=["remove the telescope"],
    )
    assert filters.classify(rec)[0] == DROP


def test_pico_table_does_not_apply_to_other_sources():
    """interedit/imgedit 也有 source_edit_type，但值是粗操作标签，不能套 PICO 表。"""
    rec = make_rec(
        source_subset="interedit/remove",
        source_edit_type="Remove",
        instructions=["remove the telescope"],
    )
    verdict, reason, _ = filters.classify(rec)
    assert verdict == DROP
    assert reason == "interedit/remove_no_kw"  # 走的是关键词路径，不是 pico 路径


# ══════════════════════════════════════════════════════════════════════════
# 判定：三条 bypass 短路（「没有筛选」，不是「判不过」）
# ══════════════════════════════════════════════════════════════════════════

def test_source_pool_bypassed():
    """FFHQ-Makeup 的真实形态：5 个空指令槽。上一轮这 18,370 条被当 no_kw 丢了。"""
    rec = make_rec(
        uid="ffhqmk_000000_v0",
        source_name="ffhq-makeup",
        source_subset="ffhq-makeup/bare2makeup",
        role="source_pool",
        relation="parallel",
        instructions=["", "", "", "", ""],
        src_image_ref="000000/bare.jpg",
        tgt_image_ref=["000000/makeup_0{0}.jpg".format(i) for i in range(1, 6)],
    )
    verdict, reason, _ = filters.classify(rec)
    assert verdict == BYPASS
    assert reason == "source_pool_empty_instruction"


def test_missing_src_image_bypassed():
    """Phase 2 对 multi-turn Turn 1+ 的既定策略：src_image_ref 留空。"""
    rec = make_rec(
        source_subset="pico/multi-turn",
        relation="sequential",
        turn_index=1,
        instructions=["zoom in on the car"],
        src_image_ref=None,
    )
    verdict, reason, _ = filters.classify(rec)
    assert verdict == BYPASS
    assert reason == "no_src_image"


def test_chinese_instruction_bypassed():
    """英文正则判不了中文，走旁路而不是判死。"""
    rec = make_rec(
        source_subset="interedit/local",
        instructions=["将其替换为一杯水"],
    )
    verdict, reason, _ = filters.classify(rec)
    assert verdict == BYPASS
    assert reason == "cjk_not_filterable"


def test_bypass_priority_source_pool_before_no_image():
    """两个条件同时成立时按短路顺序归档，reason 要能看出归到哪一类。"""
    rec = make_rec(role="source_pool", instructions=[""], src_image_ref=None)
    assert filters.classify(rec)[1] == "source_pool_empty_instruction"


# ══════════════════════════════════════════════════════════════════════════
# 判定：长度不参与（推翻「短指令=低质量」的回归测试）
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize(
    "instruction",
    [
        "Add a hat.",                      # 3 词
        "A man with purple lipstick.",     # 4 词
        "Make his eyebrow thick.",         # 4 词
        "Change his eyes color to purple." # 6 词
    ],
)
def test_seed_short_instructions_pass(instruction):
    """SEED 每轮 prompt 就是一句原子操作，实测 2,800/2,800 全部命中人物关键词。
    任何词数下限都会把这个纯人脸数据集整个砍光。"""
    rec = make_rec(
        source_name="seed",
        source_subset="seed/20k",
        relation="sequential",
        turn_index=0,
        instructions=[instruction],
    )
    assert filters.classify(rec)[0] == PENDING


def test_short_object_edit_still_dropped():
    """短不是问题，不是人物编辑才是问题 —— 关键词规则本来就能砍掉。"""
    rec = make_rec(source_subset="interedit/remove", instructions=["remove the telescope"])
    assert filters.classify(rec)[0] == DROP


# ══════════════════════════════════════════════════════════════════════════
# 判定：多指令记录（上一轮只看 instructions[0]）
# ══════════════════════════════════════════════════════════════════════════

def test_parallel_record_checks_all_instructions():
    """parallel 记录里只要有一条命中就算命中，不能只看第一条。"""
    rec = make_rec(
        relation="parallel",
        instructions=["move the vase to the left", "make her smile"],
        tgt_image_ref=["a.jpg", "b.jpg"],
    )
    assert filters.classify(rec)[0] == PENDING


def test_sequence_level_record_checks_all_instructions():
    """sequential 序列级记录（turn_index=None）同理。"""
    rec = make_rec(
        source_subset="seed/20k",
        relation="sequential",
        turn_index=None,
        instructions=["Zoom in.", "Make his eyebrow thick."],
    )
    assert filters.classify(rec)[0] == PENDING


def test_get_instructions_strips_empty_slots():
    rec = make_rec(instructions=["  ", "make her smile", ""])
    assert schema_adapter.get_instructions(rec) == ["make her smile"]
