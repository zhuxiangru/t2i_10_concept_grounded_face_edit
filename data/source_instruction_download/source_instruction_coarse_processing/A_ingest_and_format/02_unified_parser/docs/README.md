# Phase 2: 统一解析器（Unified Parser）

## 概述

把所有数据源（14 个）解析成 **统一 Schema v3** 格式，供后续的过滤、分类、检测等步骤使用。

**输入**：14 个异构数据源（JSON/JSONL/CSV/Parquet/目录结构等）  
**输出**：统一的 JSONL 文件，每行一条符合 `UNIFIED_SCHEMA_V3` 的记录

## 项目结构

```
02_unified_parser/
├── README.md                    # 本文档
├── run_parser.py                # CLI 入口
├── configs/
│   └── sources_config.py        # 14 个数据源的路径和格式配置
├── src/
│   ├── schema.py                # 统一 schema v3 定义 + 校验
│   ├── readers.py               # 原始格式读取器（JSON/JSONL/CSV/Parquet/目录）
│   ├── dispatcher.py            # 调度器：批量运行 Parser
│   └── parsers/
│       ├── base.py              # BaseParser 抽象类
│       ├── registry.py          # Parser 注册表
│       ├── gie_parser.py        # GPT-Image-Edit (6 subsets)
│       ├── pico_parser.py       # Pico-Banana (SFT, Preference, Multi-Turn)
│       ├── seed_parser.py       # SEED-Data-Edit
│       ├── interedit_parser.py  # Inter-Edit
│       ├── imgedit_parser.py    # ImgEdit
│       ├── ffhq_parser.py       # FFHQ-Makeup
│       └── sfhq_parser.py       # SFHQ-T2I
├── tests/
│   └── test_parsers.py          # 单元测试（使用 Phase 1 的 examples）
└── outputs/                     # 输出目录（.gitignore）
```

## 快速开始

### 1. 列出所有数据源

```bash
python3 run_parser.py --list
```

输出示例：
```
已注册 Parser (9 个):
  - gie, pico_sft, pico_preference, pico_multiturn, ...

配置的数据源 (14 个):
  #   KEY               SUBSET                   FMT              NAME
  0   gie               hqedit/edit              json             ✓ GPT-Image-Edit / HQ-Edit / Edit
  1   gie               hqedit/generate          json             ✓ GPT-Image-Edit / HQ-Edit / Generate
  ...
  
  ✓/✗ = 数据路径是否存在
```

### 2. 解析单个数据源

```bash
# Pico-Banana SFT
python3 run_parser.py --source pico_sft --output outputs/pico_sft_unified.jsonl

# SEED-Data-Edit（前 100 条，冒烟测试）
python3 run_parser.py --source seed --limit 100 --output outputs/seed_sample.jsonl

# GPT-Image-Edit 的某个子集
python3 run_parser.py --source gie --subset hqedit/edit --output outputs/gie_edit.jsonl
```

### 3. 解析所有数据源到一个文件

```bash
python3 run_parser.py --all --output outputs/unified_all.jsonl
```

### 4. 多轮数据的输出粒度控制

多轮数据源（Pico Multi-Turn, SEED, Inter-Edit）默认输出 **序列级 + Turn 级** 两种记录（`emit="both"`）：

- **序列级**：一条记录保存完整链条（`instructions=[turn0, turn1, ...]`, `intermediate_images=[...]`）
- **Turn 级**：每个 turn 单独一条记录（`turn_index=0,1,...`, `parent_sequence_uid` 链接回序列）

可以通过 `--emit` 覆盖：

```bash
# 只要 Turn 级记录（用于训练）
python3 run_parser.py --source pico_multiturn --emit turn --output outputs/pico_mt_turns.jsonl

# 只要序列级记录（用于分析）
python3 run_parser.py --source pico_multiturn --emit sequence --output outputs/pico_mt_seqs.jsonl
```

## 支持的数据源

