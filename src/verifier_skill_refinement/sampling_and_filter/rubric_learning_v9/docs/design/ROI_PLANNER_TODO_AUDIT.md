# ROI Planner 重构：独立审计与反提案

> **这份文件是审计意见，不是对 `ROI_PLANNER_TODO.md` 的修改。**
> 原文档 `docs/design/ROI_PLANNER_TODO.md`（385 行，md5 `a0f51db2…`）保持原样，
> 本文件是它的一份平行提案，供与作者讨论后在原文档内取舍。
>
> 审计时间：2026-09-20。审计范围：只读代码与已有产物，未修改任何运行代码，未调用 MLLM。
> 证据文件：`/tmp/one_case_v2.json`（`pico_sft_229964_v0::gen1`，op `face_edit`）。

---

## 0. 对原文档的整体评价

原文档的方向是对的，而且 12 条已达成决定我全部同意，没有一条需要推翻。
以下三件事尤其正确，本文件不再重复论证：

1. 先出 atomic checks 再规划 ROI；
2. Planner 只回答"在哪看"，不回答"发生了什么"；
3. Judge 不接收 `hypothesis` / `_alt_hypotheses`。

本文件的增量在四类：

- **A 类**：原文档未覆盖、但会让重构落空的代码事实（死代码、字段契约、坐标空间）；
- **B 类**：原文档列为"开放问题"或模糊表述，但可以直接定下来的（bbox schema、粒度规则）；
- **C 类**：原文档的复杂度可以削减的（entity 表、多采样）；
- **D 类**：原文档 §9 TODO 里，基于失效架构安排的条目。

每条都标了 `[同意原文]` / `[建议修订]` / `[需你决定]`，方便逐条回复。

---

## 1. 故障根因：原文档的诊断对，但燃料不止一种

原文档 §1 的因果链我复核过，成立。补充三点原文档没写的：

### 1.1 「右移」在数值上不成立，来源是坐标空间混用

`tool_results.rois` 里的框是**各自图片的原始像素**，不是归一化坐标。

| | 原始像素 | 归一化到 0-1000 后的中心 |
|---|---|---|
| src face（1024²，`roi_target_face_src`） | `[515, 296, 574, 373]` | `(531, 326)` |
| tgt face（1254²，`roi_target_face_tgt`） | `[631, 362, 703, 446]` | `(532, 322)` |

归一化后中心差 **1/1000**。人物没有右移。幻觉的产生机制是：Detector 和 Judge 都在拿两张不同分辨率（1024 vs 1254）图的原始像素做比较。

顺带两处：

- 头部实际是**变小**约 9%（bbox 高 77→84，但画布 1024→1254），不是"放大"；
- `roi_changed_region` 返回 `[0, 647, 683, 1254]`，变化集中在下半部分，与头部无关。

**这件事的意义**：删掉 `hypothesis` 是必要的，但不充分。只要 ROI 坐标空间没有显式契约，同类幻觉会在别处重现。建议在规划 schema 里加一个字段：

```json
"coordinate_space": {"units": "normalized_1000", "relative_to": "src"}
```

理由：src/tgt 像素尺寸不同是本数据集的常态，而 `crop_by_bbox_1000` 归一化后裁同一 bbox 恰好是对的 —— 但前提是输入的 bbox 真的归一化了。`tool_results.rois` 那个坑必须先堵上：要么改成归一化，要么显式标 `"space": "pixels:1024x1024"`。

### 1.2 第二条污染通道是 atomic check 本身

`ac_non_target_preservation` 原文（`/tmp/one_case_v2.json` → `atomic_check_results[5]`）：

> "Are the man's pose, body, clothing, accessories, landscape, and overall composition unchanged outside the facial expression edit?"

一句话六个主体。这句话原文打进 Judge prompt（`src/atomic_checks/manager.py:421-427`），输出是：

> 目标图中男子整体明显变大并向右移动，身体、服装、姿势和鞋子位置均发生变化

