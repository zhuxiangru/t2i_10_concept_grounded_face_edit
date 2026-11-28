> ImgEdit 统一入口：`bash scripts/run_imgedit.sh help`。见 [ImgEdit 流程](docs/IMGEDIT.md)。旧操作备忘不作为 ImgEdit 当前启动方式。

# Phase 03: Rule Filter（human-centric 规则过滤）

**状态**: ✅ 已跑全量（2026-08-21，按数据集分目录）

**输入**: `../../A_ingest_and_format/02_unified_parser/outputs/**/unified_train_dev.jsonl`

02 自 2026-08-21 起改成「一个数据集一个目录」，两种 role 用**文件名**区分。
本模块只吃编辑对那份，glob `**/unified_train_dev.jsonl` 就精确拿到，
**不必维护「哪些是源图池」的排除名单**。源图池（`unified_source_pool.jsonl`：
SFHQ-T2I / FFHQ / CelebAMask-HQ，7 个叶子）没有指令可筛，不经过本模块，
直接归 `09_synthesize_instruction`。

---

## 快速开始

```bash
cd scripts/

# 冒烟：只跑一个叶子的前 500 条
python3 run_rule_filter.py --source imgedit/imgedit/style_transfer \
    --limit 500 --out-dir /tmp/smoke

# 全量（21 个叶子，约 10 分钟）
nohup python3 run_rule_filter.py > ../outputs/filter_run.log 2>&1 &
tail -f ../outputs/filter_run.log

# 单个数据集重跑（只截自己那几个文件，不动别人的）
python3 run_rule_filter.py --source pico-banana-400k

# 全局对账（拆开后总数才有人看）
python3 rollup_stats.py
```

测试：`python3 -m pytest tests/ -v`（34 条 = 19 条判定逻辑 + 15 条 CLI/分片）

---

## 处理范围

02 分流后进入本模块的 4 个数据源、21 个叶子（**数字都是从产出统计的**）：

| 数据源 | 叶子数 | 记录数 |
|---|---:|---:|
| gpt-image-edit-1.5m | 6 | 1,553,575 |
| inter-edit-train | 4 | 1,099,964 |
| imgedit | 8 | 940,351 |
| pico-banana-400k | 3 | 698,060 |
| **合计** | **21** | **4,291,950** |

---

## 三态判定

判定分三态，对应三个去处。关键区别是 **「没有筛选」≠「筛选不通过」** ——
规则判不了的记录留着，08 补数据时从里面构造。

```
                    ┌─ 无输入图（src_image_ref = None）
   没有筛选 bypass ──┼─ 含中文（英文正则判不了）
                    └─ 指令为空
                       （source_pool 也在这一档，但 02 分流后基本不会出现，
                         规则保留作为安全网）

   筛选通过 ────────┬─ keep     命中 PICO_KEEP，带预标注类别
                    └─ pending  命中人物关键词，待 04 LLM 二判

   筛选不通过 drop ──── 不命中人物关键词 / 命中 PICO_DROP
```

判定顺序（短路，顺序即优先级）见 `src/filters.py` 的 `classify()`：

1. `role == "source_pool"` → bypass `source_pool_empty_instruction`（安全网）
2. `src_image_ref` 为空 → bypass `no_src_image`
3. 指令全为空 → bypass `empty_instruction`
4. 任一指令含中日韩汉字 → bypass `cjk_not_filterable`
5. `source_subset` 以 `pico/` 开头且有 `source_edit_type`：
   - 命中 `PICO_KEEP`（14 类）→ **keep** + 预填 `hc_pre_category` / `hc_pre_operation_type`
   - 命中 `PICO_DROP`（15 类）→ drop
   - `PICO_NEUTRAL` 或未知类型 → 退回关键词判断
6. 其余：`HUMAN_RGX` 关键词，任一指令命中即 pending，否则 drop

### 主筛是关键词，长度不参与判定

实测推翻了「短指令 = 低质量」的假设：Inter-Edit 短是因为它带 bbox + mask、
空间定位不写进文字（`"remove the telescope"`），其中的物体编辑关键词规则本来就能
正确砍掉，不需要长度规则代劳。详见 `docs/DESIGN_DECISIONS.md`。

同理不做全局去重 —— 同一条指令配不同源图是合法的不同样本。

---

## 输出

产出按数据集分目录：`outputs/<source_name>/<source_subset>/`，两段都是记录里的
**字段原值**，不做任何加工 —— 路径和字段一对一可逆。代价是
`pico-banana-400k/pico/sft` 这类前缀重复一次，认了。subset 含 `/` 时自然成为多层
目录，所以各数据集深度不齐（`ultraedit/` 两层、`hqedit/edit/` 三层）。
**下游 glob 一律用 `**` 配文件名，不要按固定层数写。**

