# dataset_collection

人脸编辑数据集的采集与构建流水线。十个阶段编号 `01`–`10` **全局连续**，按四组收纳：

| 组 | 职责 | 阶段 |
|---|---|---|
| `A_ingest_and_format/` | 摄入原始数据，统一成同一份 schema | 01, 02 |
| `B_instruction_processing/` | 只看**指令文本**，筛出人物相关的编辑 | 03, 04 |
| `C_image_processing/` | 涉及**图像**：筛源图、图文匹配、生成目标图、筛目标图 | 05–08 |
| `D_augmentation/` | 数据不够时的扩量手段 | 09, 10 + `manual_collection/` |

组名前缀用字母（`A_`–`D_`）而非数字，避免与阶段编号混淆：说「05」永远指
`05_filter_src_image`，不会有歧义。**组只做视觉收纳，不参与定位** —— 阶段编号在
整个 `dataset_collection/` 内唯一。

`D_augmentation/manual_collection/` 没有编号，因为它不是主链上的一步：它是旁路
数据源（人工/agent 调商业软件采集），产物要回流到 `01`/`02` 重新解析。

---

## 数据流与实际产出

```
原始数据源（JSON / JSONL / 各种嵌套结构）
      ↓
01_inspect_sources     检查各源字段结构 → 14 个 fields.json + HTML 报告
      ↓
02_unified_parser      统一解析成标准 schema，**一个数据集一个目录**
      │                  outputs/<source_name>/<source_subset>/
      │                  ├─ unified_train_dev.jsonl    合计 4,291,950 条（5.2G）
      │                  └─ unified_source_pool.jsonl  合计   137,726 条（138M）
      │                  28 个叶子目录，7 个数据集
      ↓
03_filter_instruction_rule    英文关键词规则四分
      │                  ├─ drop      2,257,881  (52.6%)  明确非人物，丢弃
      │                  ├─ pending   1,154,633  (26.9%)  命中关键词，待 LLM 二判
      │                  ├─ bypass      853,781  (19.9%)  判不了，挂账见下
      │                  └─ keep         25,655  ( 0.6%)  pico 自带 edit_type 命中
      ↓
04_filter_instruction_llm     keep + pending = 1,180,288 → 去重 895,299 → LLM 全部标完
      │                  └─ hc_labeled.jsonl  1,180,288 条 ⭐ B 组交给 C 组的产物
      ↓
05_filter_src_image           分辨率 + LAION 美学分，筛 src_image
      ↓
06_match_src_image_instruction 图文匹配检测
      ↓
07_generate_tgt_image         gpt-image-2 生成目标图
      ↓
08_filter_tgt_image           目标图质检
```

四路合计 2,257,881 + 1,154,633 + 853,781 + 25,655 = 4,291,950，与 02 输出一致，无遗漏。
04 的 895,299 条唯一指令全部标注完成，0 错误、0 schema 违规、0 待重标。

---

## 分数据集执行（2026-08-21 起）

**产出按数据集隔离**：`outputs/<source_name>/<source_subset>/`，两段都是记录里的
**字段原值**，不做加工 —— 路径和字段一对一可逆，下游不需要知道额外规则。代价是
`pico-banana-400k/pico/sft` 这类前缀重复一次，认了；靠模糊匹配去重复只有 3/7 能
精确剥掉，剩下的要写没人敢改的规则，且不可逆。

**代码只有一份**，按数据集参数化（`--source` / `--out-dir`），不按数据集切目录 ——
切目录会在两周内漂移成 N 份不同步的 parser。

**执行粒度 = `sources_config.SOURCES` 的一行**，14 行 14 个执行单元。subset 内部
是不是多类不影响执行：`imgedit` 的 8 类混在 37 个 parquet 里、`inter-edit-train`
的 4 类混在 275 个分片里，物理上无法只读其中一类，所以这两个的重跑粒度是整个数据集。
但重跑它不拖累别的数据集 —— 这已经是拆分要解决的核心问题。

| 数据集 | 条数 | 叶子数 | 类型 |
|---|---:|---:|---|
| `gpt-image-edit-1.5m` | 1,553,575 | 6 | 编辑对 |
| `inter-edit-train` | 1,099,964 | 4 | 编辑对 |
| `imgedit` | 940,351 | 8 | 编辑对 |
| `pico-banana-400k` | 698,060 | 3 | 编辑对 |
| `sfhq-t2i` | 122,726 | 5 | 源图池 |
| `ffhq` | 10,000 | 1 | 源图池 |
| `celebamask-hq` | 5,000 | 1 | 源图池 |

⚠️ **目录深度不齐**（`ultraedit/` 两层、`hqedit/edit/` 三层），因为 subset 含 `/`
时自然成为多层目录。**glob 一律用 `**` 配文件名，不要按固定层数写。**

两种 role 用**文件名**区分而非目录（`unified_train_dev.jsonl` /
`unified_source_pool.jsonl`），下游 glob `**/unified_train_dev.jsonl` 就精确拿到
编辑对，不必维护「哪些是源图池」的排除名单。

**A 组已切分完成**（01 的 14 个目录、02 的 28 个目录）。02 的存量是从旧的单文件
切出来的，不是重跑 —— 字节级一致（5,675,548,668 = 两边相同），几分钟 vs 几小时。

**B 组已切分完成**（03/04 各 21 个叶子，2026-08-21）。与 A 组的差别有两处，都是
实测后有意偏离的：

