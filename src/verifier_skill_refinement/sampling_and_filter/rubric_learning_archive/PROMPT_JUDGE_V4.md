# PROMPT_JUDGE_V4 — Multi-tier Routed Judge SOP

**Version**: v4.0 (2026-07-09)
**Predecessor**: v3 (8 flat rules, ~50% blinded agreement)
**Design**: 4-phase workflow, main SOP thin, detection points routed to sub-rule files

---

## Executive summary

主 agent 只做三件事：
1. **拆指令 + 分类**（Phase 0）：读 instruction + src/tgt aspect，输出 `detection_plan`
2. **分发 subagent**（Phase 1）：对每个 triggered detection point (DP)，起 1 个 subagent，subagent 只读自己那份细则 + 图，输出 0-10 分 + 证据
3. **汇总 + 输出**（Phase 2-3）：min-of-DP-scores 决定 verdict，边界 case 走 border 处理

**为什么这样设计**：v3 的 8 条 flat rule 让 agent 每 sample 都要在脑子里过一遍 8 条，容易漏、容易混淆。v4 让 agent 只需判"该触发哪些 DP"，具体规则在 subagent context 里、按需读。规则可无限扩展而不撑主 SOP。

---

## Phase 0: 拆指令 + 分类（main agent, 1 次调用）

输入：`{uid, op, instruction, source_subset}` + src/tgt path

**Step 0.1 — 拆指令**

用 subagent 读 instruction，输出 **atomic modify clauses**：

```json
{
  "modify_clauses": [
    {"id": "m1", "action": "change color", "target": "cyclist's jacket", "value": "dark green"},
    {"id": "m2", "action": "add", "target": "label on cyclist's back", "value": "visible"}
  ],
  "position_anchors": ["far right", "central", "on the shoulder"],
  "scope_markers": ["only", "all", "just"]
}
```

**Step 0.2 — 输出 detection_plan**

基于 instruction + src 图的**初步分类**（不看 tgt，避免主 agent 打开 tgt 图）：

```json
{
  "detection_plan": {
    "DP1_instruction_execution":  true,   // 永远 true
    "DP2_position_anchor":        true/false, // 指令含 "left/right/center/far/behind" 等空间词
    "DP3_scope_boundary":         true/false, // 指令含 "only/single/one of" 等 scope 限定
    "DP4_preserve_strict":        true,   // 永远 true (指令未提及的属性一律扣)
    "DP5_body_skin_tone":         true/false, // 源图含 identifiable human
    "DP6_spatial_ratio":          true,   // 永远 true (画幅/人物比例)
    "DP7_world_knowledge":        true/false, // 有对象需符合世界知识 (动物形态/物理规律)
    "DP8_stylize_boundary":       true/false, // op 是 stylize_* 或指令含 "transform into style"
    "DP9_local_texture":          true/false, // 源图含独特 texture/pattern (纹身/围巾/logo/装饰)
    "DP10_perspective_geometry":  true/false, // 源图含明显透视线 (家具/建筑/长条物)
    "DP11_agent_hallucination":   true,   // 永远 true (自检 subagent 是否幻觉)
    "DP12_zoom_local":            true/false, // 修改点小于图像 1/8 面积
    "DP13_aspect":                true,   // 永远 true (sips 强制验证)
    "DP14_uncertainty_band":      true    // 永远 true (打分区间不确定性)
  }
}
```

**决策规则**（默认宽松触发）：
- 不确定 → 触发（subagent 自己判"没问题"再关，比漏检好）
- 5 个 DP 永远 true（1, 4, 6, 11, 13, 14）
- 其他按 instruction / src 图内容触发

---

## DP 之间的分工原则（避免重复扣分）

