# SOP Patch Candidates — v5 P6.5 → P6.6

**创建**: 2026-07-18 · **状态**: 候选，等 train96 数据决定实施
**依据**: `wrong18_review_20260718.md` 用户 review 归纳的 5 类失败模式

不实施；等 train96 baseline 数字回来后，根据失败分布决定动哪些补丁。

---

## Patch A — Judge 检查清单盲区（DP4/DP5/DP7 mini-SOP 加"必查 attribute 维度"）

### 触发的 wrong18 case
- **pico_e777** (severe_fail): 右侧女士脸朝向从右→左，Judge obs 只提"五官保持一致"，从没提 orientation
- **gie_e74f** (severe_fail): 轮椅辐条几何乱、透视错，Judge obs 没查 spoke geometry / wheel radial 对称

### 现有 SOP 的缺陷
- `dp4_preserve_mini.md`、`dp5_body_skin_mini.md` 检查清单默认关注：**肤色、五官几何、发型、身份、瞳孔** —— 不包含 **朝向 / gaze / tilt / 头姿势**
- `dp7_world_knowledge_mini.md` 检查清单默认关注：**手指数量、肢体连接、物理支撑** —— 不包含 **辐条几何 / wheel radial / 有 pattern 的对称结构**

### 拟改动
**文件 1**: `rubric_learning_v5/sop/dp4_preserve_mini.md` — 在"必查清单"节加：
```
When ROI covers a face, head, or full body silhouette, ALWAYS explicitly
check and report on:
- Gaze direction / face orientation (left / right / forward / down)
- Head tilt or nod angle
- Shoulder orientation
- Body pose direction
Report these as separate observations even if the change seems minor,
because subtle orientation flips are a known systematic failure mode.
```

**文件 2**: `rubric_learning_v5/sop/dp5_body_skin_mini.md` — 同上（DP5 也覆盖脸/皮肤 ROI）

**文件 3**: `rubric_learning_v5/sop/dp7_world_knowledge_mini.md` — 加：
```
When ROI covers wheeled objects (wheelchair, bicycle, motorcycle, cart),
spoke-radial structures (fans, umbrellas), or repeating-pattern surfaces
(brick walls, tiled floors), ALWAYS check:
- Radial symmetry of spokes / pattern consistency
- Perspective coherence of repeating elements
- Physical count preservation (spoke count, tile alignment)
Diffusion models frequently botch these; do not gloss over as
"generation noise".
```

### 风险
- **过校准**：Judge 可能开始 over-report 轻微朝向差 → 假 violation 上升 → GT=pass 的 case 变 fail
- **缓解**：在 SOP 里补一句"若朝向变化 < 15°且不影响身份识别 → 判 no_change/plausible，不算 violation"

### 实施成本 & 验证
- 改 3 个 .md 文件，各加 10-15 行
- train96 上跑 baseline vs +Patch A 对比
- 关键指标：**GT=fail 里 pico_e777/gie_e74f 类救回来了没？GT=pass 的 case 假违规率变化 ≤ 5% 即可**

---

## Patch B — Detector label 属性不足（Detector prompt 让 hypothesis 显式提及 attribute dimension）

### 触发的 wrong18 case
- **gie_37cf** (severe_fail):
  - ROI 3 (DP4_preserve `file tab body and plastic frame`) — bbox 覆盖了牌子，但 label 只提 "body/frame"，Judge 就没查底色（自然白 vs 惨白）
  - ROI 2 (DP1_execution `Taxes text on tab`) — 是 target 动作，Judge 检查文字改没改，但没检查文字宽度（字体几何漂移）

### 现有 SOP 的缺陷
- `sop/roi_detector.md` 里的 hypothesis 生成指引没要求 Detector 显式列出 **该 ROI 内哪些 attribute dimension 需要 Judge 检查**
- Detector 目前 hypothesis 用法：描述"预计变了什么"（正向陈述），例如 "hat added to head"
- 但对 DP4_preserve 类 ROI，hypothesis 应该是**反向陈述+维度枚举**："check whether {color, texture, geometry, structural attributes} stay preserved"

### 拟改动
**文件**: `rubric_learning_v5/sop/roi_detector.md` — 在 hypothesis 字段说明里加：
```
For DP4_preserve ROIs, hypothesis MUST enumerate specific attribute
dimensions Judge should check, e.g.:
  - "check if {surface color / tint / brightness} stays preserved on this
     background carrier"
  - "check if {text stroke width / font weight / letter geometry} stays
     preserved on non-target text"
  - "check if {radial spoke pattern / wheel structure} stays preserved"
Do NOT just name the region — spell out what attribute would be
"preserved" or "violated" here.

For DP1_execution ROIs, hypothesis SHOULD include target attributes
that could drift beyond the instruction (e.g. modifying text content
may also shift font geometry — flag this).
```

### 风险
- **hypothesis 太长**：Detector 生成的 hypothesis 从 ~30 字变 ~60 字，token 成本 +30% at Detector 输出
- **Judge 被引导查太多**：hypothesis 里列举太多维度，Judge 可能 over-report

