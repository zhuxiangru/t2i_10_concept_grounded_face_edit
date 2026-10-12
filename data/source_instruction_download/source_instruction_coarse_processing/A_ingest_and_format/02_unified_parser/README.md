# Phase 2: Unified Parser

将 14 个异构数据源解析为统一的 Schema v3 格式。

---

## 快速开始

```bash
# 1. 列出所有数据源
cd scripts/
python run_parser.py --list

# 2. 冒烟测试（每个数据源前 5 条，写到 /tmp 不碰正式产出）
python run_parser.py --all --limit 5 --out-dir /tmp/smoke

# 3. 完整解析（1-1.5 小时）
python run_parser.py --all --out-dir ../outputs

# 4. 只重跑一个数据源（只覆盖它自己的目录）
python run_parser.py --source pico_sft --out-dir ../outputs
```

---

## 输出：一个数据集一个目录

产出落到 `outputs/<source_name>/<source_subset>/`，两段都是记录里的**字段原值**，
不做任何加工 —— 路径和字段一对一可逆，下游不需要知道额外规则。代价是
`pico-banana-400k/pico/sft` 这类前缀会重复一次，认了。

| 文件 | role | 内容 | 去向 |
|---|---|---|---|
| `**/unified_train_dev.jsonl` | `train_dev` | 编辑对（自带指令 + target） | 03_filter_instruction_rule 过规则 |
| `**/unified_source_pool.jsonl` | `source_pool` | 源图池（只有图） | 09_synthesize_instruction 合成指令 |
| `**/stats.json` | | 该叶子的条数，供对账 | |

两种 role 用**文件名**区分（而非目录），下游 glob `**/unified_train_dev.jsonl`
就精确拿到编辑对，不必维护「哪些是源图池」的排除名单。

**执行粒度 = `sources_config.SOURCES` 的一行**，14 行 14 个执行单元。
subset 内部是不是多类不影响执行 —— `imgedit` 的 8 类混在 37 个 parquet 里、
`inter-edit-train` 的 4 类混在 275 个分片里，物理上无法只读其中一类，
所以这两个数据集的重跑粒度是整个数据集。但重跑它不会拖累别的数据集，
这已经是拆分要解决的核心问题。

⚠️ 各数据集目录深度不齐（`ultraedit/` 两层、`hqedit/edit/` 三层），
因为 subset 含 `/` 时自然成为多层目录。**glob 一律用 `**` 配文件名，
不要按固定层数写。**

```
outputs/
├── gpt-image-edit-1.5m/{hqedit/edit,hqedit/generate,omniedit/original,
│                        omniedit/rewrite,omniedit/complex,ultraedit}/
├── pico-banana-400k/pico/{sft,preference,multi-turn}/
├── inter-edit-train/interedit/{local,add,remove,texture}/
├── imgedit/imgedit/{add,remove,replace,action,adjust_canny,
│                    style_transfer,background,hybrid}/
├── sfhq-t2i/sfhq/{FLUX1_schnell,SDXL,FLUX1_dev,FLUX1_pro,DALLE3}/
├── ffhq/ffhq/source-pool/
└── celebamask-hq/celebamask-hq/source-pool/
```

共 28 个叶子目录：编辑对 4,291,950 条 + 源图池 137,726 条 = 4,429,676。

`_legacy_single_file/` 是 2026-08-16 那次全量跑出的两个大文件（未按数据集拆分）。
现有 28 个目录由 `scripts/split_legacy_outputs.py` 从它切出，字节级一致
（两边都是 5,675,548,668 字节），不是重跑的结果。下游确认无误后
`_legacy_single_file/` 和那个切分脚本都可以删。

---

## 数据源（2026-08-11 调整后，14 个配置 / 7 个数据源）

### 编辑对（自带指令 + target，role=train_dev）

| 数据源 | 记录数 | Relation | 说明 |
|--------|--------|----------|------|
| **GPT-Image-Edit** (6个子集) | 1,553,575 | single | HQ-Edit, OmniEdit, UltraEdit |
| **Pico SFT** | 257,730 | single | 单步编辑 |
| **Pico Preference** | 56,473 | single | 带 rejected |
| **Pico Multi-Turn** | 383,857 | sequential | 多轮展开 5倍 |
| **Inter-Edit** | 1,099,964 | single | 275个分片，中英混合 |
| **ImgEdit** | 940,351 | single | 37 个 parquet，8 类 edit_type |