也就是说，**即使 hypothesis 被彻底移除**，一个跨六个区域的 check 配上任何 ROI，都会诱导 Judge 做全局断言。原文档 §9 P1 提到了"拆解 broad checks"，但没把它和故障链并列 —— 建议并列，因为它是必要条件之一。

### 1.3 `_build_hypothesis` 的措辞是危险的，虽然当前是死代码

`src/orchestrator/judge_one.py:99-103`：

```
[Other detector hypotheses for this same region — verify EACH independently,
 any one being true means a change occurred]
```

这是显式的非中立指令（"任一条为真即代表发生了变化"）。当前无人 import 它（`rg` 确认），但重构过程中不能以任何形式把它带回来。原文档 §2 的决定 7 已覆盖其精神，建议在 TODO 里点名这个函数，防止"复用"。

---

## 2. A 类：原文档未覆盖的代码事实

### A1. `refine_roi_pairwise` 100% 失效，且静默 `[建议修订 §9]`

`src/tools/roi_detection/refine_roi_pairwise.py:330-331` 要求 `roi['src_bbox']` / `roi['tgt_bbox']`，Detector 只给 `bbox`。

`/tmp/one_case_v2.json` → `tool_results.roi_refined` 下 **20 条全部**是：

```json
{"status": "error", "reason": "'src_bbox'", "method": "fallback_to_original", "confidence": 0.0}
```

`judge_one.py:487-490` 只会打印 `0/20 ROIs refined with high confidence`，异常在 `refine_roi_pairwise` 内部被 `except` 吞掉，没有任何告警。且**没有任何模块读取 `roi_refined`**（只有 `tests/test_single_case.py:121` 打印个数）。

原文档 §2 决定 12 说"现有辅助工具不属于重构范围"，我同意；但 `refine_roi_pairwise` 不是辅助可视化工具，它是几何对齐组件。建议明确它的归属：

- 如果新方案需要 src/tgt 框对应（原文档 §3 的开放问题），**它是可复用的算法**（全局对齐 + 模板匹配 + 置信度三条路径都写好了），修契约比重写便宜；
- 如果新方案用别的方式解决对应，**应该在 TODO 里写明删除**，而不是留着（它现在每次运行都产生 20 条假 error 记录）。

无论选哪条，都不应该让它保持"在跑、全错、无人读"的状态。

### A2. `classify_roi` 从未被导入 `[建议修订 §9 P1]`

`src/orchestrator/judge_one.py:317` 调用 `classify_roi(...)`，但第 32 行只 import 了 `classify_rois_batch`。

后果链：`classify_rois_batch` 返回 `None`（这是它文档化的失败模式，`src/tools/mkf_classifier.py:312-319`）→ 走 fallback 逐 ROI 分支 → 每 worker 抛 `NameError` → 被 `judge_one.py:354` 捕获 → **每个 ROI 被静默标成 `P`**。

`mkf_classifier.py:228-232` 注释里承诺的"不猜标签，退回逐 ROI 调用"没有发生。

### A3. 报告生成器依赖的字段主流程从未写过 `[建议修订 §9 P5]`

`scripts/generate_annotation_report.py`：

- `:188-203` 读 `tool_results['roi_detection']['src_rois']` —— 主流程写的是 `tool_results['rois']`，该 key 不存在；
- `:897, :907` 用 `roi.get('roi_id') in relevant_rois` 过滤 —— `relevant_rois` 是 dict 列表，且里面**没有** `roi_id`（`manager.py:634-638` 只给 `bbox/label/dp_category`）。

结论：「相关 ROI」面板**永远渲染不出来**。原文档 §9 P5 说"更新报告"，建议具体到这两处，否则会以为只是渲染样式问题。

顺带一个数据质量发现：`manager.py:633` 的匹配谓词是

```python
if any(kw in roi_label or kw in description for kw in keywords):
```

