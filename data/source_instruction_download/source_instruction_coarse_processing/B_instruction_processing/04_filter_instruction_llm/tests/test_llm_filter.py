# encoding=utf-8
"""04_filter_instruction_llm 冒烟测试（不打网络）。

跑法：
    cd 04_filter_instruction_llm && python3 -m pytest tests/test_llm_filter.py -v
"""

import json
import sys
from pathlib import Path

import pytest

MODULE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MODULE_ROOT))
sys.path.insert(0, str(MODULE_ROOT / "scripts"))

from src import prompt, taxonomy, validators  # noqa: E402


def make_label(**kwargs):
    label = {
        "is_human_centric": True,
        "person_count": "single",
        "edits": [{"part": "face", "aspect": "makeup",
                   "operation": "add", "scope": "local"}],
        "reject_reason": None,
    }
    label.update(kwargs)
    return label


# ══════════════════════════════════════════════════════════════════════
# enum 越界 —— 直接针对既有 620K 回标的教训
# （l1 出现 23 个值 / operation 出现 35 个值，定义只有 11 和 9 个）
# ══════════════════════════════════════════════════════════════════════

def test_rejects_out_of_enum_operation():
    """既有回标里模型自由发挥写了 lower/rotate/zoom/lean/hold 等 26 个额外值。"""
    for bad in ("lower", "rotate", "zoom", "lean", "hold", "swap", "transform"):
        label = make_label(edits=[{"part": "face", "aspect": "makeup",
                                   "operation": bad, "scope": "local"}])
        errors = taxonomy.validate_label(label)
        assert errors, "operation={0!r} 应当被拒".format(bad)
        assert any("operation" in e for e in errors)


def test_rejects_out_of_enum_part():
    """既有回标把 l2 值当 l1 输出（pose_gesture / facial_hair / skin / stylize）。"""
    for bad in ("pose_gesture", "facial_hair", "skin", "stylize", "_drop_", "multi_person"):
        label = make_label(edits=[{"part": bad, "aspect": None,
                                   "operation": "add", "scope": "local"}])
        errors = taxonomy.validate_label(label)
        assert errors, "part={0!r} 应当被拒".format(bad)


def test_aspect_must_belong_to_its_part():
    """aspect 要在所属 part 的清单里 —— 防止 part=hair + aspect=makeup 这种。"""
    label = make_label(edits=[{"part": "hair", "aspect": "makeup",
                               "operation": "add", "scope": "local"}])
    errors = taxonomy.validate_label(label)
    assert any("aspect" in e for e in errors)


def test_valid_label_passes():
    assert taxonomy.validate_label(make_label()) == []


def test_all_declared_aspects_are_accepted():
    """taxonomy 里声明的每个 (part, aspect) 组合都必须能通过自己的校验。

    non_human 要配一个人物编辑 —— 全是 non_human 的话该走 is_human_centric=false，
    见 test_all_non_human_edits_rejected。
    """
    human_edit = {"part": "face", "aspect": "makeup",
                  "operation": "add", "scope": "local"}
    for part in taxonomy.PARTS:
        allowed = taxonomy.ASPECTS[part] or (None,)
        for aspect in allowed:
            edit = {"part": part, "aspect": aspect,
                    "operation": "add", "scope": "local"}
            edits = [edit] if part != "non_human" else [human_edit, edit]
            assert taxonomy.validate_label(make_label(edits=edits)) == [], (part, aspect)


# ══════════════════════════════════════════════════════════════════════
# non_human：混合指令里的非人物编辑
# ══════════════════════════════════════════════════════════════════════

def test_mixed_instruction_with_non_human_passes():
    """「移除路边的车，给那个女人加件红外套」—— 一条指令两种编辑。"""
    label = make_label(edits=[
        {"part": "non_human", "aspect": "object", "operation": "remove", "scope": "global"},
        {"part": "clothing", "aspect": "jacket_coat", "operation": "add", "scope": "local"},
    ])
    assert taxonomy.validate_label(label) == []


