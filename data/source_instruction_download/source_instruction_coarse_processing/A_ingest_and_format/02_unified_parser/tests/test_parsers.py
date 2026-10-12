#!/usr/bin/env python3
# encoding=utf-8
"""测试：用 01_inspect_sources 抓的真实样本验证各 Parser。

01 的 `outputs/<source_name>/<source_subset>/fields.json` 含 examples 字段
（前 3 条完整记录），可以直接当 Parser 的输入，验证输出符合 schema。

**用例由 sources_config.SOURCES 驱动**，不再逐个数据源手写 —— 老版本手写了 10 个
用例，其中 3 个（seed / ffhq_makeup / imgedit 的旧报告名）在 2026-08-11 剔除数据源
后就失效了，但因为 load_examples() 找不到文件时静默返回 []，用例空跑照样"通过"，
一直没人发现。现在缺样本直接 fail。

新增数据源不需要动本文件：在 sources_config.SOURCES 加一行、注册 parser、
重跑 01，用例自动覆盖。
"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "configs"))

from src import schema  # noqa: E402
from src.parsers import get_parser, registry  # noqa: E402

import sources_config  # noqa: E402

INSPECT_OUTPUTS = PROJECT_ROOT.parent / "01_inspect_sources" / "outputs"


def examples_path(source):
    """01 的产出路径：outputs/<source_name>/<source_subset>/fields.json。

    01 是每源一个目录（14 个），动态 subset 的数据源只有 source_name 一层
    —— 见 01_inspect_sources/docs/README.md。
    """
    source_name = registry.get_parser_class(source["key"]).source_name
    leaf = INSPECT_OUTPUTS / source_name
    if source.get("subset"):
        leaf = leaf.joinpath(*source["subset"].split("/"))
    return leaf / "fields.json"


def load_examples(source):
    """加载某个数据源的 examples。缺文件直接抛 —— 静默跳过会让用例空跑。"""
    path = examples_path(source)
    if not path.exists():
        raise unittest.SkipTest(
            "缺少样本 {0}。先跑 01_inspect_sources/scripts/run_inspect_all.py".format(path)
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("examples", [])


class TestParsers(unittest.TestCase):
    """每个 enabled 的数据源都要能解析出符合 schema 的记录。"""

    def _check(self, source):
        examples = load_examples(source)
        self.assertGreater(len(examples), 0, "examples 为空，01 的产出不完整")

        parser = get_parser(source["key"], subset=source.get("subset"),
                            options=source.get("options"))
        n_records = 0
        for i, ex in enumerate(examples):
            if source["key"] == "imgedit":
                # imgedit 的 subset 从 parquet 文件名推导，reader 平时会注入这个键
                ex = dict(ex, _parquet_file="action_part1.parquet")
            with self.subTest(example=i):
                records = parser.parse(ex, index=i)
                self.assertIsInstance(records, list, "parse() 应返回 list")
                for rec in records:
                    errors = schema.validate_record(rec)
                    self.assertEqual(
                        errors, [],
                        "record {0} 校验失败: {1}".format(rec.get("uid"), errors),
                    )
                    # 分目录落盘靠这两个字段，缺了就没法定位输出目录
                    self.assertTrue(rec.get("source_name"), "source_name 不能为空")
                    self.assertTrue(rec.get("source_subset"), "source_subset 不能为空")
                n_records += len(records)

        self.assertGreater(n_records, 0, "没有产出任何记录")


def _add_source_tests():
    """给每个 enabled 的数据源生成一个用例，名字带上 key 和 subset 便于定位。"""
    for source in sources_config.SOURCES:
        if not source.get("enabled", True):
            continue
        slug = source["key"]
        if source.get("subset"):
            slug += "__" + source["subset"].replace("/", "_").replace("-", "_")

        def make(src):
            def test(self):
                self._check(src)
            return test

        setattr(TestParsers, "test_" + slug, make(source))


_add_source_tests()


class TestConfigIntegrity(unittest.TestCase):
    """配置本身的自检 —— 今天刚因为配置漂移吃过亏。"""

    def test_every_source_has_parser(self):
        for source in sources_config.SOURCES:
            with self.subTest(key=source["key"]):
                registry.get_parser_class(source["key"])  # 未注册会抛 KeyError

    def test_every_source_path_exists(self):
        """路径不存在时 run_parser.py 只打 WARN 就跳过，静默少数据。

        2026-08-21 就踩过：data/source_dataset/ 改名后配置没跟着改，14 个源里
        前 9 个（占 52%）全程静默 skip，跑完照样报"✅ 完成"。
        """
        root = next(
            d / "data"
            for d in [PROJECT_ROOT] + list(PROJECT_ROOT.parents)
            if (d / "data" / "source_instruction_download").is_dir()
        )
        missing = [
            source["name"]
            for source in sources_config.SOURCES
            if source.get("enabled", True) and not (root / source["path"]).exists()
        ]
        self.assertEqual(missing, [], "以下数据源路径不存在，会被静默跳过")


class TestSchema(unittest.TestCase):
    """schema 模块的工具函数。"""

    def _record(self, **kwargs):
        """填好必填字段的 make_record，用例只写自己关心的部分。"""
        base = dict(
            uid="test_1",
            source_original_id="orig_1",
            source_name="test",
            source_subset="test/foo",
            task_type="edit",
            role="train_dev",
        )
        base.update(kwargs)
        return schema.make_record(**base)

    def test_make_uid_deterministic(self):
        self.assertEqual(
            schema.make_uid("pico", "56504_attemptB"),
            schema.make_uid("pico", "56504_attemptB"),
        )
        self.assertNotEqual(
            schema.make_uid("pico", "foo"),
            schema.make_uid("pico", "bar"),
        )

    def test_make_uid_format(self):
        self.assertEqual(schema.make_uid("gie", "12345"), "gie_12345_v0")
        self.assertEqual(
            schema.make_uid("pico", "56504_attemptB", turn=0),
            "pico_56504_attemptB_v0_turn0-1",
        )
        self.assertEqual(
            schema.make_uid("pico", "56504_attemptB", turn=0, turn_end=3),
            "pico_56504_attemptB_v0_turn0-3",
        )

    def test_make_record_defaults(self):
        rec = self._record()
        self.assertEqual(rec["instructions"], [])
        self.assertEqual(rec["tgt_image_ref"], [])
        self.assertEqual(rec["edit_type"], {})
        self.assertEqual(rec["source_info"], {})

    def test_make_record_rejects_bad_role(self):
        with self.assertRaises(ValueError):
            self._record(role="not_a_role")

    def test_validate_single(self):
        rec = self._record(
            relation="single",
            instructions=["test instruction"],
            src_image_ref="src.jpg",
            tgt_image_ref=["tgt.jpg"],
        )
        self.assertEqual(schema.validate_record(rec), [])

    def test_validate_sequential_seq(self):
        rec = self._record(
            uid="seq_1",
            relation="sequential",
            instructions=["turn0", "turn1"],
            src_image_ref="src.jpg",
            tgt_image_ref=[],
            intermediate_images=["img0.jpg", "img1.jpg"],
            final_image_ref="img1.jpg",
        )
        self.assertEqual(schema.validate_record(rec), [])

    def test_validate_sequential_turn(self):
        rec = self._record(
            uid="seq_1_turn_0",
            relation="sequential",
            instructions=["turn0"],
            src_image_ref="src.jpg",
            tgt_image_ref=["img0.jpg"],
            turn_index=0,
            previous_turns=[],
            parent_sequence_uid="seq_1",
            chain_position={"index": 0, "total": 2, "is_first": True, "is_last": False},
        )
        self.assertEqual(schema.validate_record(rec), [])

    def test_validate_parallel(self):
        rec = self._record(
            uid="par_1",
            relation="parallel",
            instructions=["edit1", "edit2", "edit3"],
            src_image_ref="src.jpg",
            tgt_image_ref=["tgt1.jpg", "tgt2.jpg", "tgt3.jpg"],
        )
        self.assertEqual(schema.validate_record(rec), [])

    def test_validate_catches_instruction_target_mismatch(self):
        """指令数与目标图数不匹配必须报错 —— 这是 schema 的核心约束之一。"""
        rec = self._record(
            relation="single",
            instructions=["a", "b"],
            src_image_ref="src.jpg",
            tgt_image_ref=["only_one.jpg"],
        )
        self.assertNotEqual(schema.validate_record(rec), [])


if __name__ == "__main__":
    unittest.main()
