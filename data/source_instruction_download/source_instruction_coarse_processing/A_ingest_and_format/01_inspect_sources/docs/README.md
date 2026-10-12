# 数据源检查工具

为每个数据源生成字段档案：字段名（支持嵌套如 `conversations[0].value`）、覆盖率、
类型、样本值、前 3 条完整记录。产出逐源 JSON（机器读）+ 一份汇总 HTML（人看）。

## 运行

```bash
cd scripts/
python run_inspect_all.py --output ../reports/all_sources.html

# 只采 1 条，快速看结构
python run_inspect_all.py --sample_size 1 --output ../reports/quick_peek.html

# 路径缺失时不中断
python run_inspect_all.py --force --output ../reports/all_sources.html
```

数据源清单**直接读 `02_unified_parser/configs/sources_config.py` 的 `SOURCES`**。
01 曾自己维护一份平行列表，两边漂移过 —— 01 那份还留着 2026-08-11 已剔除的
SEED / FFHQ-Makeup / FFE-Bench。清单只留一份，01 只做格式名到 loader 的映射。
**新增数据源不需要动 01 的代码。**

## 输出：一个数据源一个目录

```
outputs/<source_name>/<source_subset>/fields.json
reports/all_sources.html
```

路径规则与 02 相同（两段都是字段原值），但 01 是**每源一个目录（14 个）**，
不像 02 那样展开到 subset（28 个）：

- 01 看的是**字段结构**，而 `imgedit/add` 和 `imgedit/remove` 的字段结构完全一样，
  分开检查是浪费。
- subset 是 parser 在 02 里推出来的，01 运行时还不知道有哪些。

所以动态源（`interedit` / `imgedit` / `sfhq`）只有 `source_name` 一层，
配置里写死 subset 的那 9 个才有第二层。

```
outputs/
├── gpt-image-edit-1.5m/{hqedit/edit,hqedit/generate,omniedit/original,
│                        omniedit/rewrite,omniedit/complex,ultraedit}/
├── pico-banana-400k/pico/{sft,preference,multi-turn}/
├── inter-edit-train/          ← 动态 subset，只一层
├── imgedit/                   ← 同
├── sfhq-t2i/                  ← 同
├── ffhq/ffhq/source-pool/
└── celebamask-hq/celebamask-hq/source-pool/
```

`_legacy_flat_json/` 是改成分目录之前的扁平产出（`GPT-Image-Edit___HQ-Edit___Edit.json`
这种人类可读名，与 `source_name` 不是同一套口径），还含已剔除的 FFE-Bench。
确认无误后可删。

## 两处按数据源特调

- **interedit**（`jsonl_dir`）只探第一个分片。275 个分片 schema 相同，全读是浪费。
- **imgedit**（`parquet_dir`）必须探整个目录。只探 `action_part1` 会漏掉其他
  edit_type 的路径形态与 schema 差异 —— 见 `inspect_source.load_parquet_dir` 的说明。

## 支持的格式

JSON / JSONL / JSONL.GZ / CSV / Parquet（需 pandas + pyarrow）/ 图片目录。
默认采样 100 条；大 JSON 会全量加载（GIE 的 600MB 文件）。

## 相关

- Schema 设计：[UNIFIED_SCHEMA_V3.md](UNIFIED_SCHEMA_V3.md)
- 下一步：[02_unified_parser](../../02_unified_parser/README.md) 按此结构写 Parser