第二个析取项对任何包含该关键词的 check 恒为真。实测：前 6 个 check 各挂 **20 个** ROI，第 7 个挂 **0 个**。这个字段是纯噪声，重构时**建议删除而不是修复** —— 新方案里"哪个 ROI 回答了哪个 check"是精确的 `roi_id` 映射，关键词匹配没有剩余职责。

### A4. 死代码清单：TODO 不能建立在这些之上 `[建议修订 §9]`

`rg` 逐个核实：

| 模块 | 状态 | 证据 |
|---|---|---|
| `src/orchestrator/roi_judge_worker.py` | **无法 import** | `ModuleNotFoundError: No module named 'src.tools.judge_crop'`（该文件 `:12`） |
| `src/orchestrator/phases/*` | 不在主路径 | 只有 `deprecated/judge_one_refactored.py` 引用 `phases`；`phase_2_classify.py:35` import 的是 **MPF** classifier，不是主路径的 MKF |
| `src/orchestrator/deprecated/judge_one_refactored.py` | 无 import 方 | `rg` |
| `src/tools/mkf_router.py`、`mpf_router.py` | 仅被上面两个引用 | `rg` |
| `src/tools/roi_relocate.py` | 已注释为惰性 | `judge_one.py:281-284` |
| `candidate_selector.py`、`roi_success_criteria.py`、`change_type_classifier.py`、`mllm_crop_judge.py` | 无 import 方 | `rg` |
| `src/sop/atomic_check_determination.md`、`atomic_check_judging.md` | **无代码加载** | 只有 `roi_detector.md` 被读（`mllm_roi_detect.py:142`）；生效的 check prompt 内联在 `manager.py` |

最后一条值得单独说：原文档 §9 P2 计划新增 `src/sop/roi_planner.md`。但现状是 `src/sop/` 下三个 md 里**只有一个**真的被加载。建议顺手决定这两个孤儿 md 的去留，否则新加的 `roi_planner.md` 会变成第四个"看起来是配置、实际没人读"的文件。

（`src/tools/task_context_registry.py` 是活的，`judge_one.py:34` 和 `mllm_roi_detect.py:18` 都在用，别当死代码删。）

### A5. 成本模型缺失 `[建议修订 §9 P0/P2]`

今天是一个 case：**1 次 Judge 调用 + 9 张图**（`manager.py:470-518`）。
改成 per-bundle 后是 `N × (2 全图 + 2 crop + 1 annotation + k 辅助图)`。

按观测到的 N=20 估算，上限约 **200 张图/例**。

原文档只在 §6 validator 里写了"cap the total ROI count"，没有数字；现存上限是 `roi_validator.py:82` 的 30，而 SOP 自己说"通常 3-10"。建议在 P0 里把 `MAX_ROI_BUNDLES` 定成一个具体数字，并且明确：

- 全图辅助图是否每个 bundle 都重发（见 §4.3）；
- 单次请求的图片数上限。

### A6. 对齐失败是静默的 `[建议修订 §7]`

`/tmp/one_case_v2.json` → `tool_results.alignment.best_method` 是 `None`，`signals.similarity_ssim` 是 `{"status": "error", "reason": "Input images must have the same dimensions."}`。

也就是说 Judge 看到的是**未对齐**的原图对，而且 prompt 里没有任何"对齐失败"的提示。这属于既有问题，不是重构引入的，但 per-ROI 判断会放大它（每个 crop 对都建立在未对齐的假设上）。建议在 §7 的输入契约里补一句：对齐失败时必须显式告知 Judge，而不是当作没发生。

---

## 3. B 类：原文档的开放问题，建议直接定

### 3.1 bbox schema：建议「Planner 只出 src 框，tgt 框用 Python 确定性地解」 `[建议修订 §3 开放问题]`

原文档把它列为必须实施的决策但没给结论。我的建议和理由：