| # | Key | Source Name | Subset | Relation | Role | 说明 |
|---|-----|-------------|--------|----------|------|------|
| 1-6 | `gie` | gpt-image-edit-1.5m | hqedit/edit, hqedit/generate, omniedit/original, omniedit/rewrite, omniedit/complex, ultraedit | single | train_dev | 6 个子集，同一个 Parser |
| 7 | `pico_sft` | pico-banana-400k | pico/sft | single | train_dev | 单步编辑 |
| 8 | `pico_preference` | pico-banana-400k | pico/preference | single | train_dev | 单步编辑 + rejected_images |
| 9 | `pico_multiturn` | pico-banana-400k | pico/multi-turn | sequential | train_dev | 多轮链式编辑（2-6 turns） |
| 10 | `seed` | seed-20k | seed/20k | sequential | train_dev | 多轮链式编辑 |
| 11 | `interedit` | inter-edit-train | interedit/{add,remove,alter} | single | train_dev | 单步编辑（动态 subset） |
| 12 | `imgedit` | imgedit | imgedit/{action,add,...} | single | train_dev | 单步编辑（动态 subset） |
| 13 | `ffhq_makeup` | ffhq-makeup | ffhq-makeup/bare2makeup | parallel | source_pool | 并行多分支（无指令） |
| 14 | `sfhq` | sfhq-t2i | sfhq/{DALLE3,Midjourney,...} | single | source_pool | 文生图池（动态 subset） |

**关键发现**：Inter-Edit 文档标注为"链式"，但实测每个 `source_id` 只对应一条记录（3000/3000 唯一），因此按 `single` 解析。

## 统一 Schema v3 核心字段

### 基本信息
- `uid`: 稳定哈希 UID（重跑不重复）
- `source_name`, `source_subset`: 数据源标识
- `task_type`: `"edit"` | `"generation"`
- `role`: `"train_dev"` | `"held_out_eval"` | `"source_pool"`
- `relation`: `"single"` | `"sequential"` | `"parallel"`

### 指令与图像（所有 relation 都用）
- `instructions`: list[str]（单步=1个元素，多轮=多个元素，并行=多个独立指令）
- `src_image_ref`: str（源图路径）
- `tgt_image_ref`: list[str]（目标图列表，与 instructions 对齐）

### Sequential 专用（多轮编辑）
- **序列级记录** (`turn_index=None`):
  - `intermediate_images`: list[str]（各轮输出图，与 instructions 对齐）
  - `final_image_ref`: str（最终图）
- **Turn 级记录** (`turn_index=0,1,...`):
  - `turn_index`: int（第几个 turn）
  - `previous_turns`: list[str]（前序指令）
  - `parent_sequence_uid`: str（指向序列级记录的 uid）
  - `chain_position`: dict（链中位置信息）

### 编辑分类（后续填充）
- `source_edit_type`: str | None（原始数据自带的标签）
- `edit_type`: dict（我们的统一分类，初始为 `{}`，由 s05_taxonomy 填充）

### 原始数据保留
- `source_info`: dict（完整原始记录，不做任何修改）

完整字段说明见 [../01_inspect_sources/docs/UNIFIED_SCHEMA_V3.md](../01_inspect_sources/docs/UNIFIED_SCHEMA_V3.md)

## 开发指南

### 添加新数据源的 Parser

1. **创建 Parser 类**（继承 `BaseParser`）：

```python
# src/parsers/my_parser.py
from .base import BaseParser
from .registry import register

@register
class MyParser(BaseParser):
    key = "my_source"
    source_name = "my-dataset"
    uid_prefix = "my"
    subset = "my/subset"
    task_type = "edit"
    role = "train_dev"
    relation = "single"
    fmt = "jsonl"
    
    def parse(self, record, index=None):
        instruction = record.get("instruction", "").strip()
        if not instruction:
            return []  # 跳过
        
        uid = self.make_uid(self.subset, index, instruction[:80])
        return [
            self.record(
                uid=uid,
                instructions=[instruction],
                src_image_ref=record.get("src_img"),
                tgt_image_ref=[record.get("tgt_img")],
                source_info=record,
            )
        ]
```