def test_all_non_human_edits_rejected():
    """整条都不是人物编辑却标成 human-centric —— 该走 is_human_centric=false。

    防的正是 03 关键词误放行的那类（"蜜蜂的脸/眼睛"命中 face/eye 进了 pending）
    被硬塞进人物类目。
    """
    label = make_label(edits=[
        {"part": "non_human", "aspect": "animal", "operation": "reshape", "scope": "local"},
        {"part": "non_human", "aspect": "animal", "operation": "reshape", "scope": "local"},
    ])
    errors = taxonomy.validate_label(label)
    assert any("every edit is non_human" in e for e in errors)


def test_non_human_subject_goes_to_is_human_centric_false():
    """正确的标法：整条非人物 -> hc=false + reject_reason，edits 留空。"""
    label = make_label(
        is_human_centric=False, edits=[],
        reject_reason="subject is a bee, not a person")
    assert taxonomy.validate_label(label) == []


def test_non_human_aspect_must_be_in_its_own_list():
    label = make_label(edits=[
        {"part": "face", "aspect": "makeup", "operation": "add", "scope": "local"},
        {"part": "non_human", "aspect": "makeup", "operation": "add", "scope": "local"},
    ])
    errors = taxonomy.validate_label(label)
    assert any("aspect" in e for e in errors)


# ══════════════════════════════════════════════════════════════════════
# 条目级一致性
# ══════════════════════════════════════════════════════════════════════

def test_human_centric_true_requires_edits():
    errors = taxonomy.validate_label(make_label(edits=[]))
    assert any("edits is empty" in e for e in errors)


def test_human_centric_false_requires_reason_and_no_edits():
    errors = taxonomy.validate_label(
        make_label(is_human_centric=False, reject_reason=None))
    assert any("reject_reason" in e for e in errors)
    assert any("edits is not empty" in e for e in errors)

    ok = make_label(is_human_centric=False, edits=[],
                    reject_reason="object edit, no person")
    assert taxonomy.validate_label(ok) == []


def test_person_count_enum():
    errors = taxonomy.validate_label(make_label(person_count="two"))
    assert any("person_count" in e for e in errors)


# ══════════════════════════════════════════════════════════════════════
# 批内错位 —— 批处理引入的唯一新风险
# ══════════════════════════════════════════════════════════════════════

def test_batch_ok():
    resp = [dict(make_label(), index=i) for i in range(3)]
    ok, result, err = validators.check_batch_response(resp, expected_size=3)
    assert ok, err
    assert [r["index"] for r in result] == [0, 1, 2]


def test_batch_wrong_count_rejected():
    resp = [dict(make_label(), index=i) for i in range(2)]
    ok, _, err = validators.check_batch_response(resp, expected_size=3)
    assert not ok and "got 2" in err


def test_batch_missing_index_rejected():
    resp = [make_label(), make_label(), make_label()]   # 没有 index 字段
    ok, _, err = validators.check_batch_response(resp, expected_size=3)
    assert not ok and "index" in err


def test_batch_duplicate_index_rejected():
    resp = [dict(make_label(), index=0), dict(make_label(), index=0),
            dict(make_label(), index=2)]
    ok, _, err = validators.check_batch_response(resp, expected_size=3)
    assert not ok and "more than once" in err


def test_batch_gap_in_index_rejected():
    """缺 index=1，若不检查就会造成整批错位。"""
    resp = [dict(make_label(), index=0), dict(make_label(), index=2),
            dict(make_label(), index=3)]
    ok, _, err = validators.check_batch_response(resp, expected_size=3)
    assert not ok


def test_batch_out_of_order_is_sorted_back():
    """乱序不算错，但必须按 index 排回去 —— 否则标注会张冠李戴。"""
    resp = [dict(make_label(), index=2), dict(make_label(), index=0),
            dict(make_label(), index=1)]
    ok, result, err = validators.check_batch_response(resp, expected_size=3)
    assert ok, err
    assert [r["index"] for r in result] == [0, 1, 2]