1. **03 存量用重跑而非切分。** 全量重跑只要约 10 分钟（实测 8,293 rec/s），
   而 drop 路只留统计和抽样，`drop_by_reason` 的键是 `omniedit/original_no_kw`
   （不含 source_name）和 `pico_drop:Zoom in`（完全不含 subset）—— 切分无法还原
   每叶的 drop 数，全局对账链会断在 drop 上。重跑结果与旧产出**逐 uid 完全一致**。
   A 组选切分的前提是「重跑要几个小时」，在 03 上不成立。

2. **04 多了一层跨数据集缓存。** 按叶子独立跑要 942,537 次 LLM 调用，全局去重只需
   895,299 次 —— 同一句在多个数据集里各标一次，多花 47,238 次（5.0%）。所以去重
   状态提到阶段级 SQLite（`04/outputs/_cache/labels.db`），主键是
   `(prompt_version, engine, key_sha256)` 而非只有指令哈希：标注是
   f(指令, prompt, taxonomy, 模型) 的函数，只用指令哈希的话改了 prompt 会静默命中
   旧标注。「新数据集接进来只标新增部分」也是同一个机制。

拆开后全局总数没人看了，两个模块各有 `scripts/rollup_stats.py` 汇总对账，
对不上非零退出。

C/D 两组尚未按此结构改造。

---

## 各阶段状态

| 阶段 | 职责 | 状态 |
|---|---|---|
| `A/01_inspect_sources/` | 检查原始字段结构，产出 HTML 报告 | ✅ 已分数据集 |
| `A/02_unified_parser/` | 每源一个 Parser，输出统一 schema | ✅ 已分数据集 |
| `B/03_filter_instruction_rule/` | 英文关键词硬规则四分 | ✅ 已分数据集 |
| `B/04_filter_instruction_llm/` | LLM 二筛 + Taxonomy v2 回标 | ✅ 已分数据集 |
| `C/05_filter_src_image/` | 分辨率 + 美学分筛源图 | ✅ 有产出 |
| `C/06_match_src_image_instruction/` | 图文匹配检测 | 🚧 待实现 |
| `C/07_generate_tgt_image/` | gpt-image-2 生成目标图 | ✅ 有产出 |
| `C/08_filter_tgt_image/` | 目标图质检 | ⬜ 空目录，待建 |
| `D/09_synthesize_instruction/` | 合成复杂指令 | ✅ 有产出 |
| `D/10_augment_multiturn/` | 多轮数据增强 | 🚧 占位 |
| `D/manual_collection/` | 商业软件人工采集（旁路源）| ⬜ 空，待采 |

各阶段的运行命令、踩坑记录、taxonomy 定义都在**子目录自己的 README**里，本文件只讲全局。

---

## ⚠ 挂账：hc_bypass 853,781 条

03 产出的 `hc_bypass.jsonl`（占全量 19.9%）**没有进入 04**。这是有意的，不是遗漏。

它们是规则层**判不了**，而非判成了「非人物」—— 人物比例未知，需要补判：

| 原因 | 条数 | 来源 | 补救成本 |
|---|---:|---|---|
| `cjk_not_filterable` | 624,424 | interedit/*（中文指令，关键词表是英文的）| 低，直接送 LLM 即可 |
| `no_src_image` | 229,357 | pico/multi-turn（缺输入图引用）| 高，需 09 补图 |

**数据不够时从这里补，优先捞 CJK 那 62 万条。**
操作方式见
[`B_instruction_processing/04_filter_instruction_llm/README.md`](B_instruction_processing/04_filter_instruction_llm/README.md)
的「备用数据源」一节。

---

## 统一 Schema

核心字段：

- `uid` — 全局唯一标识
- `source_name` / `source_subset` — 数据集与子集
- `relation` — `single` | `sequential` | `parallel`
- `instructions` — `list[str]`
- `src_image_ref` — `str`
- `tgt_image_ref` — `list[str]`
- `source_info` — dict，**原始数据完整保留** ⭐

Multi-turn 扩展：`turn_index` / `previous_turns` / `parent_sequence_uid` /
`intermediate_images` / `chain_position`

04 的标注统一写在 **`label`** 字段，下游读 `rec["label"]`。

Schema 设计文档：`A_ingest_and_format/01_inspect_sources/docs/UNIFIED_SCHEMA_V3.md`

---

## 原始数据位置

已于 2026-08-09 整合到项目根目录的 `data/`：

- `data/source_instruction_download/original_instructions/` — 元数据（JSON / JSONL）
- `data/source_image_download/` — 下载的图片

> ⚠️ 原 `data/source_dataset/` 已改名为 `source_instruction_download/original_instructions/`，
> 但 `sources_config.py` 的路径没跟着改，导致 14 个源里前 9 个静默 skip
> （2026-08-21 修复）。这类改名要连着配置一起改。

---

## 设计取舍

**为什么要 A 组这一层** —— 原始数据格式各异，single-turn 和 multi-turn 逻辑分散，
每加一个数据源要改多处代码。统一成一份 schema 后，新增数据源只需加一个 Parser，
下游全部只处理统一格式。

**为什么按「指令」和「图像」分组（B / C）** —— 这是成本和硬件的分界：B 组只处理
文本，纯 CPU、可大批量跑；C 组要过 CLIP、要调图像生成 API，慢且贵。先用便宜的
文本筛把量降下来，再让图像阶段只处理筛剩的部分。

**为什么规则筛之后还要 LLM 筛** —— 规则判不了「对象是不是人」。pico 自带的
`edit_type`（如 `pose_gesture`）只说明做了什么编辑，不说明对象是谁，人偶摆姿势
也会被归进人物类；LLM 实测只认同 92.5%，1,516 条其实是人偶 / 玩偶 / 街景 / 汽车。
详见 04 README 的「踩过的坑」。

**为什么先筛源图再生成** —— 源图差，编辑结果一定差，重新生成多少次都救不回来。