2. **注册到 `src/parsers/__init__.py`**：

```python
from . import my_parser
```

3. **添加配置到 `configs/sources_config.py`**：

```python
SOURCES.append({
    "key": "my_source",
    "name": "My Dataset",
    "subset": "my/subset",
    "path": "path/to/data.jsonl",
    "fmt": "jsonl",
    "enabled": True,
})
```

4. **编写测试**（使用真实数据的前几条）：

```python
# tests/test_parsers.py
def test_my_parser(self):
    examples = [{"instruction": "test", "src_img": "a.jpg", "tgt_img": "b.jpg"}]
    self._test_parser("my_source", "my/subset", examples)
```

### 多轮数据的处理

使用 `build_sequence_records()` 自动展开：

```python
def parse(self, record, index=None):
    instructions = record.get("turns", [])
    step_images = record.get("step_outputs", [])
    
    uid = self.make_uid(self.subset, index, instructions[0][:80])
    return self.build_sequence_records(
        seq_uid=uid,
        instructions=instructions,
        src_image_ref=record.get("src"),
        step_images=step_images,
        source_info=record,
    )
```

`build_sequence_records()` 自动处理：
- 单轮序列（len=1）退化为 `relation="single"`
- 按 `self.emit`（或配置的 `options.emit`）输出序列级/Turn 级/两者

## 测试

```bash
# 运行所有单元测试
python3 -m unittest discover -s tests -v

# 冒烟测试（前 10 条）
python3 run_parser.py --source pico_sft --limit 10 --output outputs/test.jsonl
```

测试覆盖：
- ✅ 所有 9 个 Parser 的字段映射
- ✅ Schema 校验（single / sequential / parallel）
- ✅ 多轮展开逻辑（序列级 + Turn 级）
- ✅ 所有 9 种物理格式的读取器

## 输出验证

每条输出记录都经过 `schema.validate_record()` 校验，确保：

- ✅ 必填字段完整
- ✅ 枚举字段合法（role / task_type / relation）
- ✅ 列表字段对齐（instructions vs tgt_image_ref）
- ✅ Sequential 记录的多轮字段一致性
- ✅ Parallel 记录的并行分支对齐

失败时默认告警并跳过；使用 `--strict` 遇到错误立即停止。

## 与 Phase 1 的协同

Phase 1（`01_inspect_sources/`）生成的 JSON 报告中的 `examples` 字段（前 3 条完整记录）被直接用作 Phase 2 的单元测试输入，确保 Parser 与实际数据结构对齐。

## 已知问题与设计决策

1. **Inter-Edit 不是链式**  
   文档标注为"链式多步"，但实测 `source_id` 与 `sample_id` 一一对应，legacy unifier 也按 single 处理。本框架按 `single` 解析，但保留了 `source_id` 可扩展性（未来如果发现跨分片的链）。

2. **FFHQ-Makeup 无指令**  
   `instructions = ["", "", "", "", ""]`（空槽），`role="source_pool"`。下游用模板填充（例如 "Apply makeup style {i}"）。

3. **SFHQ-T2I 是文生图**  
   `task_type="generation"`, `instructions=[]`, `generation_prompt=<text_prompt>`。它是图像池，不是编辑数据。

4. **GIE hqedit/generate vs hqedit/edit**  
   名字含 "generate" 的子集 `task_type="generation"`，其余为 `"edit"`。实际数据结构完全相同（conversations + image）。

5. **SEED 图片命名规则**  
   累积 mask basename：`50.png` → `50.jpg`, `13.png` 叠加后 → `50_13.jpg`。

## 下一步（Phase 3）

Phase 2 输出的 `unified_all.jsonl` 将作为 Phase 3 的输入，进行：

- 文本过滤（移除低质量指令、PII、NSFW 等）
- 编辑分类（填充 `edit_type` 字段）
- 人脸检测（填充 `face_bboxes`）
- 区域检测（填充 `edit_regions`）

## 许可与引用

本框架仅用于内部数据处理流程。各数据源的版权归原作者所有，使用时需遵守其许可协议。
