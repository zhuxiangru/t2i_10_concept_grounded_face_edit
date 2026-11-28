> ImgEdit 统一入口：`bash scripts/run_imgedit.sh help`。见 [ImgEdit 流程](docs/IMGEDIT.md)。旧操作备忘不作为 ImgEdit 当前启动方式。

# Phase 04: LLM 二筛 + Taxonomy v2 回标

## 2026-10-27 ImgEdit 多轮补充

已通过原 B/04 入口完成三个多轮子集，结果写入 `outputs/imgedit/imgedit/<subset>/hc_labeled.jsonl`。每段对话保留为一条记录，`instructions` 中三轮指令及顺序保持完整。

| 子集 | B/04 输入与标注 | 人物编辑通过 | 非人物未通过 | 漏标 |
|---|---:|---:|---:|---:|
| content_memory | 10,780 | 8,737 | 2,043 | 0 |
| content_understanding | 14,317 | 8,567 | 5,750 | 0 |
| version_backtracking | 16,477 | 8,911 | 7,566 | 0 |
| **合计** | **41,574** | **26,215** | **15,359** | **0** |

模型使用项目已有 `gpt-6-luna` 配置（原 Gemini 接口返回 405），沿用原 B/04 提示词、taxonomy、校验与共享缓存；prompt 指纹 `8b980e84c32d`。批大小 20，续跑并发 40，全程前台。

按用户要求，已移除标注调用处的 `temperature=0`，当前 `gpt-6-luna` 请求不传 temperature 参数，使用接口默认值；更改前已成功的标注保留。

加上原单轮 348,651 条，ImgEdit 的 B/04 已标注总数为 **390,225**，其中人物编辑通过 **316,459**。这些为 B/04 候选，尚未表示图片已下载或通过 C/05。

本次逐条核对 B/03 与 B/04 原字段、UID、标注键及三轮数组；原有 50 个结果文件 SHA-256 未变。运行统计与核验见 `outputs/imgedit/multiturn_run_20261027.json`，前台日志见 `logs/imgedit_multiturn_20261027.log`。Reference 数据和 B/03 的 1 条 bypass 不进入本次 B/04。

以下统计为 2026-08-21 历史批次快照，不含本节新增多轮记录。

**状态**: ✅ 全部跑完（2026-08-21 按数据集分目录重跑）

交给 05/06/07 的产物是各叶子的 **`outputs/<source_name>/<source_subset>/hc_labeled.jsonl`**
（21 个叶子合计 1,180,288 条，hc=true 824,102）。

它由 03 的两路输出合并标注而成：
- `hc_pending`（1,154,633）：关键词命中 → LLM 二判
- `hc_keep`（25,655）：pico 自带 edit_type 命中人物类别

两批 schema 一致（keep 多两个 `hc_pre_*` 字段不影响去重），同一叶子的两路一起
喂给 `extract_unique.py`，产出统一结构（标注在 `label` 字段，v2 四字段齐全）。

中间产物：各叶的 `unique_instructions.jsonl`（21 叶合计 942,537 条）和
`llm_labeled.jsonl`。全局去重后的唯一指令是 895,299 条，全部 0 错误、0 schema 违规。

「人物相关」只包括 hc_labeled 里 hc=true 的那 824,102 条。03 的 `hc_bypass.jsonl`
（853,781 条）是**判不了**而非人物 —— 中文指令（关键词表是英文的）+ 无输入图，
留给 09 补数据用。

**输入**: `../03_filter_instruction_rule/outputs/**/hc_pending.jsonl` + `**/hc_keep.jsonl`

**Taxonomy 来源**: 当前使用的 taxonomy v2 从旧 14 类（agent 临时产出）→ v1（首次系统化）→ v2（修正互斥性）三轮迭代而来。完整演化路径见 [`docs/TAXONOMY_HISTORY.md`](docs/TAXONOMY_HISTORY.md)。

---

## 快速开始

