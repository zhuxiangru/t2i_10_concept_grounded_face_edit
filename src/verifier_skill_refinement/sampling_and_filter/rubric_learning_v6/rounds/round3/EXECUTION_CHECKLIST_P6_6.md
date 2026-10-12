# v5 P6.6 M/P/F Execution Checklist (直接生产模式)

**目标**: 在新窗口按序完成 M/P/F Classifier + Router 的**生产集成**与 wrong18/train96 验证。
**Baseline**: v5 P6.5 train96 = 55.4% (需超过 v4.10 = 70.7%)
**路径**: 直接生产模式（不走 offline 中间验证），思路统一。

---

## Step 0 — 环境 & 必读（5 min）

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter
```

必读文档（都在 `rounds/round3/`）:
1. `HANDOFF_P6_6_MPF.md` — 主设计 + 12 条 Q&A 决定 + 生产集成 spec
2. `SOP_PATCH_CANDIDATES.md` — 5 类失败模式来源
3. `wrong18_review_20260718.md` — 用户 review 归纳

**当前状态**（骨架已在，需按 HANDOFF spec 完成 5 个 code 改动）:

| 文件 | 状态 |
|---|---|
| `tools/task_context_registry.json` | ✅ 完成 |
| `tools/task_context_registry.py` | ⚠️ 需加 double-check lock（HANDOFF 里有 spec） |
| `tools/mpf_classifier.py` | ⚠️ 需更新 prompt sub-ROI 格式（HANDOFF 里有 spec） |
| `tools/mpf_router.py` | ❌ 需新建（HANDOFF 里有完整代码） |
| `scripts/apply_mpf_to_train96.py` | ⚠️ 需加 "regression tool only" docstring |
| `orchestrator/judge_uid.py` | ❌ 需加 Classifier + Router 集成（HANDOFF 里有代码） |

---

## Step 1 — 落地 5 个 code 改动（30 min）

按 HANDOFF 的 spec 一次改到位（**不要拆多轮验证**）：

### 1.1 `tools/task_context_registry.py`
把 `get_task_rules()` 改成 double-check lock 版（HANDOFF § "生产集成 spec" 里有代码）。

### 1.2 `tools/mpf_classifier.py`
更新 `_PROMPT_TEMPLATE` 的 sub-ROI 例子 → 统一 `"{parent} [{dimension}]"` 格式，dimension 收敛到 5 词封闭词表 (`style/identity/pose/content/structure`)。HANDOFF § "Classifier 完整 prompt" 里有完整 prompt。

### 1.3 `tools/mpf_router.py`（新建）
按 HANDOFF § "新增文件 tools/mpf_router.py" 里的代码新建。包含 `route_verdict()` + `all_f_fallback()`。

### 1.4 `orchestrator/judge_uid.py`
按 HANDOFF § "orchestrator/judge_uid.py 修改" 里的 spec 集成 Classifier + Router。关键点：
- Classifier 并发 3
- Sub-ROI 展开后各自独立 crop + Judge
- Sub-ROI 的 hypothesis 用 `_build_hypothesis()` 加 dimension 引导
- Aggregator 前用 `route_verdict()` 映射 verdict
- Safety fallback: 全 F 时回退原流程

### 1.5 `scripts/apply_mpf_to_train96.py`
加 docstring 说明"回归工具、非主验证路径"。offline 模式不生成 sub-ROI（避免用 parent verdict 有损复用）。

---

## Step 2 — Classifier sanity check（10 min）

**目的**：确认 GPT-5.4 能正常返回合法 M/P/F JSON。

用 3 个 wrong18 case 手动跑一次 classifier：

```python
import sys; sys.path.insert(0, ".")
from rubric_learning_v5.tools.mpf_classifier import classify_roi

# gie_747c: multi_person_edit
r = classify_roi(
    src_path="<gie_747c src_path>",  # 从 v5_wrong18.jsonl 查
    bbox=[540, 0, 1000, 1000],
    label="right Giants player full body",
    dp_hint="DP3_scope",
    instruction="Relocate the football player on the left slightly to the right...",
    task_context="precision_edit",
)
print(r)
# 期望: label 合法 (M/P/F)，reason 是句子，可能有 suggested_subrois