def test_batch_unwraps_results_key():
    """有些模型会包一层 {"results": [...]}。"""
    resp = {"results": [dict(make_label(), index=i) for i in range(2)]}
    ok, result, err = validators.check_batch_response(resp, expected_size=2)
    assert ok, err
    assert len(result) == 2


def test_batch_unwraps_single_list_valued_key():
    """键名不认识，但对象里只有一个 list 值时也认。"""
    resp = {"annotations": [dict(make_label(), index=i) for i in range(2)]}
    ok, result, err = validators.check_batch_response(resp, expected_size=2)
    assert ok, err
    assert len(result) == 2


def test_batch_collapsed_to_single_object_rejected():
    """实测：gpt-5.4 在 response_format={"type":"json_object"} 下会把整个数组塌成
    第一个对象。必须判失败，且错误提示要说清楚要的是数组（否则模型改不对）。
    """
    resp = dict(make_label(), index=0)     # 单个对象，不是数组
    ok, _, err = validators.check_batch_response(resp, expected_size=20)
    assert not ok
    assert "array" in err.lower()


def test_batch_enum_violation_surfaces_index():
    resp = [dict(make_label(), index=0),
            dict(make_label(edits=[{"part": "face", "aspect": "makeup",
                                    "operation": "zoom", "scope": "local"}]), index=1)]
    ok, _, err = validators.check_batch_response(resp, expected_size=2)
    assert not ok and "index 1" in err


# ══════════════════════════════════════════════════════════════════════
# prompt
# ══════════════════════════════════════════════════════════════════════

def test_prompt_lists_every_enum_value():
    """prompt 里的清单由 taxonomy.py 渲染，不能出现两处定义漂移。"""
    text = prompt.build_system_prompt()
    for part in taxonomy.PARTS:
        assert '"{0}"'.format(part) in text
    for op in taxonomy.OPERATIONS:
        assert '"{0}"'.format(op) in text
    for part, aspects in taxonomy.ASPECTS.items():
        for aspect in aspects:
            assert aspect in text, (part, aspect)


def test_batch_prompt_carries_indexes():
    text = prompt.build_batch_prompt(["a", "b", "c"])
    # 用 rsplit：prompt 里 "EXAMPLE INPUT:" 也以 "INPUT:" 结尾，真正的输入段在最后
    payload = json.loads(text.rsplit("INPUT:\n", 1)[1])
    assert [p["index"] for p in payload] == [0, 1, 2]
    assert [p["instruction"] for p in payload] == ["a", "b", "c"]


# ══════════════════════════════════════════════════════════════════════
# 断点续跑
# ══════════════════════════════════════════════════════════════════════

def test_resume_skips_done_and_retries_errors(tmp_path):
    from src import runner

    out = tmp_path / "labeled.jsonl"
    out.write_text(
        json.dumps({"instruction": "good one", "label": make_label()}) + "\n"
        + json.dumps({"instruction": "failed one", "_error": "boom"}) + "\n",
        encoding="utf-8",
    )
    done = runner.load_done_keys(str(out))
    assert done == {"good one"}          # 错误行不算完成，下次会重跑


def test_compact_drops_errors_and_dedupes(tmp_path):
    from src import runner

    out = tmp_path / "labeled.jsonl"
    out.write_text(
        json.dumps({"instruction": "a", "_error": "boom"}) + "\n"
        + json.dumps({"instruction": "a", "label": make_label()}) + "\n"
        + json.dumps({"instruction": "b", "label": make_label()}) + "\n",
        encoding="utf-8",
    )
    kept, dropped = runner.compact_output_file(str(out))
    assert kept == 2 and dropped == 1
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert {r["instruction"] for r in lines} == {"a", "b"}
    assert all("_error" not in r for r in lines)


# ══════════════════════════════════════════════════════════════════════
# 降级：20 -> 10 -> 单条
# ══════════════════════════════════════════════════════════════════════