```bash
cd scripts/

# 存量标注的 engine 名（复用它必须显式写，见下文「存量的局限」）
LEGACY='gemini-3.5-flash-lite + gemini-3.6-flash'

# 全量：21 个叶子一把跑完（抽唯一指令 -> 查缓存/标注 -> 摊回全量）
nohup python3 run_all_leaves.py --engine gemini-3.5-flash-lite \
    --cache-accept-engine "$LEGACY" > ../outputs/run_all_leaves.log 2>&1 &
tail -f ../outputs/run_all_leaves.log

# 先看会跑哪些叶子、各多少条，不实际调用
python3 run_all_leaves.py --dry-run

# 只跑一个数据集
python3 run_all_leaves.py --source imgedit --engine gemini-3.5-flash-lite \
    --cache-accept-engine "$LEGACY"

# 全局对账（拆开后总数才有人看）
python3 rollup_stats.py

# 按数据源分组看 taxonomy 分布
python3 stats_by_source_group.py --output ../outputs/stats_by_source.tsv
```

**叶子必须串行跑**，`run_all_leaves.py` 就是这么做的 —— 并行的话两个叶子会同时
把同一句指令送出去，跨数据集省下的调用又花回去了。

单个叶子的三步也可以手工跑（调试用），见各脚本的 docstring。输入输出路径一律
显式传，脚本不给默认值 —— 读错/写错文件的代价是几十万条白跑。

测试：`python3 -m pytest tests/ -v`（49 条 = 33 条标注流程 + 16 条缓存/去重）

---

## 跨数据集去重缓存

改成一个数据集一个目录后，去重只会在单个叶子内部发生。实测：

```
按叶子独立跑需要的调用   942,537     ← 各叶 unique_instructions 之和
全局去重后              895,299
跨数据集重复            47,238  (5.0%)   ← 同一句在多个数据集里各标一次
```

所以去重状态提到阶段级缓存 `outputs/_cache/labels.db`（SQLite，~440MB）：
跑每个叶子前先查、只把 miss 送 LLM，标完写回，下一个叶子遇到同一句直接命中。
**「新数据集接进来只标新增部分」也是同一个机制**，不需要额外做什么。

### 主键是 `(prompt_version, engine, key_sha256)`，不是只有指令哈希

标注是 `f(指令, prompt, taxonomy, 模型)` 的函数。只用指令哈希做键的话，将来改了
`src/prompt.py` 的系统提示或 `taxonomy.py` 的 enum，缓存会**照旧命中**，把旧
taxonomy 下的标注贴到新流程上 —— 不报错、条数还全对得上，只有语义悄悄错位。

- `key_sha256`：`instruction_key()` 原文的 sha256（键最长 1,882 字符、4.6% 含换行，定长好索引）
- `instruction`：**原文另存一列**，缓存要能自证、能人工核查
- `prompt_version`：`sha256(build_system_prompt())` 前 12 位，**由代码算出**，
  改了提示词或 enum 自动变，不必记得改版本号
- `engine`：模型名，不同模型的标注不互相顶替

### 存量那 895,299 条的局限（重要）

存量由 `scripts/import_legacy_cache.py` 导入，engine 标成
**`gemini-3.5-flash-lite + gemini-3.6-flash`**。因为 2026-08-17 那批实际混了两个模型
（归档 stats 记着：3.5-flash-lite 跑首轮全量，3.6-flash 只用于 non_human 重标补漏），
而 `llm_labeled.jsonl` 每行不记录模型，**逐条区分不出来**。

两个名字都写上，是为了保住「是哪两个模型混的」这个已知事实 —— 归档 stats 里本来就
写着，用 `legacy-mixed` 之类的占位词会把它亲手扔掉，那比不严谨更糟。

它的 `prompt_version` 是用**今天的代码事后补记**的。这只能证明它与*今天的*
prompt/taxonomy 一致，**不能证明 2026-08-17 跑的时候用的就是这份**。历史指纹没存，
这个不确定性花钱也消除不掉 —— 抽样重调 LLM 比对是无效验证：`temperature=0` 也不
保证逐字复现（20 条批处理、浮点累加顺序、服务端漂移都会让输出变），不一致既可能是
prompt 变了也可能只是 LLM 抖动，两者分不开。接受它、圈在存量里，从今往后每批都有
真指纹。

要复用存量必须**显式**写 `--cache-accept-engine "gemini-3.5-flash-lite + gemini-3.6-flash"`，
不设默认值 —— 设了默认就等于偷偷放宽 engine 隔离，以后没人会注意到自己在复用一批
来路不同的标注。

---

## 为什么要去重

LLM 判断只依赖**指令文本**，与图片无关 —— 同一段文本只需判一次，结果再映射回所有
用到它的记录。

```
03 的 keep + pending   1,180,288
全局去重后唯一指令        895,299   (75.9%)
省下的调用               284,989   (24.1%)
```