### 源图池（只有图，无指令无 target，role=source_pool）

指令由 `08_instruction_synthesis` 合成，目标图由 `06_target_image_generation` 生成。

| 数据源 | 记录数 | 说明 |
|--------|--------|------|
| **SFHQ-T2I** | 122,726 | 文生图池，5 个生成模型，自带 generation_prompt |
| **FFHQ** | 10,000 | 1024×1024 PNG，按下载进度定 |
| **CelebAMask-HQ** | 5,000 | 1024×1024 JPEG，按下载进度定 |

### 已移除（2026-08-11）

SEED-20K / FFHQ-Makeup / FFE-Bench —— 配置条目、parser、reader 都已删除，
磁盘数据保留。理由见 `configs/sources_config.py` 末尾的说明。

---

## 统一 Schema v3

### 三种 relation

- **single**: 单步编辑（1条指令 → 1张目标图）
- **sequential**: 多轮链式（Turn 0 → Turn 1 → Turn 2 ...）
- **parallel**: 并行编辑（同一源图的多个独立变体）

### 关键字段

```json
{
  "uid": "pico_101_attemptB_v0_turn0-1",
  "source_original_id": "101_attemptB",
  "source_name": "pico-banana-400k",
  "source_subset": "pico/sft",
  "relation": "single",
  "instructions": ["把天空改成粉色"],
  "src_image_ref": "original.jpg",
  "tgt_image_ref": ["edited.jpg"],
  "source_info": {
    "raw": { /* 原始数据 */ },
    "sequence": { /* Multi-Turn完整序列信息 */ }
  }
}
```

---

## 架构

```
CLI (run_parser.py)
  ↓
Dispatcher (src/dispatcher.py)
  ↓
Config (configs/sources_config.py)
  ↓
Reader (src/readers.py) → 8种格式 → dict迭代器
  ↓
Parser (src/parsers/*.py) → 字段映射 → 统一记录
  ↓
Schema (src/schema.py) → 校验
  ↓
ShardedWriter (src/dispatcher.py) → 按 source_name/source_subset 分目录
  ↓
outputs/<source_name>/<source_subset>/unified_{train_dev,source_pool}.jsonl
```

---

## 详细文档

- **[使用文档](docs/README.md)** - 完整的使用指南和开发指南
- **[实现总结](docs/IMPLEMENTATION_SUMMARY.md)** - 实现细节和统计数据
- **[设计决策](docs/DESIGN_DECISIONS.md)** - Multi-Turn 策略和 UID 格式

---

## 测试

```bash
# 单元测试（25 个用例，56 个 subtest）
python -m pytest tests/ -q

# 端到端测试
cd scripts/
python run_parser.py --source pico_sft --limit 100 --out-dir /tmp/smoke
```

用例**由 `sources_config.SOURCES` 驱动**，输入是 01 抓的真实样本
（`01_inspect_sources/outputs/**/fields.json` 的 `examples`）。新增数据源不用动测试文件：
加配置 + 注册 parser + 重跑 01，用例自动覆盖。

两个守卫是 2026-08-21 补的，都针对**静默失败**：

- `test_every_source_path_exists` —— 路径不存在时 `run_parser.py` 只打 WARN 就跳过。
  那天 `data/source_dataset/` 改名后配置没跟着改，14 个源里前 9 个（占 52%）全程
  静默 skip，跑完照样报"✅ 完成"。
- `examples` 为空直接 fail —— 老测试 `load_examples()` 找不到文件时返回 `[]`，
  用例空跑照样"通过"。10 个手写用例里有 3 个（seed / ffhq_makeup / imgedit 旧报告名）
  在 2026-08-11 剔除数据源后就失效了，一直没人发现。

---

**状态**: ✅ 生产就绪
**最后更新**: 2026-08-21（改为一个数据集一个目录）