### 实施成本 & 验证
- 改 1 个 .md 文件
- 需要 train96 rerun（Detector 输出会变，per_roi_verdicts 都不同）
- 关键指标：**gie_37cf 类"attribute drift"case 救回来率**

---

## Patch C — Detector 完全漏了远景/小物件（网格 sanity sweep）

### 触发的 wrong18 case
- **pico_e777**: 背景 Oktoberfest 人物脸有变，但 Detector 一个 bbox 都没覆盖到远景人物
  - ROI 2 (DP3_scope `other Oktoberfest-shirt women in foreground`) bbox 只覆盖前景中间几位
  - 远景（画面顶部半图小人物）零 ROI

### 现有 pipeline 的缺陷
- Detector 依赖 MLLM 主动列 ROI，MLLM 天然聚焦"显眼物件"
- 远景人物 / 招牌角落 / 背景小物件 = 显眼度低 → MLLM 漏

### 拟改动（相对复杂）
**新脚本**: `rubric_learning_v5/tools/grid_sanity_sweep.py`
- 在 Detector 输出之后运行
- 把整图切成 4×4 网格（256×256 bbox_1000 tile）
- 找出没有被 Detector ROI 覆盖 > 50% 面积的 tile
- 对每个 uncovered tile append 一个 `DP4_preserve` ROI，hypothesis: "sanity check — this region was not attended to by initial Detector, verify no unintended semantic change"
- 这些 sanity ROI 走正常 Judge 流程

### 风险
- **爆增 Judge 成本**：每 case 可能 +4-6 个 sanity ROI × 15s = +60-90s
- **过多 false positive**：Judge 可能对 sanity tile 报"轻微 tone drift" → 假 violation

### 实施成本 & 验证
- 中等（新脚本 + 集成到 `judge_uid.py`）
- 关键指标：**远景漏检类 case 救回来率 vs Judge 时间/成本增长**
- 建议**只对 crowded scene op（`multi_person_edit`, `identity_swap`, 有 crowd 关键词）激活**，避免全量 +60s/case

---

## Patch D — Detector 物体识别错（Detector "verify before naming" 提示）

### 触发的 wrong18 case
- **gie_747c**:
  - ROI 4 (`football in right player's arm`) — 用户说其实是**手套反光**，Detector label 错
  - ROI 5 (`left Jets player uniform and identity details`) — "Jets" 是不是真的？（需核实）

### 现有 SOP 的缺陷
- Detector 生成 label 时，MLLM 有时基于**语义猜测**（"两个球员一定拿球"）而非**视觉证据**
- 错的 label 会误导 Judge：Judge 拿 "football" 去检查手套区，会觉得"football 没变"给 no_change

### 拟改动
**文件**: `rubric_learning_v5/sop/roi_detector.md` — 在 label 字段说明里加：
```
When naming an object in a ROI label, ONLY name what is directly visible
in the src image (or tgt if src ROI is empty). Do NOT infer object
identity from context ("player must be holding a ball") or team affiliation
("must be Jets because green"). If uncertain about the exact object type,
use a generic term ("reflective object in hand", "green-clad player").

Avoid team names, brand names, and proper nouns unless clearly visible
in the image (logo, jersey number, prominent text).
```

### 风险
- **label 变粗**：Detector 用 "reflective object" 代替 "football" → hypothesis 变粗 → Judge 检查粒度降低
- **但**：粗一点的正确 label 好过精确的错 label

### 实施成本 & 验证
- 改 1 个 .md 文件
- 关键指标：**Detector label 事后人工审核准确率**（wrong18 上做 spot-check）

---

## 决策矩阵（等 train96 数字回来填）

| Patch | wrong18 上救几个 | train96 可能覆盖多少 case | 成本 | 建议 |
|---|---|---|---|---|
| A (Judge 清单) | 2 (pico_e777, gie_e74f) | ? | 低（3 个 .md） | ✅ 先做 |
| B (Detector 属性化 hypothesis) | 1 (gie_37cf) | ? | 中（1 .md + rerun） | ⏳ 看 train96 |
| C (网格 sanity sweep) | 0.5 (pico_e777 部分) | ? | 高（新脚本 + 成本 +60s/case） | ⏳ 看 train96 |
| D (Detector verify naming) | ? (gie_747c 有多严重待判) | ? | 低（1 .md） | ✅ 可 A 一起做 |

---

## 落地顺序建议

1. **等 train96 baseline 数字回来**
2. 统计 train96 里失败 case 分布到 A/B/C/D 哪一类
3. **先做 A + D**（成本低、都是改 .md、可并行验证）
4. 观察 train96 rerun 数字
5. **B** 视情况做（rerun 成本大）
6. **C** 除非远景漏检占失败 case 显著比例，否则暂缓

---

## 反向指标（防过校准）

在 train96 上跑 A/B/C/D 后必须监控：
- **原本判对的 case 是否变错**（false positive 增加）
- 每个 patch 应该有明确的"应救 case" list，其他 case 不应显著变化
- 如果某个 patch 让 5+ 个原本对的 case 变错 → 立即回退