| 场景 | Planner 输出 | 目标框如何得到 |
|---|---|---|
| 普通属性编辑（表情、肤色、颜色） | `src` 框 | `tgt = src`（归一化后同址），`crop_pair_by_bbox_1000`（`cv2_crop.py:92-105`）已实现且正确 |
| 对象移动 | `src` 框 + `anchor: "reproject"` | Python 解：复用 `refine_roi_pairwise` 的全局对齐变换 / 模板匹配两条路径，输出 `{tgt_bbox, method, confidence}`；置信度不足则退回 `same` 并在 bundle 上标 `_geometry_fallback: true` |
| 对象新增 | `tgt` 框 + `anchor: "tgt_only"`（`src: null`） | Planner 显式给（只有它知道新增物在哪）；证据侧只发 tgt crop + 全图 |
| 对象删除 | `src` 框 | 发 src crop + 全图 tgt，问题本身描述"是否仍存在" |
| src/tgt 区域不同 | `anchor: "reproject"` | 同"对象移动" |
| full-frame / global | `[0,0,1000,1000]` | `region: "global"` |

**理由**：让 MLLM 直接输出 `src_bbox` + `tgt_bbox` 对，等于让它做它看不见的坐标对应 —— 这正是本次故障的形态（§1.1）。确定性解析可验证，MLLM 解析不可验证。

同时建议把 `dp_category` 从 `refine_roi_pairwise` 的接口里去掉（`get_confidence_threshold(method, dp_category)`，`:131`），因为 `dp_category` 整体在设计里消失了。

### 3.2 粒度规则：建议落到「源图像素」并给出可验证阈值 `[建议修订 §5]`

原文档 §5 Step 3 说"Estimate inspectability"，考虑"source pixel size, clarity, occlusion, irrelevant area"，但没有可执行定义。建议：

1. **量纲是源图像素，不是显示尺寸。** 客户端不做缩放（`llm_client.encode_image`，`llm_client.py:95-97` 直接 base64 原文件），但 Judge 侧模型会自行降采样。所以有意义的量是 crop 在源图上的像素尺度：

   ```
   short_px = min(w_ratio, h_ratio) / 1000 * min(IMG_W, IMG_H)
   ```

2. **小脸不许拆。** 本次案例源图 1024²，脸部 58×75 归一化 ≈ **59×77 px**。拆成眼/嘴会得到 ~25×15 px 的 crop：源像素**更少**、信息量更低，还多两次调用。可机械验证的规则：*若拆出的任一子区域 `short_px` 低于阈值，则禁止拆分*。建议阈值 160px（可调），但——

3. **阈值只用于"是否允许拆分"，不用于"是否可判"。** 小脸就在整脸 bundle 上判，并在 prompt 里告诉 Judge 该区域很小。把阈值变成准入闸门，等于用"脸太小"拒绝 case，那是数据集层面的决定，不是 ROI 规划的决定。

4. **防大框。** `crop_by_bbox_1000` 的默认 `pad_ratio=0.30`（`cv2_crop.py:29`），一个占画面 20% 的框 padding 后约 40%。建议 validator 计算 padding 后的面积比，**超过 0.60 就拒绝**。这是挡住"Planner 用近全图框糊弄难 check"的机械手段。

5. **遮挡**建议只表达为框的效果（用并集框 / 用 `tgt_only`），不要引入遮挡评分；**模糊**从 Planner 职责里删掉 —— 它不属于"在哪里看"。

6. **建议补一个明确的逃生口**：如果确实没有合适区域，允许一个 `region: "global"` 的全框 bundle 承载该 check，并打 `_planner_note` 说明原因，validator 限制数量（建议 ≤2）。这样"Planner 找不到位置"是可见的，而不是被隐藏成一个大框。

### 3.3 多采样：建议不做 `[建议修订 §6 末段]`

原文档 §6 说"If multiple Planner samples are used, select one complete plan"。建议更明确：