`apply_labels.py` 复用 `extract_unique.py` 的 `instruction_key()` 重新算键做 join，
两边同一个函数，避免口径漂移。**这个口径不要动** —— 缓存的 `key_sha256` 也是算它的
哈希，改了就是全库失效。

### 唯一指令的来源字段记全部，不是只记第一个

旧版 `extract_unique.py` 用 `setdefault` 只留第一个碰到的 `source_subset`，实测
**47,188 条（5.3%）**指令的多来源信息被静默丢弃，`source_name` 更是完全没记 ——
"remove the shadow of the person" 同时出现在 hqedit/edit、hqedit/generate、
interedit/local、interedit/remove 四个子集里，统计时被整条算给其中一个。
现在 `sources` 是列表。

因此 `stats_by_source_group.py` 改为按 **`hc_labeled.jsonl`** 统计而非
`llm_labeled.jsonl`：摊回全量后每条记录自带 `source_name` / `source_subset`，
归属才是准的。

## 为什么要批处理

系统 prompt **4,002 tokens**，而平均一条指令只有 **32 tokens** —— 单条调用时 99.2%
的输入都花在重复发送同一段 prompt 上。20 条一批把这个开销摊薄 20 倍。

批处理引入的唯一新风险是**批内错位**，三层防护：

1. prompt 要求每个对象回传 `index`
2. `src/validators.py` 核对：条数相符、index 无重复无缺失、乱序则排回去
3. 校验失败 → 拆半重试 → 直至单条。降级次数记进 stats

---

## Taxonomy v2

完整体系与改动理由见 **[docs/TAXONOMY_V2.md](docs/TAXONOMY_V2.md)**。一句话：
项目里原有两套 taxonomy 结构上都不成立（旧 14 类的两个「正交轴」实为父子层；
TAXONOMY_v1 的 l1 混了六种划分标准导致互斥性崩），v2 把主轴统一成
「编辑作用在什么对象上」，其余拆成独立的正交字段。

**输出结构**：

```jsonc
{
  "is_human_centric": true,
  "person_count": "single",          // 替代 v1 的「多人」l1
  "edits": [                         // 多标签：一条指令含几个编辑就出几个
    {"part": "face", "aspect": "makeup", "operation": "add", "scope": "local"},
    {"part": "hair", "aspect": "head_hair", "operation": "restyle", "scope": "local"}
  ],
  "reject_reason": null
}
```

enum 的**单一真源**是 `src/taxonomy.py` —— prompt 里的清单由它渲染，校验也由它做，
不存在两处定义漂移。

---

## 输出

产出按数据集分目录：`outputs/<source_name>/<source_subset>/`，两段都是记录里的
**字段原值**，与 02/03 完全一致 —— 路径和字段一对一可逆。subset 含 `/` 时深度不齐
（`ultraedit/` 两层、`hqedit/edit/` 三层），**下游 glob 一律用 `**` 配文件名**。

| 文件 | 说明 |
|---|---|
| `<叶子>/unique_instructions.jsonl` | 该叶子的唯一指令（21 叶合计 942,537）|
| `<叶子>/llm_labeled.jsonl` | 唯一指令的标注（中间产物）|
| `<叶子>/hc_labeled.jsonl` | 该叶子的原始记录 + 标注，**交给下游** |
| `<叶子>/hc_labeled.jsonl.stats.json` | 该叶子的记录数 / 有标注 / 缺标注 / hc 占比 / part 分布 |
| `_cache/labels.db` | 跨数据集共享的标注缓存（~440MB，不按叶子分片）|
| `stats_by_source.tsv` | 按数据源分组的 taxonomy 分布总表 |

`scripts/rollup_stats.py` 汇总各叶 stats 并与 03 的 keep+pending 对账，
对不上或有 `llm_label_missing` 就非零退出。

**2026-08-21 全量结果**：21 个叶子，1,180,288 条记录，100% 有标注，
0 条缺标注，hc=true 824,102。与旧单文件产出**逐 uid 比对 label 完全一致**
（0 处不一致）。旧产出留在 `_archive_output_legacy_single_file/`（3.7G）：
已逐字段验证 —— 行数、uid 集合、label、其余字段全部一致。其中
`sampled_5k_per_part.jsonl`（30,000 条人工核查抽样）的 uid 全部仍在新产出里，
但「抽中了哪 30,000 条」这个选择本身没有别处记录，**要删的话先确认它没用了**。