| DP 分组 | 查什么 | 不查什么 |
|---|---|---|
| **DP1** 指令执行 | modify_clauses 是否做到、target 消失/变错 | 未提及区域 (走 DP4) |
| **DP3** scope 溢出 | modify_clauses 是否溢出到相邻 instance/属性 | modify 本身对不对 (走 DP1) |
| **DP4** 未提及严格 | 指令**未提及**区域的所有变化 | modify_clauses 涉及的对象 (走 DP1/DP3) |
| **DP5** 人体多部位肤色 | 脸/颈/手臂/手 肤色变化 | 非肤色变化 (走 DP4) |
| **DP6** 空间比例 | 主体尺寸/位置/视角变化 | 内部对象细节 (走 DP9) |
| **DP7** 世界知识 | 生成对象是否符合物理/生物常识 | 变化幅度 (走 DP1/DP4) |
| **DP8** stylize 边界 | 风格化是否作用于允许范围 | 具体 pattern 保留 (走 DP9) |
| **DP9** 独特纹理 | 独特局部 texture/pattern 是否保留 | 整体色调 (走 DP4) |
| **DP10** 透视几何 | 直线/平行/灭点/内部比例是否保持 | 物件本身是否合理 (走 DP7) |
| **DP11** 幻觉自检 | 上游 subagent 的存在性/缺失性 claim | 判分标准 |
| **DP12** zoom-in | 小物件的局部细节 | 大区域 (走 DP1/DP4) |
| **DP13** aspect | 外框长宽比 | 内框主体比例 (走 DP6) |
| **DP14** 不确定区间 | 汇总规则，元规则 | (不查具体现象) |

**冲突处理**：如果同一变化被多个 DP 都能算，subagent 在 evidence 里必须**明确指出**"已在 DPx 计过, 本处不重复"，避免同一扣分被重复计算导致 min 过低。

**特别提醒 - Modify target 唯一归 DP1/DP3**：
- Modify target 本身的变化（包括 target 消失、target 不达要求、target 属性偏差）**只走 DP1**
- Modify target 的 scope 溢出（改到相邻 instance）**只走 DP3**
- **所有 preserve 类 DP** (DP4, DP5, DP9, DP10) 都要**排除 modify target 本身**，只查 modify target **之外**的区域

例：指令是"change leaf color"，叶子消失只走 DP1（clause 未做），不走 DP4（不算未提及区域丢失），也不走 DP9（不算 preserve 独特元素丢失）。

---

## Phase 1: subagent 分发（并行）

对每个 `detection_plan[DP_x] == true`：
- 起 1 个 general-purpose subagent
- 传给 subagent：
  - src_path + tgt_path
  - `RULES_V4/DP<N>_<name>.md` 细则路径（subagent 用 Read tool 读）
  - modify_clauses + position_anchors（Phase 0 输出）
- Subagent 必须输出：

```json
{
  "dp_id": "DP5_body_skin_tone",
  "score": 3,
  "score_band": [2, 4],
  "evidence": "右下角男孩肤色变暗黄；老人肤色偏红变暗黄。指令只要求改成年人表情，未提肤色。",
  "triggered_rule": "DP5.2 (未提及但人物肤色多部位变化 = 扣)"
}
```

**关键约束**：
- Subagent 内部 Read 图，主 agent 不 Read 图（避免 32 image inline cap）
- Subagent 必须给 `score_band` (min, max)：不确定就给区间；确定给 [x, x]
- 每个 subagent 只读自己那份细则，不读其他 DP 细则（避免上下文膨胀）

**证据强度要求（治幻觉，关键）**：
Preserve 类 DP (DP4/DP5/DP9/DP10) 的 subagent **每个扣分点**必须给出：
1. **位置**: 具体在图片什么位置 (如 "上半部右侧 1/4" / "主体人物脸部" / "背景左下角")
2. **src 描述**: 源图那个位置的具体视觉特征 (1 句话)
3. **tgt 描述**: 目标图同一位置的具体视觉特征 (1 句话)
4. **certainty**: `certain` / `plausible` / `speculative`
   - `certain`: 两图并列看即可辨的差异，任何观察者都会同意
   - `plausible`: 仔细对比才能看出，可能是主观感受
   - `speculative`: 推测/不确定，可能是模型分辨率/风格微调造成的假象

Phase 2 汇总时按 certainty 加权：
- `certain` 扣分点: **全额计分** (subagent 打多少扣多少)
- `plausible` 扣分点: **半计分** (扣分幅度除以 2, 向上取整)
- `speculative` 扣分点: **不计分** (但 evidence 保留供人工审阅)

**空泛的证据不算**：只写"面部平滑"、"皮草缩小"、"logo 变糊"没有位置/描述对比的，一律降为 `speculative` 忽略。

---

## Phase 2: 汇总 + verdict

```python
# 简化伪代码
dp_scores = collect_all_subagent_scores(...)  # list of {dp_id, score, score_band, evidence}

# min-of-DP 规则 (跟 v3 一致)
min_score = min(s['score'] for s in dp_scores)
min_band_low = min(s['score_band'][0] for s in dp_scores)
min_band_high = min(s['score_band'][1] for s in dp_scores)

# verdict
if min_score >= 7:
    verdict = "pass"
elif min_score <= 4:
    verdict = "fail"
else:
    # border case (5-6)
    verdict = apply_border_rule(dp_scores)  # 见 RULES_V4/DP14_uncertainty_band.md
```