- **union 无条件删除**（`_merge_roi_runs`，`mllm_roi_detect.py:99-139`）—— 它是把本次幻觉保留下来的机制（`rois[7]` 的 `_vote_support` 只有 `[0]`，仍然进了 Judge）；
- 如果保留采样，**选择规则必须确定性**，不能引入评分函数（评分会引入可调参数，且让选择过程不可解释）。建议：丢弃非法 plan → 优先 `_planner_note`/global 逃生 bundle 更少 → 优先 bundle 数更少 → 按 `run_idx` 最小者。全部可复现。
- **建议默认单次 Planner + validator + 最多一轮 repair。** 在 validator 已经能拒绝结论性输出的前提下，重采样大概率只是再抽一次同样的 schema 错误，而成本翻倍。

---

## 4. C 类：建议削减的复杂度

### 4.1 entity 表：建议 v1 不要 `[建议修订 §3]`

原文档提案：

```json
"entities": [{"entity_id": "person_1", "label": "man", "parent_id": null}, ...],
"roi_bundles": [{"...": "...", "entity_refs": ["person_1.face"], ...}]
```

建议改为在 bundle 上放一个不参与程序化匹配的字符串：

```json
"subject": "person_1.face"
```

理由 —— 逐个字段问"谁在运行时用它"：

| 原字段 | 消费者 | 结论 |
|---|---|---|
| `entity_id` | 无（crop 只用 bbox） | 不需要 |
| `parent_id` | 无 | 不需要 |
| `entity_refs` | 原文档 §6 validator 的"引用的 entity 必须存在" | **自指检查**：验证一个只有自己用的图 |
| `entities` 顶层表 | 无 | 不需要 |

多人物消歧发生在 **Planner 决定 box 的那一刻**；box 一旦生成，身份就已经完成使命。报告里给人看的是框和标签，`parent_id` 边不提供额外信息。

关系型 ROI（"手与杯子的接触区"）用 `subject: "person_1.hand + cup_1"` 或直接自然标签即可 —— 只有一个人类消费者，结构化引用买不到东西。

**需要明确写下的代价**：实体身份由自由文本承载，**因此不可程序化信任**。这在 v1 可接受，因为没有任何程序化依赖。如果将来要"取 person_2 的所有 check"，必须和那个功能一起加，不能预先建树。

（如果团队坚持现在就要实体级报告，最小升级是扁平 `"subjects": {"person_1": {...}}` + bundle 上一个 `subject_id`，**仍然不要 `entity_refs` 列表，不要树**。）

### 4.2 关系型 ROI 的 box 表示

原文档没有明确说"手与杯子的接触区"怎么落成框。建议 `boxes` 是**列表**而非单框：

```json
"boxes": [
  {"src": [120, 500, 330, 700]},
  {"src": [430, 520, 620, 700]}
]
```

- 常见情况 1 个元素；
- 关系型 / 多部件主体用 2-3 个不相交窗口；
- 上限 3，超出说明 check 该拆。

这比引入"关系类型枚举"简单，且对 crop 生成、annotation、Judge 输入三方都是同一种处理。

### 4.3 全图辅助图不要每 bundle 重发 `[需你决定]`

`run_visualization_tools_full`（`judge_one.py:428`）目前对整幅图算一次 7 张全局辅助图。per-ROI 后有两种做法：

- **(a)** 每个 bundle 都带 2 张全图 + 自己的 crop + 局部辅助图 → 上下文一致，成本 `N × ~7`；
- **(b)** 全图只在第一个请求里发，后续 bundle 只发 crop + annotation → 成本低，但 bundle 间上下文不一致。

我倾向 **(a) 但每 bundle 辅助图 ≤2 张**，并记录实际张数用于下一轮决策。这是个需要实测的取舍，不建议现在拍板 —— 但建议把它写成 P0 的一个明确问题，因为 N=20 时 (a) 的成本是今天的一倍以上。

另外：辅助图应当**按问题选择**（原文档已定），映射表可以由 check 上的 `taxonomy_ref` / 关键词在 Python 侧解析，**不要让 Judge 自己挑**。