标注统一写在 **`label`** 字段，下游读 `rec["label"]`。中间产物
`llm_labeled.jsonl` 里命中缓存的行带 `_cached: true`，便于区分本轮新标的和复用的；
`apply_labels.py` 只把 `label` 贴回原记录，**`_cached` 不进最终产物** ——
下游拿到的记录与「从头标一遍」逐字段一致，不因走没走缓存而不同。

uid 全局唯一。原先 imgedit 有 77 组冲突（同一张源图配多条不同指令，`imgedit_parser.py`
生成 uid 时没传 `version` 全落成 `_v0`），已在 02 修复并重跑。

断点续跑：重跑同一条命令，已标注好的指令自动跳过；带 `_error` 的不算完成，会重试。
启动时 `compact_output_file()` 会原子地清理错误行和重复行。这是**叶内**断点续跑，
跨叶子的复用靠缓存。

---

## 踩过的坑

**不要传 `response_format={"type": "json_object"}`。** 那个模式要求顶层是对象，而这里
要的是数组 —— 实测 gpt-5.4 会把整个数组**塌成第一个对象**，校验必然失败并一路降级到
单条。去掉后正常返回数组。`tests/test_llm_filter.py` 里有对应的回归断言。

**校验层是必需的，不是锦上添花。** 既有的 620K 历史回标出现了 23 个 l1 值（定义 11 个）
和 35 个 operation 值（定义 9 个），就是因为当时没把输出约束到 enum。本模块把校验挂在
`call_llm_refine` 的 `post_verification_func` 上，越界值直接打回重试 —— 验证轮里
gpt-5.4 确实产出过 `part='object'`、`aspect='coat'` 这类值，都被拦下了。

**规则预标注判不了「对象是不是人」，必须走 LLM。** 第 0 步把 03 的两路输出合并后统一标注，
避免了旧方案（`hc_keep` 只做 `map_legacy()` 查表转换）的两个问题：

1. 旧 14 类只能查表得到 part/aspect，operation / scope / person_count 全缺，
   与主流程产物不同构，按 operation 做统计时这批参与不了
2. pico 的 `edit_type`（如 `pose_gesture`）只描述做了什么编辑，不判断对象是谁 ——
   人偶摆姿势也被归进人物类。LLM 实测只认同 92.5%，1,516 条其实是人偶 / 玩偶 / 街景 / 汽车

这正是 prompt 里那条 CRITICAL 规则针对的情况（body-part words do NOT imply a person）。

**关键字段取不到值时必须立即报 KeyError，别用 `.get()` 或默认值掩盖。** 用 `rec["label"]`
而非 `rec.get("label") or {}`。字段不存在说明上下游不匹配，应该第一时间暴露、立即修，
而不是静默跳过让 80 万条数据消失、问题隐藏到看输出量时才发现。

**api_key 必须按模型确定性解析，不能在多个 key 之间随机挑。** key 是按模型分组的
（见 `src/llm_client/model_registry.py`），随机挑会把模型分到不属于它分组的 key，
服务端返回 503「无可用渠道」—— 长得跟服务端抖动一样，但重试永远好不了。
`resolve_endpoint()` 做确定性映射，未注册的模型直接报错，绝不猜。

---

## 架构

```
scripts/run_llm_filter.py     CLI：断点续跑 / 过滤器 / 统计
  └─ src/runner.py            批处理 / 并发 / 降级重试
       ├─ src/llm_client/     API 调用：确定性 endpoint 解析 + 网络重试 + 解析重试
       ├─ src/prompt.py       批 prompt（清单由 taxonomy.py 渲染）
       └─ src/validators.py   index 对齐 + enum 校验，挂在 post_verification_func 上
            └─ src/taxonomy.py   enum 单一真源 + 旧 14 类映射表
```

---

## 备用数据源：hc_bypass（853,781 条）

**数据不够时从这里补。** 03 的 `hc_bypass.jsonl` 没进 04，因为规则层**判不了**，
不是判成了「非人物」—— 里面的人物比例未知，需要补判后才知道能捞回多少。

路径：`../03_filter_instruction_rule/outputs/hc_bypass.jsonl`（1.3G，853,781 条，占 02 全量 19.9%）

两个桶来源单一、界限干净，各自的补救方式不同：