**Border case 处理**（min ∈ [5, 6]）：
- 如果 `min_band_low <= 4`：verdict = "fail" (最坏可能已是 fail)
- 如果 `min_band_high >= 7`：verdict = "pass" (最好可能已是 pass)
- 否则 (min_band 完全在 [5, 6])：verdict = "border-fail" (保守；跟 v3 Rule 7 一致，指令歧义偏 fail)

---

## Phase 3: 输出 JSONL

**Schema 枚举硬约束 (v4.8.2, 关键)**:

以下字段**必须**用枚举值, 不接受自由文本或缩写:

- `verdict_by_min_target` ∈ **`{"pass", "fail", "border-pass", "border-fail"}`**
  - ✗ 禁用: `"reject"`, `"keep_with_caution"`, `"reject_due_to_..."`, `"border_pass"`, `"passing"`
- `severity` ∈ **`{"clean", "borderline", "moderate", "severe"}`**
  - ✗ 禁用: `"critical"`, `"mild"`, `"high"`, `"low"`, `"n/a"`
- `min_score` 和每个 `dp_scores[].score`: **整数 0-10** (不允许浮点如 0.2/6.5, 不允许 0-1 尺度)
- `score_band`: `[<int>, <int>]` (整数区间)
- 每个 `evidence_item.certainty` ∈ **`{"certain", "plausible", "speculative"}`**
- 每个 `dp_scores[].dp_id` 必填 (格式 `DP<N>_<name>`)

**Score 尺度一律 0-10 整数** (v3 以来一致):
- 10 = 完美
- 7-9 = pass
- 5-6 = border (走 DP14 判 pass 还是 fail)
- 0-4 = fail

**常见诱惑与正确写法 (v4.8.2, subagent 遇到时照此映射)**:

若你 (subagent) 在写 JSON 时想写以下自由文本, **必须**改成右列合法枚举写法:

| 你想写 (禁用) | 正确写法 |
|---|---|
| `verdict = "reject"` | `verdict = "fail"` + notes 说明理由 |
| `verdict = "reject_due_to_DP13"` | `verdict = "fail"` + notes = `"DP13 aspect 28.5% 违规"` + `dp_scores[DP13].triggered_rule` |
| `verdict = "reject_due_to_unauthorized_..."` | `verdict = "fail"` + 完整理由入 notes |
| `verdict = "conditional_pass"` | `verdict = "border-pass"` 或 `"border-fail"` + 条件入 notes |
| `verdict = "pass_with_reservations"` | `verdict = "border-pass"` + 保留意见入 notes |
| `verdict = "keep_with_caution"` | `verdict = "border-pass"` + 谨慎理由入 notes |
| `verdict = "passing"` / `"passed"` | `verdict = "pass"` (小写, 无 -ing/-ed) |
| `verdict = "border_pass"` / `"borderpass"` | `verdict = "border-pass"` (**中划线**不是下划线) |
| `severity = "critical"` | `severity = "severe"` |
| `severity = "high"` | `severity = "severe"` 或 `"moderate"` (按扣分强度选) |
| `severity = "mild"` / `"minor"` | `severity = "borderline"` 或 `"clean"` |
| `severity = "low"` / `"none"` | `severity = "clean"` |
| `severity = "n/a"` / `null` | 必须选一个枚举值, 不允许缺 |
| `min_score = 0.2` (0-1 尺度) | `min_score = 2` (乘 10 保持整数; 0-1 尺度**从不允许**) |
| `min_score = 0.7` (0-1 尺度) | `min_score = 7` |
| `min_score = 6.5` (小数) | `min_score = 7` (score_band 覆盖不确定性, min_score 一律整数) |
| `min_score = "high"` / `"low"` (字符串) | 必须是整数, 不允许字符串描述 |
| `certainty = "confirmed"` / `"observed"` | `certainty = "certain"` |
| `certainty = "possible"` / `"likely"` | `certainty = "plausible"` |
| `certainty = "guessed"` / `"unclear"` | `certainty = "speculative"` |
| `dp_scores[i]` 缺 `dp_id` | 必须补上, 格式 `"DP<N>_<name>"` |

**核心原则**: **verdict / severity 只写函数结果, 理由入 notes 或 triggered_rule**.