---

## 5. D 类：原文档 §9 TODO 中需要修正的条目

| 原条目 | 问题 | 建议 |
|---|---|---|
| P1 "Update `manager.py` so broad checks are decomposed" | 方向对，但缺可机械验证的判据 | 建议加一层 regex 校验：单 check 主体数上限、`and`/`、` 分隔的名词数上限、描述含 2 个以上 `background|composition|pose|body|clothing|accessories|landscape` 时直接拒绝；这是 backstop，不是分类器 |
| P1 "Add optional semantic hints" | 未说明 hint 是否进 schema | 建议只进 Planner prompt + check 上的可选 `taxonomy_ref`，**不进 ROI 输出 schema**（原文档 §4 已这么想，建议写死） |
| P2 "Add `src/sop/roi_planner.md`" | 该目录已有 2 个无人加载的 md | 建议同时决定 `atomic_check_determination.md` / `atomic_check_judging.md` 去留 |
| P2 "Stop using union merging" | 未点名具体函数 | 点名 `_merge_roi_runs`（`mllm_roi_detect.py:99-139`）与 `_alt_hypotheses` 的"any one being true"措辞 |
| P3 "Generate source/target crop pairs" | 未说明 tgt 框来源 | 见 §3.1 |
| P4 "Remove hypothesis from all Judge inputs" | 已足够，但漏了 check description 这条通道 | 建议同时校验 description 的结论性措辞 |
| P4 "Define failure behavior for one failed ROI" | 未定"部分失败是否进 Q/H/E/P" | 建议：部分失败时 case verdict 应为 `unknown`/`retry`，而非 `fail`。今天 `manager.py:570-582` 返回 `quality_score: 0`，经 `aggregate_hep` 的 Q 层（全 check ≥ 阈值）直接判 fail —— **基础设施故障被读成编辑失败**。这是既有问题，但 per-ROI 会显著放大它 |
| P5 "Replace the current Detector output" | — | 建议明确：Planner 失败时**不得**回退到旧 Detector，否则幻觉通道静默复活 |
| P6 回归测试 | 覆盖清单缺两项 | 建议补：① 编译后的 Judge prompt 中**不出现**任何 bundle `label` 字符串（本案例的直接断言）；② 坐标空间断言（`tool_results.rois` 的 space 标签与实际像素一致） |

---

## 6. 关于 `taxonomy.py`

原文档 §4 的判断我同意（分类编辑语义 / 不覆盖服装背景构图 / micro_expression 不等于固定 ROI），补充三条实测：

1. 顶层是 4 类，全部人物中心：`face_editing` / `hair_editing` / `body_limbs_editing` / `whole_person_editing`。
2. 文件里**混着 prompt**（`CLASSIFY_TAXONOMY_PROMPT`、`JUDGE_IMAGE_QUALITY_PROMPT`、`JUDGE_VALID_INSTRUCTION_PROMPT` 等），不只是数据表。跨目录 import 会连带把这些 prompt 拉进来，进一步支持"不建立运行依赖、在 V9 内维护精简 hint 表"。
3. `input_requirements` 的原则（看实际部位大小，不看景别词）是对的，但**不含像素数值**（如 `taxonomy.py:15-18`），所以它不能替代 §3.2 的像素规则。
4. 它的排除清单（`taxonomy.py:255-257`：clothing / accessories / objects / background）恰好点名了 verifier 仍需检查的区域 —— 所以 hint 表**天然不完整**，check 上没有 `taxonomy_ref` 是正常情况，不是错误。

建议：hint 表带 `hints_version` 并写进运行日志（它是 prompt 内容，改动会改变模型行为，必须可追溯）。

---

## 7. 我给的最小 schema（可直接对比讨论）

