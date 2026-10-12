# Phase 03 设计决策与复盘

日期：2026-08-11

---

## 1. 上一轮的 bug：`hc_keep.jsonl` 产出 0 条

### 现象

`outputs/run.log`（16:32–16:41 那一轮）：4,721,038 条读入，
**0 keep** / 1,393,203 pending / 3,327,835 drop。`hc_drop_summary.tsv` 里
没有任何 `pico_keep:` 或 `pico_drop:` 开头的原因。

### 根因：代码读错字段，不是 schema 问题

旧 `scripts/run_rule_filter.py:151`：

```python
def get_edit_type(rec):
    source_info = rec.get("source_info", {})
    if isinstance(source_info, dict):
        raw = source_info.get("raw", {})
        return raw.get("edit_type")     # ← 永远是 None
    return None
```

Schema v3 把数据源自带的标签定义在**顶层 `source_edit_type`**
（`02_unified_parser/src/schema.py` 的 `FIELD_ORDER`），pico parser 在
`pico_parser.py:49` 和 `:83` 正确写入了。`source_info.raw` 这一层只有 sequential
记录才有（`parsers/base.py` 的 `build_sequence_records` 把原始数据包进 `raw`）。

实测一条 pico/sft 记录：

```
source_edit_type : 'Remove an existing object'      ← 值在这里
source_info keys : ['open_image_input_url', 'text', 'output_image',
                    'edit_type', 'summarized_text']   ← 没有 'raw' 键
```

### 影响

`PICO_KEEP` / `PICO_DROP` / `PICO_NEUTRAL` 三张表（共 35 类）全程未命中，
31.4 万条 pico/sft + pico/preference 退化成纯关键词判断，一份现成的高质量预标注被浪费。

### 修复

3 行，schema 不动，Phase 2 不重跑：

```python
def get_source_edit_type(rec):
    edit_type = rec.get("source_edit_type")
    if edit_type:
        return edit_type
    ...  # sequential 记录的 source_info.raw 作兜底
```

### 防复发

字段读取散在 CLI 脚本里就会重演这类错误，所以单独抽出 `src/schema_adapter.py`
作为读 Schema v3 的唯一入口，并在 `tests/test_rule_filter.py` 里放三条断言锁住：
顶层取值、`source_info.raw` 兜底、两处都没有（pico/multi-turn 的真实情况）。

另加一条端到端回归：一条真实 pico/sft 记录
（`source_edit_type='Modify expressions (smile, frown, neutral)'`）必须判成
`keep` + `('expression', 'face_edit')`。上一轮的 bug 会让这条断言直接失败。

---

## 2. 为什么砍掉长度过滤

### 原假设

README 原本规划「指令长度 5–200 词」，直觉是短指令 = 简单编辑 = 低质量。抽样也确实
显示 18.5% 的指令 < 5 词，且有 `"移除"×523`、`"remove"×93`、`"add a hat."×87` 这类
看着很像垃圾的高频重复。

### 实测：假设是错的

分层抽样 102,900 条，按「词数档 × 是否命中人物关键词」交叉统计：

| 数据集 | <7词·命中人物 | <7词·不命中 | ≥7词·命中 | ≥7词·不命中 | 中文 |
|---|---|---|---|---|---|
| pico | 89 | 180 | 9,510 | 16,817 | 4 |
| omniedit | 994 | 853 | 9,319 | 13,330 | 4 |
| interedit | 907 | 5,679 | 1,024 | 2,112 | 12,678 |
| imgedit | 611 | 2,290 | 6,167 | 11,232 | 0 |
| ~~seed~~（已移除） | ~~2,800~~ | ~~0~~ | ~~0~~ | ~~0~~ | ~~0~~ |
| hqedit | 12 | 61 | 1,572 | 2,555 | 0 |
| ultraedit | 25 | 380 | 167 | 1,528 | 0 |

> 表里 seed 一行划掉是因为 SEED 已于 2026-08-11 从 pipeline 移除（见第 5 节）。
> 但它当时提供的是**最强的一条反证**，保留在这里作为决策依据：
> **SEED 的短指令 2,800/2,800 全部命中人物关键词，零条不命中。** 它是纯人脸编辑
> 数据集，短是因为每轮 prompt 就是一句原子操作
> （`["Add a hat.", "A man with purple lipstick.", "Make his eyebrow thick."]`），
> 任何词数下限都会把它整个砍光。