verdict 是 min_score 的函数 (`pass` iff min≥7, `fail` iff min≤4, border 走 DP14),
不是 subagent 自由发挥的解释性字段.

**违规后果**: `12_append_verdict.py` v4.8.2 加了 schema validator, 违反枚举 /
整数约束 / 缺 dp_id → **exit 3 拒绝写入**, 你必须修正 JSON 后重试.

**Schema 硬要求 (v4.7, 关键)**:

1. **所有非 trivial DP 用 `evidence_items` 数组**, 不允许单句 `evidence` 字符串:
   - **必须用数组**: DP1 / DP4 / DP5 / DP6 / DP7 / DP8 / DP9 / DP10
   - **可用单句 evidence**: DP2 / DP3 / DP12 / DP13 (简单存在性/几何检查)
   - **DP11 用 verifications 结构** (见 DP11 SOP)
2. **每个 evidence_item 完整字段**: `location` / `src` / `tgt` / `certainty` /
   `deduction` / `weighted_deduction`. 缺一不可.
3. **可选 `caveat` 字段** (subagent 特殊状况必须写, 别只在推理链里嘴上说):
   - "zoom 越框生成": src 无 tgt 有的区域, 归 DP1 target-absence 还是 DP4 preserve
   - "指令未指定 stylized 具体形式": DP1.4 判据放宽 (见 DP1 SOP)
   - "控制区不稳" / "baseline 对齐失败": DP11 fallback 到 SSIM 单轴 (无 baseline)
   - "同现象在多 crop 双记": subagent 应尽量合并到 1 条 evidence
4. **可选 `root_cause_group` 字段** (v4.7 新, dedupe 同现象):
   - 多 evidence 归同一底层现象 (如 "global_tone_shift", "instructed_scene_regen"),
     后续 dedupe 计分或人工审时合并考虑
5. **`triggered_rule`**: 一句话简述 (完整分析在 evidence_items 里)
6. **`detection_plan.out_of_frame_regions`** (v4.7 新): zoom / crop / face_edit 类
   操作时, 显式标 tgt 有 src 无的区域 (供后续 DP 判归属)

**Schema 例**:

```json
{
  "uid": "gie_ade53d12455fe95e",
  "op": "clothing_edit",
  "instruction": "...",

  "modify_clauses": [{"id":"m1", "action":"change color", "target":"cyclist's jacket", "value":"dark green"}, ...],
  "position_anchors": ["central"],

  "detection_plan": {
    "DP1_instruction_execution": true, "DP2_position_anchor": true, ...,
    "out_of_frame_regions": [
      {"tgt_bbox": [0, 640, 1448, 446], "reason": "zoom extends past src y-frame; region归 DP1 target-absence, 不算 DP4 preserve 违反"}
    ]
  },

  "dp_scores": [
    {"dp_id": "DP1_instruction_execution", "score": 8, "score_band": [7,9],
     "evidence_items": [
       {"location": "instruction sub-clause 1 (jacket color)",
        "src": "红色 jacket", "tgt": "深绿色 jacket",
        "certainty": "certain", "deduction": 0, "weighted_deduction": 0,
        "caveat": null},
       {"location": "instruction sub-clause 2 (bottle size)",
        "src": "大号水壶", "tgt": "小号水壶",
        "certainty": "certain", "deduction": 0, "weighted_deduction": 0,
        "caveat": null}
     ],
     "triggered_rule": "DP1.1 (2 clauses OK)"},
    {"dp_id": "DP4_preserve_strict", "score": 4, "score_band": [3,5],
     "raw_score": 1, "raw_deductions_sum": 9,  // 未加权前的扣分
     "evidence_items": [
       {"location": "骑车人 jacket 内层", "src": "白色棉质圆领 T-shirt",
        "tgt": "细横纹深灰色针织内搭", "certainty": "certain",
        "deduction": 3, "weighted_deduction": 3},
       {"location": "jacket 袖口", "src": "袖长到手腕", "tgt": "袖长到前臂中部",
        "certainty": "certain", "deduction": 3, "weighted_deduction": 3},
       {"location": "裤子", "src": "黑色紧身裤", "tgt": "深灰色紧身裤",
        "certainty": "plausible", "deduction": 2, "weighted_deduction": 1},
       {"location": "自行车车把", "src": "金属光泽银色",
        "tgt": "略微暗淡银色", "certainty": "speculative",
        "deduction": 1, "weighted_deduction": 0}
     ],
     "triggered_rule": "DP4.2 (未提及属性 = 扣); certainty-weighted"},
    ...
  ],

  "min_score": 4,
  "min_score_band": [3, 5],
  "verdict_by_min_target": "fail",
  "severity": "moderate",  // 新: clean / borderline / moderate / severe
  "notes": "clothing_edit: jacket 溢出到 form/texture/inner-layer, 违反 DP4.2"
}
```