```json
{
  "coordinate_space": {"units": "normalized_1000", "relative_to": "src"},
  "roi_bundles": [
    {
      "roi_id": "roi_1",
      "label": "man's face",
      "region": "local",
      "subject": "person_1.face",
      "boxes": [{"src": [495, 280, 570, 375]}],
      "anchor": "same",
      "check_ids": ["ac_appreciative_smile", "ac_eye_corner_crinkle",
                    "ac_mouth_corner_lift", "ac_facial_texture_color_preserve",
                    "ac_lighting_integration"]
    },
    {
      "roi_id": "roi_2",
      "label": "hand and cup contact",
      "region": "local",
      "subject": "person_1.hand + cup_1",
      "boxes": [{"src": [120, 500, 330, 700]},
                {"src": [430, 520, 620, 700]}],
      "anchor": "same",
      "check_ids": ["ac_hold_contact"]
    },
    {
      "roi_id": "roi_global",
      "label": "full frame",
      "region": "global",
      "boxes": [{"src": [0, 0, 1000, 1000]}],
      "anchor": "same",
      "check_ids": ["ac_composition", "ac_aspect_ratio"]
    }
  ]
}
```

与原文的差异只有 4 处：加 `coordinate_space`；`boxes` 由单框变列表；`entity_refs` 降级为 `subject` 字符串；`tgt` 框不再由 Planner 出（改为 `anchor` + 确定性解析）。

每个字段的消费者：`coordinate_space` → crop/validator/报告；`roi_id` → 合并/报告/日志；`label` → 只进报告，**不进 Judge prompt**（见下）；`region` → 证据生成分支；`boxes` → crop；`anchor` → 几何解析；`check_ids` → 合并。

一条强建议：**`label` 不要进 Judge prompt**，Judge 只看到 `region R2 of 6` + 归一化框。这样"Planner 自由文本到达 Judge"这一整类故障被关闭，而不是被 regex 过滤。代价是 Judge 失去语义提示 —— 建议用 annotation 图补偿。这条值得单独讨论，因为它确实有信息损失。

---

## 8. 仍需你决定（按原文档 P0 对应）

| | 问题 | 我的倾向 |
|---|---|---|
| 1 | `determine_atomic_checks` 是否也看 tgt？（现状只传 src，`manager.py:178`） | 倾向看 tgt。给 check 作者看 target 不构成结论先验，只是让它能说清"在哪看"。否则 check 在规划前是盲写的 |
| 2 | `label` 是否进 Judge prompt？ | 不进（§7 末） |
| 3 | `MAX_ROI_BUNDLES` 具体数字？ | 建议 10（今天实测 20 条 Detector ROI，其中大量近似重复） |
| 4 | 全图辅助图是否每 bundle 重发？ | 见 §4.3，建议先做 (a) 并记录张数 |
| 5 | M/K/F 分类（Phase B）是否保留？ | **需要先查清**：它的唯一下游是 `_mkf_dimension` → `_build_hypothesis`（`judge_one.py:104`），而那个函数是死代码、batch classifier 也不设置 `_mkf_dimension`。如果新 Judge 不需要 M/K/F，Phase B 是一次纯开销的 MLLM 调用/例，可以一起删 |
| 6 | `refine_roi_pairwise` 修复复用还是删除？ | 倾向修复复用做几何解析（§3.1），否则明确删 |
| 7 | 部分失败时 verdict 该是 `fail` 还是 `unknown`？ | `unknown`/`retry`（§5 表） |

---

## 9. 我没有动的东西

- `docs/design/ROI_PLANNER_TODO.md` —— **一字未改**（385 行，md5 `a0f51db28ddcc2f7b419a84ed55cd3f1`）。这份审计的内容由作者决定如何吸收。
- 任何 Python 运行代码。
- 任何 MLLM 调用。
- 现有辅助工具（SIFT / resize / 热力图 / 对齐）—— 未分析、未建议修改，且审阅中发现它们**正是暴露本次幻觉的证据**（`roi_target_face_src/tgt` 的坐标对比直接证伪了"右移"）。