| 文件 | 三态 | 说明 |
|---|---|---|
| `hc_keep.jsonl` | 通过 | + `hc_pre_category` / `hc_pre_operation_type` 预标注 |
| `hc_pending.jsonl` | 通过 | 待 04 LLM 二判 |
| `hc_bypass.jsonl` | **没有筛选** | 无输入图 / 中文 / 空指令，`hc_reason` 区分 |
| `hc_drop_samples.jsonl` | 不通过 | 每叶每个 reason 抽 200 条，供人工核查误杀 |
| `hc_stats.json` | — | 该叶子的四路全量计数 + 各类分解 |

drop 只留统计 + 抽样，不落全量（226 万条落盘没意义）。抽样是为了能验证
`HUMAN_RGX` 有没有漏词把真人脸编辑当成物体编辑丢掉。**抽样限额按叶子计** ——
共用全局限额会让小数据集一条样本都抽不到。

每条输出记录都加 `hc_verdict` / `hc_reason`；keep/pending 额外保留旧字段名
`hc_pre_reason`（04 已按这个名字对接）。

### 全量结果（2026-08-21）

| 路 | 条数 | 占比 |
|---|---:|---:|
| drop | 2,257,881 | 52.6% |
| pending | 1,154,633 | 26.9% |
| bypass | 853,781 | 19.9% |
| keep | 25,655 | 0.6% |
| **合计** | **4,291,950** | 对上 02 的编辑对总数 |

`scripts/rollup_stats.py` 汇总 21 份 `hc_stats.json` 并逐叶与 02 的 `stats.json`
对账，对不上就非零退出。

### 存量等价性

本次是**重跑**而非切分（A 组 01/02 用的是切分）。理由：03 全量重跑只要约 10 分钟
（实测 8,293 rec/s），而 drop 路只留了统计和抽样，`drop_by_reason` 的键是
`omniedit/original_no_kw`（不含 source_name）和 `pico_drop:Zoom in`（完全不含
subset）—— **切分无法还原每个叶子的 drop 数**，全局对账链会断在 drop 上。

重跑结果与旧单文件产出**逐 uid 完全一致**（keep 25,655 / pending 1,154,633 /
bypass 853,781 三路的 uid 集合完全相同）。旧产出留在
`_archive_output_legacy_single_file/`（2.8G）。已逐字段验证与新产出完全一致
（三路的 uid 集合相同、整条记录 md5 相同），确认下游无误后可删。

---

## 架构

```
scripts/run_rule_filter.py   CLI：glob 输入 / 分流 / 每叶统计
  ├─ src/sharded_writer.py   按 (source_name, source_subset) 分发四路产出
  └─ src/filters.py          HUMAN_RGX + PICO_KEEP/DROP/NEUTRAL + classify()
       └─ src/schema_adapter.py   Schema v3 字段读取的唯一入口
scripts/rollup_stats.py      汇总各叶 hc_stats.json，全局对账
```

**代码只有一份，按数据集参数化（`--source` / `--out-dir`），不按数据集切目录。**
`src/sharded_writer.py` 直接照搬 02 的 `dispatcher.py`，只把「两个 role」换成
「四条路」，落盘规则完全一致。

`schema_adapter` 单独成层是有原因的：上一轮的 bug 就是字段读取散在 CLI 脚本里，
`get_edit_type()` 读错位置导致 14 类 pico 预标注全程未命中、`hc_keep.jsonl` 产出 0 条。
`tests/test_rule_filter.py` 里有三条断言专门锁这个位置。

`tests/test_cli_sharding.py` 补的是 CLI 层 —— 2026-08-21 之前这一层零覆盖，
所以 `DEFAULT_INPUT` 指向一个不存在的文件、且四个输出句柄先于输入打开
（无参跑一次会先把 2.9G 现有产出截成 0 再报错），19 个测试全绿。现在有两个守卫：
输入 glob 空了必须**非零退出**，报错前不许动已有产出。

---

## 待办（2026-08-22 记，未做）

两件事要动本模块，详细口径和实测数字写在
[`../04_filter_instruction_llm/README.md`](../04_filter_instruction_llm/README.md) 的「待办」节：

1. **CJK 改判 pending** —— `src/filters.py:154` 的中日韩分支从 bypass 改成 pending，
   重跑本模块（~10 分钟），让 interedit 那 62.4 万条中文进 04 补标。**决定先不跑。**
2. **`--drop-full`** —— drop 路也落全量（约 3.0 GB），让每个子数据集四种去向都有文件。
3. **`rule_verdicts` 缓存表** —— 规则判定按 `(rules_version, key_sha256)` 存 SQLite，
   重跑时查表。与 04 的 `labels` 表分开：规则判定与模型无关，混在一起得编假 engine 值。

---

## 下一步

Phase 03 → Phase 04（LLM Filter），输入各叶的 `hc_pending.jsonl` + `hc_keep.jsonl`。
`hc_bypass.jsonl` 和 02 的 `unified_source_pool.jsonl` 交给 Phase 09。
