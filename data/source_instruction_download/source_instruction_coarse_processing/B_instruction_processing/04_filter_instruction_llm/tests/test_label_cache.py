# encoding=utf-8
"""label_cache 的测试：命中/未命中、指纹隔离、并发写。

跑法：
    cd 04_filter_instruction_llm && python3 -m pytest tests/test_label_cache.py -v

这层的存在理由是省钱：按叶子独立跑要 942,537 次 LLM 调用，
共享缓存后只要 895,299 次。缓存错了要么多花钱（该命中没命中），
要么静默用错标注（不该命中却命中）—— 后者更糟，所以隔离测试比命中测试更多。
"""

import json
import sys
import threading
from pathlib import Path

import pytest

MODULE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MODULE_ROOT))
sys.path.insert(0, str(MODULE_ROOT / "scripts"))

from src.label_cache import LabelCache, key_hash, prompt_fingerprint  # noqa: E402

LABEL = {"is_human_centric": True, "person_count": "single", "edits": [], "reject_reason": None}


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "labels.db")


def test_roundtrip(db):
    c = LabelCache(db, engine="m1")
    c.put_many([("add a hat", LABEL)])
    assert c.get_many(["add a hat"]) == {"add a hat": LABEL}
    c.close()


def test_miss_returns_absent_not_none(db):
    """未命中的键不该出现在结果里 —— 调用方靠 key not in result 决定送不送 LLM。"""
    c = LabelCache(db, engine="m1")
    c.put_many([("known", LABEL)])
    got = c.get_many(["known", "unknown"])
    assert "unknown" not in got
    assert len(got) == 1
    c.close()


# ══════════════════════════════════════════════════════════════════════════
# 隔离：prompt 或模型变了，旧标注必须失效
# ══════════════════════════════════════════════════════════════════════════

def test_prompt_version_isolates(db):
    """改了 prompt/taxonomy，旧标注不能再命中。

    这是主键带 prompt_version 的全部理由：只用指令哈希的话，改了 taxonomy
    的 enum 之后缓存照旧命中，把旧语义的标注贴到新流程上 —— 不报错、
    条数还全对得上，静默错位。
    """
    LabelCache(db, prompt_version="v1", engine="m1").put_many([("k", LABEL)])
    c2 = LabelCache(db, prompt_version="v2", engine="m1")
    assert c2.get_many(["k"]) == {}, "prompt 变了还命中 = 用旧 taxonomy 标注污染新流程"
    c2.close()


def test_engine_isolates(db):
    """不同模型的标注不该互相顶替。"""
    LabelCache(db, prompt_version="v1", engine="gemini-3.5-flash-lite").put_many([("k", LABEL)])
    c2 = LabelCache(db, prompt_version="v1", engine="gemini-3.6-flash")
    assert c2.get_many(["k"]) == {}
    c2.close()


def test_same_triple_hits(db):
    """三元组全同才命中。"""
    LabelCache(db, prompt_version="v1", engine="m1").put_many([("k", LABEL)])
    c2 = LabelCache(db, prompt_version="v1", engine="m1")
    assert c2.get_many(["k"]) == {"k": LABEL}
    c2.close()


def test_engine_required(db):
    """不给 engine 要报错，不能悄悄用默认值把两个模型的结果混在一起。"""
    c = LabelCache(db, prompt_version="v1")
    with pytest.raises(ValueError):
        c.put_many([("k", LABEL)])
    c.close()


def test_fingerprint_is_deterministic_and_tracks_prompt():
    """指纹由代码算出，同一份代码算两次必须一样。"""
    assert prompt_fingerprint() == prompt_fingerprint()
    assert len(prompt_fingerprint()) == 12


def test_fingerprint_changes_with_taxonomy(monkeypatch):
    """动了 taxonomy 的 enum，指纹必须跟着变 —— 否则隔离形同虚设。"""
    import src.taxonomy as taxonomy

    before = prompt_fingerprint()
    monkeypatch.setattr(taxonomy, "OPERATIONS", taxonomy.OPERATIONS + ("frobnicate",))
    assert prompt_fingerprint() != before


# ══════════════════════════════════════════════════════════════════════════
# 键与规模
# ══════════════════════════════════════════════════════════════════════════