# pico_e777: accessory_edit
r = classify_roi(...)
# 期望: 目标女性 face → suggested_subrois (style/identity)

# gie_37cf: body_edit + text
r = classify_roi(...)
# 期望: 目标手 → M, taxes 牌子 → P
```

3 个 case 全部返回合法 JSON → 通过。

---

## Step 3 — 补 task_context 字段到 blinded_input（5 min）

现有 `blinded_input_v4_10_train96.jsonl` 没有 `task_context` 字段。写个一次性脚本补上：

```python
import json, shutil
p = "rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl"
shutil.copy(p, p + ".pre_p6_6.bak")
lines = [json.loads(x) for x in open(p) if x.strip()]
for r in lines:
    r.setdefault("task_context", "precision_edit")
with open(p, "w") as f:
    for r in lines:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
```

同样处理 `blinded_input_v4_9_wrong18.jsonl`（wrong18 sanity 也要用 task_context）。

---

## Step 4 — wrong18 sanity check（~1.5h）

**目的**：确认集成没有 bug + 没有明显退步。wrong18 现在是 15/18 = 83.3%，能保住就 OK。

**关键**：wrong18 是历史 curated 集合，某些 case 可能因为 Classifier 判 F 而 tier 变化，但 binary 不应大跌。

```bash
# 备份现有 wrong18 结果
mv rubric_learning_v5/rounds/round3/v5_wrong18.jsonl \
   rubric_learning_v5/rounds/round3/v5_wrong18.jsonl.pre_p6_6.bak

# 跑集成后的 wrong18
nohup python3 -m rubric_learning_v5.scripts.run_wrong18 > /tmp/run_wrong18_p6_6.log 2>&1 &

# 跑完后 eval
python3 -m rubric_learning_v5.scripts.eval_wrong18_p6_4b
```

**阈值**:
- Binary ≥ 13/18 (72%) → 通过，进 Step 5
- Binary < 13/18 → **停**，检查 Classifier prompt / Router 规则，别去跑 train96 浪费 8h

**看的东西**:
- 5 个 GT=fail case 有没有 fail 到 (pico_e777, gie_37cf, gie_e74f, 等)
- 3 个原 pass 案例 (pico_8b68, gie_a38c, gie_6afb) 有没有翻错
- Classifier 输出：F 比例、Sub-ROI 触发情况

---

## Step 5 — train96 全跑（8-10h）

**成本估算**:
- Detector N=3: 3 call/case
- Classifier: ~10 call/case (每个 parent ROI 1 call)
- Judge: ~7-10 call/case (F 跳过，sub-ROI 独立跑)
- 总: ~2200 MLLM call / 96 case
- CASE_WORKERS=3, ~5-7 min/case × 96 / 3 ≈ **150-220 min** wall time
- Proxy 抖动可能拉到 8-10h

```bash
# 备份现有 train96 结果
mv rubric_learning_v5/rounds/round3/v5_train96.jsonl \
   rubric_learning_v5/rounds/round3/v5_train96.jsonl.p6_5.bak

# 跑集成后的 train96
nohup python3 -m rubric_learning_v5.scripts.run_train96 > /tmp/run_train96_p6_6.log 2>&1 &
```

Resume 已支持（run_train96.py 会跳过 jsonl 里已有 UID），Ctrl-C 断了直接再跑。

---

## Step 6 — 分析 & 决策（15 min）

跑完写 `scripts/eval_train96.py` 或复用现有 eval 出对比表：

```
                 P6.5 baseline    P6.6 MPF        Δ         v4.10 对照