def test_fallback_splits_batch_until_it_succeeds(monkeypatch):
    from src import runner

    calls = []

    def fake_label_batch(instructions, engine, **kwargs):
        calls.append(len(instructions))
        if len(instructions) > 1:
            raise RuntimeError("schema violation")
        return [dict(make_label(), index=0)]

    monkeypatch.setattr(runner, "label_batch", fake_label_batch)

    stats = {}
    results = runner.label_batch_with_fallback(["x"] * 4, "fake-engine", stats)

    assert len(results) == 4
    assert calls[0] == 4                  # 先整批
    assert calls.count(1) == 4            # 最终逐条
    assert stats["downgraded"] == 3       # 4 -> 2+2 -> 各自再拆


def test_fallback_marks_single_failure_without_killing_batch(monkeypatch):
    from src import runner

    def always_fail(instructions, engine, **kwargs):
        raise RuntimeError("nope")

    monkeypatch.setattr(runner, "label_batch", always_fail)

    stats = {}
    results = runner.label_batch_with_fallback(["x", "y"], "fake-engine", stats)
    assert len(results) == 2
    assert all("_error" in r for r in results)
    assert stats["singles_failed"] == 2


def test_single_failure_carries_traceback(monkeypatch):
    """单条失败要留调用栈 —— 否则代码 bug 和 API 抖动在输出里长得一样。"""
    from src import runner

    def boom(instructions, engine, **kwargs):
        raise KeyError("instruction")     # 模拟自己代码里的 bug

    monkeypatch.setattr(runner, "label_batch", boom)

    results = runner.label_batch_with_fallback(["x"], "fake-engine", {})
    assert "_traceback" in results[0]
    assert "KeyError" in results[0]["_traceback"]
    assert "boom" in results[0]["_traceback"]     # 栈里能看到出错的函数


def test_filter_mode_seeds_output_and_never_writes_input(tmp_path, monkeypatch):
    """重标模式：输出含全量、输入全程只读、续跑只捡没跑成的。"""
    import hashlib
    import run_llm_filter as cli
    from src import runner

    def mkrec(i, part):
        return {"instruction": "inst%d" % i,
                "label": {"is_human_centric": True, "person_count": "single",
                          "edits": [{"part": part, "aspect": None,
                                     "operation": "add", "scope": "local"}],
                          "reject_reason": None}}

    src = tmp_path / "in.jsonl"
    out = tmp_path / "out.jsonl"
    # 4 条待重标（non_human）+ 2 条已经是好的
    src.write_text("\n".join(
        json.dumps(mkrec(i, "non_human" if i < 4 else "face")) for i in range(6)
    ) + "\n")
    md5_before = hashlib.md5(src.read_bytes()).hexdigest()

    good = {"is_human_centric": True, "person_count": "single",
            "edits": [{"part": "clothing", "aspect": "outfit",
                       "operation": "add", "scope": "local"}],
            "reject_reason": None}

    # 第一轮：前 2 条成功，之后全失败（模拟跑到一半中断）
    n = {"i": 0}

    def half_fail(instructions, engine, **kwargs):
        out_ = []
        for i, _ in enumerate(instructions):
            n["i"] += 1
            if n["i"] > 2:
                raise RuntimeError("interrupted")
            out_.append(dict(good, index=i))
        return out_

    monkeypatch.setattr(runner, "label_batch", half_fail)
    argv = ["run_llm_filter.py", "--filter", "needs_relabel",
            "--input", str(src), "--output", str(out),
            "--engine", "fake", "--batch-size", "1", "--concurrency", "1"]
    monkeypatch.setattr(sys, "argv", argv)
    cli.main()

    # 输入没被动过 —— 这是选 B 方案的全部理由
    assert hashlib.md5(src.read_bytes()).hexdigest() == md5_before

    # 第二轮：全部成功
    monkeypatch.setattr(runner, "label_batch",
                        lambda ins, eng, **kw: [dict(good, index=i)
                                                for i, _ in enumerate(ins)])
    cli.main()
    runner.compact_output_file(str(out))

    recs = [json.loads(l) for l in out.read_text().splitlines() if l.strip()]
    assert len(recs) == 6                      # 全量，不只是被处理的 4 条
    assert hashlib.md5(src.read_bytes()).hexdigest() == md5_before
    parts = {r["instruction"]: r["label"]["edits"][0]["part"] for r in recs}
    assert parts == {"inst0": "clothing", "inst1": "clothing",
                     "inst2": "clothing", "inst3": "clothing",
                     "inst4": "face", "inst5": "face"}
    assert not any(cli.needs_relabel(r) for r in recs)   # 收敛，无待办