def test_key_hash_handles_multiline_and_unicode():
    """4.6% 的键含换行，键最长 1,882 字符 —— 哈希要能吃下。"""
    k = "add a hat\nmake her smile"
    assert key_hash(k) == key_hash(k)
    assert key_hash(k) != key_hash("add a hat")
    assert len(key_hash("中文指令")) == 64


def test_get_many_batches_past_sqlite_var_limit(db):
    """SQLite 变量上限 999，get_many 要能吃下上万个键。"""
    c = LabelCache(db, engine="m1")
    keys = ["k%d" % i for i in range(2500)]
    c.put_many([(k, LABEL) for k in keys])
    got = c.get_many(keys)
    assert len(got) == 2500
    c.close()


def test_put_many_is_idempotent(db):
    """同一句被两个叶子同时标出来，先到先得，不报错。"""
    c = LabelCache(db, engine="m1")
    c.put_many([("k", LABEL)])
    c.put_many([("k", {"is_human_centric": False})])
    assert c.count() == 1
    assert c.get_many(["k"])["k"] == LABEL, "先写入的应保留"
    c.close()


def test_concurrent_writers(db):
    """多个叶子并行跑各开各的连接，不能写坏。"""
    LabelCache(db, engine="m1").close()

    def worker(n):
        c = LabelCache(db, engine="m1")
        c.put_many([("worker%d_key%d" % (n, i), LABEL) for i in range(200)])
        c.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    c = LabelCache(db, engine="m1")
    assert c.count() == 800
    c.close()


def test_engines_reports_mixed_provenance(db):
    """库里混了多个 (prompt_version, engine) 时要能看出来 —— 存量就是 gemini-3.5-flash-lite + gemini-3.6-flash。"""
    LabelCache(db, prompt_version="v1", engine="gemini-3.5-flash-lite + gemini-3.6-flash").put_many([("a", LABEL)])
    LabelCache(db, prompt_version="v1", engine="gemini-3.6-flash").put_many([("b", LABEL)])
    c = LabelCache(db, prompt_version="v1", engine="m1")
    rows = {(pv, e): n for pv, e, n in c.engines()}
    assert rows[("v1", "gemini-3.5-flash-lite + gemini-3.6-flash")] == 1
    assert rows[("v1", "gemini-3.6-flash")] == 1
    c.close()


# ══════════════════════════════════════════════════════════════════════════
# extract_unique：来源记全部
# ══════════════════════════════════════════════════════════════════════════

def test_instruction_key_semantics_unchanged():
    """键的口径一个字都不能动 —— apply_labels 和缓存都算它。"""
    from extract_unique import instruction_key

    rec = {"instructions": ["  add a hat ", "", "make her smile"]}
    assert instruction_key(rec) == "add a hat\nmake her smile"
    assert instruction_key({"instructions": []}) == ""


def test_extract_unique_records_all_sources(tmp_path):
    """同一句出现在多个数据集时，来源要全记 —— 旧版 setdefault 只留第一个，
    实测 47,188 条（5.3%）的多来源信息就这么丢了。"""
    import subprocess

    inp = tmp_path / "in.jsonl"
    with inp.open("w", encoding="utf-8") as f:
        for name, subset in [
            ("gpt-image-edit-1.5m", "hqedit/edit"),
            ("inter-edit-train", "interedit/local"),
        ]:
            f.write(json.dumps({
                "uid": name, "source_name": name, "source_subset": subset,
                "instructions": ["remove the shadow of the person"],
            }) + "\n")

    out = tmp_path / "unique.jsonl"
    r = subprocess.run(
        [sys.executable, str(MODULE_ROOT / "scripts/extract_unique.py"),
         "--input", str(inp), "--output", str(out)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr

    rec = json.loads(out.read_text().strip())
    assert rec["n_records"] == 2
    assert len(rec["sources"]) == 2, "两个来源都要记下"
    assert {s["source_name"] for s in rec["sources"]} == {
        "gpt-image-edit-1.5m", "inter-edit-train"
    }


def test_extract_unique_empty_input_exits_nonzero(tmp_path):
    """读到 0 条要报错 —— 空产出比报错难发现。"""
    import subprocess

    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    r = subprocess.run(
        [sys.executable, str(MODULE_ROOT / "scripts/extract_unique.py"),
         "--input", str(empty), "--output", str(tmp_path / "o.jsonl")],
        capture_output=True, text=True,
    )
    assert r.returncode != 0
