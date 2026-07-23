# v5 P6.6 Train96 Result — MPF Classifier + DP-aware Router

**Run**: 2026-07-19 14:47 – 18:52, 4h 5min wall clock, 96/96 completed
**Pipeline**: Detector N=3 + union merge → MPF Classifier (per-ROI, task_context=precision_edit STRICT) → Judge per-ROI (F skip) → DP-aware Router aggregator
**No SOP Patch B, no Judge mini-SOP, no Router tweak during run.**

---

## Headline

| variant                    | binary (96-case) | FP (miss fail) | FN (over-strict) |
|---                         |---               |---             |---               |
| v4.8.2                     | 65.2%            | 13             | 12               |
| v4.10                      | 70.7%            | 21             | 4                |
| **P6.5 (no MPF)**          | 55.4%            | 2              | 39               |
| **P6.6 (MPF + DP-aware)**  | **50.0%**        | **4**          | **40**           |

**决策**: 落在决策矩阵 `< 55% 回退` 档位. **MPF layer 净负 5.4pp vs P6.5, 净负 20.7pp vs v4.10**. 不上生产.

---

## Per-op breakdown (drop delete-verdict cases, 92-case base = 52.2%)

| op                    | n | acc    | FP | FN | gt_pass | gt_fail |
|---                    |---|---     |---|---|---     |---     |
| accessory_edit        | 8 | 50.0%  | 0 | 4 | 5      | 3      |
| age_gender            | 8 | 62.5%  | 0 | 3 | 7      | 1      |
| body_edit             | 8 | 50.0%  | 0 | 4 | 4      | 4      |
| clothing_edit         | 7 | 85.7%  | 0 | 1 | 2      | 5      |
| face_edit             | 7 | 57.1%  | 0 | 3 | 3      | 4      |
| hair_edit             | 7 | 57.1%  | 0 | 3 | 4      | 3      |
| identity_swap         | 8 | 37.5%  | 0 | 5 | 6      | 2      |
| multi_person_edit     | 8 | 50.0%  | 1 | 3 | 5      | 3      |
| other_human           | 8 | 62.5%  | 0 | 3 | 5      | 3      |
| pose_action           | 8 | 37.5%  | 2 | 3 | 3      | 5      |
| stylize_preserve_id   | 8 | 37.5%  | 1 | 4 | 4      | 4      |
| stylize_symbolic      | 7 | 42.9%  | 0 | 4 | 4      | 3      |
| **TOTAL**             | **92** | **52.2%** | **4** | **40** | | |

对比 P6.5 (无 MPF) 目标 op:
- identity_swap: P6.5 = 25% → P6.6 = 37.5% (+12.5pp, 但目标 75%, 差 37pp)
- age_gender: P6.5 = 38% → P6.6 = 62.5% (+24.5pp, 目标 75%, 差 12pp)
- stylize_preserve_id: P6.5 = 50% → P6.6 = 37.5% (-12.5pp)
- stylize_symbolic: P6.5 = 43% → P6.6 = 42.9% (~持平)

Age_gender / identity_swap 上 MPF 有正贡献, 但 stylize_preserve_id 反向掉, 且 accessory / body / face / hair / other_human / multi_person / pose_action / stylize_symbolic 全没治好 (accuracy ≤ 62.5%, FN 主导).

---

## MPF Classifier 输出统计

- 96 case × 平均 ~18 ROI (含 sub-ROI 扩张) → 总 1731 个 classification 判断
- **M (must-edit): 59.2%** (1025)
- **P (must-preserve): 40.6%** (702)
- **F (free): 0.2%** (4) ← Classifier 几乎从不判 F
- **all-F fallback triggered: 0/96 = 0%** (Classifier 从未系统性错回 all-F)
- **Sub-ROI expansion: 73/96 case (76%) 有子拆分, 总加 467 个 sub-ROI**
  - 平均每 case 从 ~5-6 ROI 膨胀到 ~11 ROI
  - 每个 sub-ROI 都要经过 Judge, 任一 P sub-ROI 判 violation 就 Router→fail

Detector vote-support (non-Loop-2, N=3):
- full (3/3): 39.4%
- partial (2/3): 22.7%
- solo (1/3): 37.9%

Solo 比例过高 (37.9%), 说明 Detector 采样噪声大, 但这与 P6.5 一致, 不是 MPF 引入的新问题.

---

## 失败模式诊断

### 主犯: FN 主导 (40 case = 76% 的错都是"过严")

只有 4 个 FP (漏 fail), 40 个 FN (GT=pass 被判 fail). 与 P6.5 无 MPF 时 39 FN 几乎一模一样, 说明:

**MPF classifier 没治住 FN 问题, 因为**:
1. **Sub-ROI 扩张放大了 P ROI 数量** (73/96 case 有扩张, 平均 +5 sub-ROI/case)
2. **P ROI 40.6%**, Router 里 preserve 规则是"any violation → fail", 概率上一个 P case 只要有一个 P ROI 被 Judge 判 violation 就翻盘
3. **单个 Judge 在 sub-ROI 上判 violation 的假阳率** 未变 (Judge 层没改), 但 MPF 把总 P ROI 数从 P6.5 的 ~5/case 拉到 ~7/case → false-violation 概率放大

