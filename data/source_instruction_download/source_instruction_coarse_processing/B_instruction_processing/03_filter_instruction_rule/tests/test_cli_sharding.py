# encoding=utf-8
"""03 的 CLI 层测试：分片落盘、glob、对账。

跑法：
    cd 03_filter_instruction_rule && python3 -m pytest tests/ -v

tests/test_rule_filter.py 覆盖 classify() 的判定逻辑，但 CLI 层（输入 glob、
四路分发、每叶统计）一条都没覆盖 —— 2026-08-21 之前 run_rule_filter.py 的
DEFAULT_INPUT 指向一个不存在的文件，19 个测试全绿。本文件补的就是那一层。

照抄 02 tests/test_parsers.py 的两个静默失败守卫：
  - 输入 glob 空了要**报错退出**，不能跑出一堆空文件还报成功
  - 叶子数不对要能看出来
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

MODULE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(MODULE_ROOT))
sys.path.insert(0, str(MODULE_ROOT / "scripts"))

from src.sharded_writer import ROUTE_FILENAME, ShardedWriter  # noqa: E402

RUNNER = MODULE_ROOT / "scripts" / "run_rule_filter.py"
ROLLUP = MODULE_ROOT / "scripts" / "rollup_stats.py"

# 02 的产出根，用于真实 glob 的守卫测试
UPSTREAM_ROOT = (
    MODULE_ROOT.parent.parent / "A_ingest_and_format/02_unified_parser/outputs"
)
# 02 现有 21 个编辑对叶子。改了数据源要同步改这里 —— 改不动就说明有东西被静默跳过了。
EXPECTED_LEAVES = 21


def make_rec(name="test", subset="test/sub", uid="u0", **kw):
    rec = {
        "uid": uid,
        "source_name": name,
        "source_subset": subset,
        "task_type": "edit",
        "role": "train_dev",
        "relation": "single",
        "instructions": ["change her hair to red curls"],
        "src_image_ref": "a.jpg",
        "tgt_image_ref": ["b.jpg"],
        "source_edit_type": None,
        "source_info": {},
    }
    rec.update(kw)
    return rec


# ══════════════════════════════════════════════════════════════════════════
# ShardedWriter：落盘路径 = 字段原值，可逆
# ══════════════════════════════════════════════════════════════════════════

def test_path_is_verbatim_field_values(tmp_path):
    """路径两段都是字段原值，不做任何加工 —— 含 `/` 的 subset 自然成多层目录。"""
    w = ShardedWriter(tmp_path)
    w.write(make_rec(name="gpt-image-edit-1.5m", subset="hqedit/edit"), "pending")
    w.write(make_rec(name="gpt-image-edit-1.5m", subset="ultraedit"), "pending")
    w.close()

    assert (tmp_path / "gpt-image-edit-1.5m/hqedit/edit/hc_pending.jsonl").exists()
    assert (tmp_path / "gpt-image-edit-1.5m/ultraedit/hc_pending.jsonl").exists()


def test_prefix_duplication_is_accepted(tmp_path):
    """pico-banana-400k/pico/sft 前缀重复一次 —— 认了，换可逆。"""
    w = ShardedWriter(tmp_path)
    w.write(make_rec(name="pico-banana-400k", subset="pico/sft"), "keep", category="expression")
    w.close()
    assert (tmp_path / "pico-banana-400k/pico/sft/hc_keep.jsonl").exists()


def test_rejects_path_traversal(tmp_path):
    """字段值含 .. 要拒绝，不能写到 root 外面去。"""
    w = ShardedWriter(tmp_path)
    with pytest.raises(ValueError):
        w.write(make_rec(name=".."), "pending")
    with pytest.raises(ValueError):
        w.write(make_rec(subset=""), "pending")
    w.close()


def test_unknown_route_rejected(tmp_path):
    w = ShardedWriter(tmp_path)
    with pytest.raises(ValueError):
        w.write(make_rec(), "not_a_route")
    w.close()


def test_handles_are_lazy(tmp_path):
    """只碰到的叶子才建目录 —— 单数据集重跑不该动别人的文件。"""
    w = ShardedWriter(tmp_path)
    w.write(make_rec(name="a", subset="s"), "pending")
    w.close()
    assert (tmp_path / "a/s").exists()
    assert not (tmp_path / "b").exists()
    # 只开了 pending 一路，其余三路不该凭空出现空文件
    files = {p.name for p in (tmp_path / "a/s").iterdir()}
    assert files == {"hc_pending.jsonl", "hc_stats.json"}


# ══════════════════════════════════════════════════════════════════════════
# drop 路：计数记全量，落盘只抽样，限额按叶子独立
# ══════════════════════════════════════════════════════════════════════════

def test_drop_counts_full_but_samples_capped(tmp_path):
    w = ShardedWriter(tmp_path, drop_samples_per_reason=2)
    for i in range(10):
        w.write(make_rec(uid="u%d" % i), "drop", reason="test/sub_no_kw")
    w.close()

    # 叶子是 test/test/sub —— name 和 subset 都照原值落，前缀重复是设计如此
    leaf = tmp_path / "test/test/sub"
    lines = (leaf / "hc_drop_samples.jsonl").read_text().strip().split("\n")
    assert len(lines) == 2, "抽样应受限额约束"

    stats = json.loads((leaf / "hc_stats.json").read_text())
    assert stats["verdicts"]["drop"] == 10, "统计必须是全量 drop 数，不是抽样数"
    assert stats["drop_by_reason"]["test/sub_no_kw"] == 10
    assert stats["drop_samples_written"] == 2


def test_drop_sample_quota_is_per_leaf(tmp_path):
    """限额按叶子计 —— 共用全局限额会让小数据集一条样本都抽不到。"""
    w = ShardedWriter(tmp_path, drop_samples_per_reason=1)
    w.write(make_rec(name="big", subset="s", uid="a"), "drop", reason="r")
    w.write(make_rec(name="big", subset="s", uid="b"), "drop", reason="r")
    w.write(make_rec(name="small", subset="s", uid="c"), "drop", reason="r")
    w.close()

    assert (tmp_path / "big/s/hc_drop_samples.jsonl").read_text().strip().count("\n") == 0
    small = (tmp_path / "small/s/hc_drop_samples.jsonl").read_text().strip()
    assert small, "小数据集也必须抽到样，否则没法人工核查它的误杀"


def test_stats_total_reconciles(tmp_path):
    """每叶 total_records == 四路之和，全局对账靠这个。"""
    w = ShardedWriter(tmp_path, drop_samples_per_reason=1)
    w.write(make_rec(uid="a"), "keep", category="expression")
    w.write(make_rec(uid="b"), "pending")
    w.write(make_rec(uid="c"), "bypass", reason="cjk_not_filterable")
    for i in range(5):
        w.write(make_rec(uid="d%d" % i), "drop", reason="test/sub_no_kw")
    w.close()

    stats = json.loads((tmp_path / "test/test/sub/hc_stats.json").read_text())
    assert stats["total_records"] == 8
    assert sum(stats["verdicts"].values()) == 8
    assert stats["source_name"] == "test"
    assert stats["source_subset"] == "test/sub"


# ══════════════════════════════════════════════════════════════════════════
# 静默失败守卫
# ══════════════════════════════════════════════════════════════════════════

def _run(args):
    return subprocess.run(
        [sys.executable, str(RUNNER)] + args, capture_output=True, text=True
    )


def test_empty_glob_exits_nonzero(tmp_path):
    """守卫一：输入 glob 空了必须报错退出。

    空产出比报错难发现得多 —— 跑完一片绿，下游拿到 0 条才发现。
    """
    empty = tmp_path / "nothing"
    empty.mkdir()
    r = _run(["--input-root", str(empty), "--out-dir", str(tmp_path / "out")])
    assert r.returncode != 0, "空 glob 必须非零退出"
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_bad_source_exits_nonzero(tmp_path):
    """--source 拼错等价于空 glob，同样要报错而不是跑出空结果。"""
    r = _run(
        [
            "--input-root",
            str(UPSTREAM_ROOT),
            "--source",
            "no-such-dataset",
            "--out-dir",
            str(tmp_path / "out"),
        ]
    )
    assert r.returncode != 0


def test_does_not_truncate_outputs_before_validating_input(tmp_path):
    """守卫二：输入不存在时，不能先把已有产出截成 0。

    2026-08-13 的旧版四个输出句柄先于输入打开，无参跑一次先清空 2.9G 再报错。
    """
    out = tmp_path / "out" / "test" / "sub"
    out.mkdir(parents=True)
    victim = out / "hc_pending.jsonl"
    victim.write_text('{"uid": "precious"}\n')

    empty = tmp_path / "nothing"
    empty.mkdir()
    r = _run(["--input-root", str(empty), "--out-dir", str(tmp_path / "out")])

    assert r.returncode != 0
    assert victim.read_text() == '{"uid": "precious"}\n', "报错前不许动已有产出"


# ══════════════════════════════════════════════════════════════════════════
# 真实输入：glob 必须配到 02 的全部编辑对叶子，且不吃源图池
# ══════════════════════════════════════════════════════════════════════════

@pytest.mark.skipif(not UPSTREAM_ROOT.exists(), reason="02 产出不在，跳过")
def test_glob_finds_all_train_dev_leaves():
    from run_rule_filter import find_inputs

    paths = find_inputs(UPSTREAM_ROOT)
    assert len(paths) == EXPECTED_LEAVES, (
        "02 应有 {0} 个编辑对叶子，实际配到 {1} 个 —— "
        "深度不齐时按固定层数写的 glob 就会漏".format(EXPECTED_LEAVES, len(paths))
    )
    assert all(p.name == "unified_train_dev.jsonl" for p in paths)


@pytest.mark.skipif(not UPSTREAM_ROOT.exists(), reason="02 产出不在，跳过")
def test_glob_excludes_source_pool_and_dotdirs():
    """源图池靠文件名排除，不靠数据集名单；点目录里的 checkpoint 不能被吃进来。"""
    from run_rule_filter import find_inputs

    paths = find_inputs(UPSTREAM_ROOT)
    assert not any("source_pool" in str(p) for p in paths)
    assert not any(
        part.startswith(".") for p in paths for part in p.relative_to(UPSTREAM_ROOT).parts
    )


@pytest.mark.skipif(not UPSTREAM_ROOT.exists(), reason="02 产出不在，跳过")
def test_source_filter_selects_subtree():
    from run_rule_filter import find_inputs

    all_paths = find_inputs(UPSTREAM_ROOT)
    one = find_inputs(UPSTREAM_ROOT, source="imgedit")
    assert 0 < len(one) < len(all_paths)
    assert all("imgedit" in str(p) for p in one)

    deeper = find_inputs(UPSTREAM_ROOT, source="gpt-image-edit-1.5m/hqedit")
    assert len(deeper) == 2, "hqedit 下有 edit / generate 两个叶子"


@pytest.mark.skipif(not UPSTREAM_ROOT.exists(), reason="02 产出不在，跳过")
def test_end_to_end_smoke(tmp_path):
    """真跑一个小叶子，四路产出和 hc_stats.json 都要对上。"""
    out = tmp_path / "out"
    r = _run(
        [
            "--input-root",
            str(UPSTREAM_ROOT),
            "--source",
            "imgedit/imgedit/style_transfer",
            "--out-dir",
            str(out),
            "--limit",
            "500",
        ]
    )
    assert r.returncode == 0, r.stderr

    stats_files = list(out.rglob("hc_stats.json"))
    assert len(stats_files) == 1
    stats = json.loads(stats_files[0].read_text())
    assert stats["total_records"] == 500
    assert sum(stats["verdicts"].values()) == 500

    # 落盘的行数：非 drop 路必须等于统计；drop 路是抽样，只能 <=
    leaf = stats_files[0].parent
    for route, fname in ROUTE_FILENAME.items():
        n = stats["verdicts"].get(route, 0)
        path = leaf / fname
        if not path.exists():
            assert n == 0
            continue
        written = sum(1 for line in path.open() if line.strip())
        if route == "drop":
            assert written <= n
        else:
            assert written == n