binary           55.4%            ?               ?         70.7%
FN (过严)         39               ?               ?         4
FP (漏 fail)       2               ?               ?         21
```

**Per-op 拆解**（重点看 identity_swap / age_gender / stylize_*）:
```
op                       P6.5  P6.6  Δ    治愈度符合预期?
identity_swap            25%   ?     ?    预期 100%
age_gender               38%   ?     ?    预期 100%
stylize_preserve_id      50%   ?     ?    预期 75-100%
stylize_symbolic         43%   ?     ?    预期 25-50%
hair_edit                43%   ?     ?    预期 75%
```

**Classifier 输出统计**:
- F 比例 (期望 <15%，太高说明 STRICT 定义泄漏)
- Sub-ROI 触发比例 (预期 stylize_preserve_id 类高)
- all-F fallback 命中次数 (应该几乎为 0)

**决策矩阵**:

| binary 结果 | 动作 |
|---|---|
| ≥ 74% (达标) | 收工，写生产合并 patch + 归档 |
| 70.7~73% (超 v4.10) | 上生产（这是真进步），继续观察 stylize 类未治 case，考虑 DP8/DP1 单独 SOP 补丁 |
| 60~70% (改善但不够) | 分析 per-op 哪里没治，改 Classifier prompt 或加针对性 SOP 补丁，再跑一次 |
| < 60% (回退) | 检查 Router 规则表 bug + Classifier 输出分布，回退到 P6.5 |

---

## Step 7 — 归档 & handoff（10 min）

在 `rounds/round3/` 加：
- `RESULT_P6_6_TRAIN96.md` — 最终对比表 + per-op 分析 + Classifier 输出统计 + F/subroi 分布 + 决策记录
- 更新 `MEMORY.md` (Claude memory) 加一条：
  `[v5 P6.6 MPF (2026-07-XX)](project_p66_mpf_result.md) — train96 55.4% → XX%, per-op ...`

---

## 常见 pitfall 提醒

1. **Classifier 判 F 太宽** → 检查 registry 的 `precision_edit` 条目 `strictness_block` 是否完整传入 prompt；检查 prompt 有没有强调 "default P if unsure"

2. **Sub-ROI 展开后 hypothesis 没用 dimension 引导** → 检查 `_build_hypothesis()` 有没有正确加 dimension_hint

3. **all-F case 假 pass** → Safety fallback (`all_f_fallback`) 检查 `_mpf_fallback_all_f` 有没有正常打

4. **task_context_registry 并发写冲突** → double-check lock 已在 spec 里，落地时不要漏

5. **Sub-ROI 用同一 bbox 导致 crop 相同 Judge 输出相似** → 这是**特性不是 bug**：sub-ROI 靠 hypothesis 里的 dimension 引导让 Judge 视角切换。如果 Judge 完全无视 dimension hint，考虑加 sub-ROI 专用 mini-SOP fragment（后续优化，不是本次范围）

6. **Wrong18 sanity 通过但 train96 大跌** → 说明 Classifier 泛化差；spot-check 10 个 train96 case 的 Classifier 输出，找错误 pattern，改 few-shot 例子

---

## 决策原则

- **不加 shortcut rule**：Classifier 判错某 case，不要在 `route_verdict()` 里加 case-specific patch。修 Classifier prompt 或 SOP，不修 Router 表
- **verify before publish**：任何主 pipeline 修改后，wrong18 必须先过（≥ 13/18）
- **不改 P6.5 主 pipeline 逻辑**：Classifier 是"加一层"，不是"改 Detector/Judge"。Router 只在 aggregator 前映射 verdict，不改 aggregator 内部
- **数据说话**：MPF 治不了 stylize_symbolic DP1 就承认，写清楚，不硬凑

---

## 回退计划

若 Step 4 或 Step 5 发现严重回退：

1. **git revert** `judge_uid.py` 的 Classifier 集成（P6.6 → P6.5）
2. 保留 `mpf_classifier.py` / `mpf_router.py` / registry（不删，供后续再迭代）
3. 生产 pipeline 继续用 P6.5，直到定位问题

保护措施：Step 4 前 `git commit -am "checkpoint before P6.6 integration"`，方便回滚。