具体 FN 高发 op:
- **stylize_preserve_id (4 FN)**: 4 个 case 都是 "转 anime/manga 保 identity". 转换本身发生了 (M 满足), 但 P classifier 拆出的 "identity/pose/style" sub-ROI 上 Judge 报违反 preserve → fail. GT 说这属于风格转换的正常代价, 应 pass.
- **accessory_edit (4 FN)**, **body_edit (4 FN)**, **stylize_symbolic (4 FN)**, **identity_swap (5 FN)**: 类似模式, DP4_preserve 是主 driver.
- **stylize_symbolic 3 severe FN** 全是 "转成 LEGO/Funko" case: Detector/Judge 判 "还没完全变成 LEGO 造型" 判 M no_change→fail. 但 GT=pass 说人类看是转过去的. 是 stylize 识别语义粒度不够.

### 次犯: FP (4 case, 漏 fail)

- multi_person_edit `gie_452001bcc46c137b`: "workshop → futuristic garage" 判 pass 但 GT=fail. Router 里 M 满足没触发别的 DP violation → 漏.
- pose_action `gie_a6037d2cc1fdbf20` & `pico_d96b2ada26b3df53`: 位置/relocate 类 fail 没检测到.
- stylize_preserve_id `pico_344515d5666278bc`: comic 转换 GT=fail 但判 pass.

FP 相对可控 (4 个), 不是核心问题.

---

## 与 wrong18 结果对照

wrong18 上 P6.6 clean = 12-14/18 波动 (67-78%). Train96 上 50%. 差距证明:
- **wrong18 采样噪声主导**, 单次 rerun 翻 2-3 case 就能造成假象 "P6.6 好"
- **Train96 (96-case) 才是真信号**, MPF 系统性地在过严一侧加噪
- HANDOFF 里的猜测 "P6.6 wrong18 = 66-78%" 是 wrong18 sample bias, 真跑上 96 case 无 P6.5 值

---

## Classifier 输出与结果的因果关系

**假说**: MPF Classifier 拆 sub-ROI 是 FN 的直接原因.

**证据**:
- 73/96 case (76%) 触发 sub-ROI 扩张, 加了 467 个新 ROI
- 40 FN case 里绝大多数 driver 是 DP4_preserve (~35/40)
- DP4_preserve 上 num_violations ≥ 1 就直接 min=6 或更低 → fail
- P ROI 40.6%, 平均 ~7 个 P ROI/case → 每 case 有 ~35% 概率至少一个 P ROI 被误判 violation (假设 Judge 单 P ROI 假阳率 ~5%)

**结论**: 不是 Classifier "prompt 不够严", 而是 **sub-ROI 拆分 × preserve any-violation Router 的组合放大了 Judge 的假阳率**.

---

## 决策

按 HANDOFF 决策矩阵, binary < 55% ⇒ **回退档位**.

**Recommendation**:

1. **不生产 P6.6 clean**. 回退到 v4.10 (70.7%) 作为当前 baseline.
2. **下一步方向选一 (按投入产出排)**:
   - **A. 关掉 sub-ROI 扩张, 只留 M/P/F 分类**. Classifier 输出 label 但不产生新 ROI; Judge 只跑原始 Detector ROI. 预期减少 40 FN 里 ~20 (来自 sub-ROI 层的 violation). 改动最小.
   - **B. Router 里 preserve 规则从 "any violation → fail" 改成 "majority violation → fail" 或 "score threshold ≥ 2 violations"**. 阻断单个 sub-ROI 假阳把整 case 拖 fail. 需要重跑验证阈值.
   - **C. Judge 层 mini-SOP 收紧 preserve 判据**: 让 Judge 在 P ROI 上 "假阳倾向" 减少. 最难, 需要 prompt 迭代.
   - **D. Classifier prompt 让 F 比例上去**: 目前 F=0.2%, 说明 Classifier 几乎从不判 free. 但风险是 F 判多了 → FP 上去.
3. **不再动 SOP Detector 层**. SOP Patch B 已证网负; SOP 增改在 wrong18 上不可靠.

推荐先做 **A** (最小改动, 直接验假说): 关 sub-ROI 扩张, 保 MPF label 只做 Router gating. 预计 P6.6 变成 P6.7 干净版 binary ~65-70% (超 P6.5, 但仍差 v4.10). 若 A 不够再叠 B.

---

## 附: 96-case FN case 列表 (供后续针对性调优)

见 `/tmp/eval_train96_p6_6.txt` 完整表. 主要 driver:
- DP4_preserve FN: ~25 case (accessory / body / hair / clothing / identity_swap / face / other_human)
- DP1_execution FN: ~8 case (stylize_symbolic Lego/Funko + face_edit smile 类 subtle-change)
- DP6_spatial FN: ~4 case (multi_person_edit / pose_action)
- DP8_stylize FN: ~3 case (stylize_preserve_id)

---

## Files

- Input: `rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl` (96 case, task_context=precision_edit)
- P6.5 baseline backup: `rounds/round3/v5_train96.jsonl.p6_5.bak` (2.4MB)
- P6.6 run output: `rounds/round3/v5_train96.jsonl` (this run)
- Full run log: `/tmp/train96_p6_6.log`
- Eval output: `/tmp/eval_train96_p6_6.txt`