**Inter-Edit 短是另一个原因**，而且这条至今有效：它不是 multi-turn
（`interedit_parser.py:22-25` 已记录 `source_id` 与 `sample_id` 一一对应，故按
`single` 解析），而是**带 bbox + mask 的局部编辑数据集** —— 空间定位交给
`bounding_box` / `mask_file`，指令只说框里做什么（`"remove the telescope"`、
`"change the bee into a butterfly"`）。它的短指令 5,679 条不命中 / 907 条命中，
**关键词规则本来就能正确砍掉那些物体编辑**，不需要长度规则代劳。

### 结论

human-centric 关键词是主筛，长度不当筛选条件。原假设混淆了「指令短」和「不是人物编辑」
这两件事，而后者关键词已经能判。

### 同理不做全局去重

同一条指令配不同源图是合法的不同训练样本。真正的退化指令（`"remove"`、`"hat"`）
要么不命中关键词被 drop，要么本来就是有效的人物编辑。

---

## 3. 为什么中文走旁路而不是 drop

`HUMAN_RGX` 是纯英文正则。58 万条含中文的指令里，只有 **183 条**偶然命中了英文词，
其余全被判成 `no_kw`。这不是「筛选不通过」，是「规则判不了」——
拿英文正则判中文等于全判死。

中文记录（主要是 Inter-Edit，中英文混在**同一个 `instruction` 字段**里，
`ie_13846` 是中文、`ie_13847` 是英文，不存在英文字段被漏取的情况）进 `hc_bypass.jsonl`，
它们有真实源图 + 目标图，后续翻译或改写成英文比从零合成便宜得多。

本轮不补中文关键词表。

---

## 4. 三态输出的理由

上一轮只有 keep / pending / drop 三个去处，导致两类「判不了」的记录被静默丢弃：

- **三个 source_pool 数据集**（141,196 条）指令是空槽，命不中关键词，在
  `hc_drop_summary.tsv` 里以 `ffhq-makeup/bare2makeup_no_kw 18370`、`sfhq/*_no_kw`
  的形式消失了。它们是 08 的原料。
- **无输入图的记录**（约 56 万条）是 Phase 2 对 multi-turn Turn 1+ 的既定策略
  （`02_unified_parser/docs/DESIGN_DECISIONS.md`），缺的是图不是指令。

加 `hc_bypass.jsonl` 一档，明确区分「没有筛选」和「筛选不通过」。08 要补数据时
从 bypass 里构造，而不是回头重跑 Phase 2。

### drop 为什么留两个产物

`hc_drop_summary.tsv` 删掉了 —— 它的内容（count + reason）就是 `hc_stats.json` 里的
`drop_by_reason` 段，重复产出没意义。剩下的两个职责不同：

- `hc_stats.json` = **数字**
- `hc_drop_samples.jsonl` = **内容**，每个 reason 抽 200 条完整记录。规则一刀砍掉约
  260 万条，不留样本就无法验证 `HUMAN_RGX` 有没有漏词把真人脸编辑当成物体编辑丢掉。
  体积 < 1MB。

---

## 5. 数据源调整（2026-08-11）

SEED-20K / FFHQ-Makeup / FFE-Bench 三个人脸数据集已从 02 完全移除，人脸源图改用
原始 FFHQ + CelebAMask-HQ。理由见 `02_unified_parser/configs/sources_config.py` 末尾。

对本模块的影响：

- **输入变了**：02 现在按 `role` 分流成两个文件，本模块只吃
  `unified_train_dev.jsonl`（编辑对）。源图池不经过本模块。
- **原第 4 节里那两类 bypass 记录，一类没了**：source_pool 记录不再进入本模块
  （规则保留作为安全网）。剩下的 bypass 主要是「无输入图」和「中文」两类。
- 原先记录的 SEED 相关结论（短指令 2,800/2,800 全部命中人物关键词、
  SEED 缺编辑前原图导致全部 `no_src_image`）已随数据源移除而失效，但**「长度不当
  筛选条件」这个结论依然成立** —— 支撑它的还有 Inter-Edit：它短是因为带 bbox +
  mask、空间定位不写进文字，其中的物体编辑关键词规则本来就能正确砍掉。

## 6. 对账基数（历史记录）

上一轮（16:32–16:41）跑的是过期文件：`run.log` 处理了 4,721,038 条，而当时的
`wc -l unified_all.jsonl` 是 4,721,138 条 —— 少正好 100 条，且 drop 统计里没有任何
ffe-bench 条目。那 100 条 FFE-Bench 是在那次过滤跑完之后才写进文件的。

这两个数字现在都作废了：2026-08-11 移除三个数据源 + 02 按 role 分流之后，本模块的
输入变成 `unified_train_dev.jsonl`，预期约 4,579,942 条（4 个编辑对数据源）。
**对账基数以 02 重跑后 `wc -l unified_train_dev.jsonl` 的实际值为准**，
`hc_stats.json` 里的 `total_records` 应与之相等。