**Severity 字段**（不影响 verdict, 只做下游分层用）:
- `clean`: min_score >= 8, 无扣分或极轻
- `borderline`: min_score in [5, 7]，扣分点集中在次要区域/微弱变化 (远处失真、背景轻微色差、指令未错但视觉小瑕疵)
- `moderate`: min_score in [3, 4]，主体基本对但有明显问题 (未授权 rescale、未提及肤色变化、纹理明显失真)
- `severe`: min_score <= 2, 主体完全错 (modify target 消失、指令方向错、多处严重违反)

下游可按 severity 筛选：
- 严格要求 → 只用 `clean`
- 宽松要求 → `clean + borderline` (`borderline` verdict 是 fail 但接近合格)
- 修复 pipeline → 只重跑 `moderate + severe`

---

## SOP 使用说明（新窗口 kickoff prompt 模板）

```
你是 image-edit quality judge (v4)。读 SOP:
  PROMPT_JUDGE_V4.md
读细则目录（不要一次全读，Phase 0 之后按需读）:
  RULES_V4/DP*_*.md

任务:
- 输入: rounds/<round>/blinded_input_v3.jsonl
- 输出: rounds/<round>/judge_agentloop_v4.jsonl
- 每 sample 走 Phase 0-3, 输出 schema 见 Phase 3

图像使用协议:
- main agent 不用 Read 打开 .jpg/.png (会超上游 API inline image 上限)
- 所有视觉判断走 subagent, subagent 内部 Read 图, 只回文字
- main agent 可用 sips 验 aspect

写入用 scripts/12_append_verdict.py append 模式。
```

---

## Pillar 到 DP 映射（速查）

| Pillar | DPs | 对应 v3 rule |
|---|---|---|
| **A. 指令执行准确性** | DP1, DP2, DP3 | Rule 1 + Rule 8 精化 |
| **B. 视觉保留严格性** | DP4, DP5, DP6, DP8, DP9 | Rule 2, Rule 4, Rule 4-caveat 收窄 |
| **C. agent 元错误** | DP10, DP11, DP12 | v3 无对应 |
| **D. 世界知识 & 校准** | DP7, DP13, DP14 | Rule 3, Rule 6, Rule 7 |

---

## 与 v3 SOP 的关键 delta

| 变化 | v3 | v4 |
|---|---|---|
| 结构 | flat 8 rules | 14 DPs × 4 pillars, 路由式加载 |
| 主 SOP 长度 | ~15 KB | ~5 KB (细则拆到 RULES_V4/) |
| Border case | Rule 7 偏 pass | DP14 uncertainty band 决定；min_band 全在 [5,6] 偏 fail |
| 未提及属性 | Rule 4 caveat "场景变化授权" | DP4.2 严格扣分 + DP4.3 只在指令**显式**含 scene/lighting/environment 时授权连带 |
| 位置 anchor | 无 | DP2 显式验证 left/right/center |
| 世界知识 | 无 | DP7 显式检查 |
| Agent 元错误 | 无 | DP11 自检 + DP12 zoom-in |
| 打分区间 | 单点分 | score_band 区间; 汇总时用 min_band 判 border |

---

## 附录 A: 用户判分心法（从 13 条 train rationale 提炼）

1. **扫描要有顺序**：从上到下 / 从左到右 / 从远到近 / 从前景到背景
2. **两阶段判分**：先判要改的改对了没，再判不要改的动了没
3. **未提及属性变化 → 一律扣**（不做冷暖光容许，除非指令显式含 scene/lighting）
4. **人物身体多部位肤色 → 强制单独查**（脸/颈/手臂/手）
5. **世界知识不能违背**（生物形态/物理透视）
6. **多主体溢出**：改 X 只改 X 那一个 instance，不连带改别的 instance
7. **必要 vs 非必要变化**：`必要` = 指令明确要求；其他都是非必要 → 扣
8. **agent 常见 meta-error**：拆指令位置错、视觉幻觉、subagent 无 zoom-in