def test_output_is_clean_after_a_single_run(tmp_path, monkeypatch):
    """跑完一次输出就必须无重复行 —— 不能要求使用者「再空跑一遍」才收敛。

    下游 stats_by_source_group.py 按行累加计数，重复行会被算两遍。
    """
    import run_llm_filter as cli
    from src import runner

    src = tmp_path / "in.jsonl"
    out = tmp_path / "out.jsonl"
    src.write_text("\n".join(
        json.dumps({"instruction": "inst%d" % i,
                    "label": {"is_human_centric": True, "person_count": "single",
                              "edits": [{"part": "non_human" if i < 5 else "face",
                                         "aspect": None, "operation": "add",
                                         "scope": "local"}],
                              "reject_reason": None}})
        for i in range(8)) + "\n")

    good = {"is_human_centric": True, "person_count": "single",
            "edits": [{"part": "clothing", "aspect": "outfit",
                       "operation": "add", "scope": "local"}],
            "reject_reason": None}
    monkeypatch.setattr(runner, "label_batch",
                        lambda ins, eng, **kw: [dict(good, index=i)
                                                for i, _ in enumerate(ins)])
    monkeypatch.setattr(sys, "argv",
                        ["run_llm_filter.py", "--filter", "needs_relabel",
                         "--input", str(src), "--output", str(out),
                         "--engine", "fake", "--batch-size", "2",
                         "--concurrency", "2"])
    cli.main()          # 只跑一次，不做任何收尾操作

    recs = [json.loads(l) for l in out.read_text().splitlines() if l.strip()]
    keys = [r["instruction"] for r in recs]
    assert len(keys) == len(set(keys)) == 8      # 无重复行，且是全量
    assert not any(cli.needs_relabel(r) for r in recs)


def test_batch_level_crash_is_written_as_error_rows(tmp_path, monkeypatch):
    """_work 整批抛异常时，那批必须落成 _error 行。

    否则这批既不在输出里、也不进 done 集合 —— 静默消失，只有重跑才发现。
    """
    from src import runner

    def boom(instructions, engine, stats=None):
        raise TypeError("bad zip")

    monkeypatch.setattr(runner, "label_batch_with_fallback", boom)

    out = tmp_path / "out.jsonl"
    items = [{"instruction": "a"}, {"instruction": "b"}, {"instruction": "c"}]
    stats = runner.run(items, str(out), "fake-engine", batch_size=2,
                       concurrency=1, log=lambda m: None)

    lines = [json.loads(l) for l in out.read_text().splitlines() if l.strip()]
    assert len(lines) == 3                            # 一条都没丢
    assert {r["instruction"] for r in lines} == {"a", "b", "c"}
    assert all(r["_error"].startswith("batch_failed") for r in lines)
    assert all("TypeError" in r["_traceback"] for r in lines)
    assert stats["err"] == 3 and stats["ok"] == 0     # 计数不重复累加

    # _error 行不算完成，重跑时会被重新标注
    assert runner.load_done_keys(str(out)) == set()


# ══════════════════════════════════════════════════════════════════════
# 标注映射回全量
# ══════════════════════════════════════════════════════════════════════

def test_instruction_key_matches_03_semantics():
    from extract_unique import instruction_key

    # 多指令记录（parallel / sequential 序列级）要把所有指令都算进键
    rec = {"instructions": ["  add a hat ", "", "make her smile"]}
    assert instruction_key(rec) == "add a hat\nmake her smile"
    assert instruction_key({"instructions": []}) == ""