| hc_reason | 条数 | 几乎全部来自 | 为什么判不了 | 怎么捞回来 |
|---|---:|---|---|---|
| `cjk_not_filterable` | 624,424 | interedit/*（local 247K、remove 184K、add 157K、texture 36K） | 指令是中文，03 的关键词表是英文的 | **成本最低**：指令文本齐全，直接送 04 的 LLM 二筛即可，prompt 本身不挑语种。或先翻译再走英文关键词表 |
| `no_src_image` | 229,357 | pico/multi-turn（229,357 / 229,379） | 记录没有输入图引用 | **要补图**：得先把 multi-turn 的前序轮次图片补齐或重建链路，才谈得上判 |

优先级：**先捞 CJK 那 62 万条**。它只差一次 LLM 调用，走的是已经跑通的 04 流程，
不需要动图片。no_src_image 那批依赖 08 补数据，成本高得多。

复用现有流程即可，输入换成各叶的 hc_bypass：

```bash
cd scripts/
# 逐叶跑，输出根目录换掉，别覆盖主线产物
python3 run_all_leaves.py --out-root ../outputs_bypass \
    --engine gemini-3.5-flash-lite --cache-accept-engine "gemini-3.5-flash-lite + gemini-3.6-flash"
# （run_all_leaves.py 默认吃 hc_pending + hc_keep；跑 bypass 要改 SOURCE_ROUTES
#   或手工逐叶调用三个脚本，见各自 docstring）
```

**缓存让这件事天然只标新增部分**：实测 hc_bypass 的 853,781 条含 356,181 个唯一指令，
其中只有 **491 个**已在缓存里，**355,690 个**是新的。所以这批基本等于全量新标注，
成本要按 35.6 万次调用估，不能按「反正有缓存」乐观估。

⚠ 跑之前先小批验证：关键词表是英文的，但 **LLM prompt 没有语种假设**，
中文指令的标注质量需要先用 1,000 条验证轮确认，再决定要不要全量。
验证轮记得加 `--no-cache-write`，免得把对拍结果污染进库。

---

## 待办（2026-08-22 记，未做）

### 1. CJK bypass 补标（决定：**先不跑**，别忘了它）

只跑 **interedit 的中文那批**（有原图有指令）。pico 的 `no_src_image` 不跑 —— 那批
要先补图，依赖 08。

实测口径（全部从数据统计）：

| 项 | 数 |
|---|---:|
| 目标记录（interedit add/local/remove/texture，`hc_reason=cjk_not_filterable`） | 624,074 |
| 去重后唯一指令 | 163,000（3.8× 去重，`移除` 一句就占 109,849 条记录）|
| 其中已在缓存里 | **0** —— 全是新标注，成本按 16.3 万次估 |
| 批大小 20 → API 调用 | ~8,150 |
| 并发 32 预计耗时 | ~0.8h |

做法（比在 04 里写过滤逻辑干净）：

1. 改 `03/src/filters.py:154`，CJK 分支从 BYPASS 改成 **PENDING**
2. 重跑 03 全量（~10 分钟）—— pending 从 115 万涨到约 178 万，四路文件齐全
3. 重跑 04 —— 缓存自动跳过已标的 895,299 条，**只有新增的 16.3 万条中文送 LLM**，
   中断了原地续跑也不会重复花钱

⚠ 上全量前先跑 200 条中文验证轮，带 `--no-cache-write`，免得把对拍结果污染进库。
关键词表是英文的，但 LLM prompt 没有语种假设 —— 质量要先看过。

### 2. `--drop-full`：drop 路也落全量

现在 drop 只留统计 + 每叶每 reason 200 条抽样。需求是**每个子数据集四种去向都有
对应文件**（标完的 / 暂不标的 / 判成 drop 的）。全量落盘约 **3.0 GB**（盘上还有 714G，
放得下）。加一个 `--drop-full` 开关，默认仍只抽样。

### 3. `rule_verdicts` 表：规则判定也进缓存

规则判定与模型无关，塞进 `labels` 表就得编一个假的 engine 值。单开一张表，
主键 `(rules_version, key_sha256)`，`rules_version` 同样由代码算（哈希
`filters.py` 的 `HUMAN_RGX` + `PICO_KEEP/DROP/NEUTRAL`）。这样 03 重跑时
判过的指令直接查表。

---

## 下一步

`hc_labeled.jsonl` → 05 / 06 / 07。统一产物，直接用。

数据不足时 → 见上一节「备用数据源：hc_bypass」。
