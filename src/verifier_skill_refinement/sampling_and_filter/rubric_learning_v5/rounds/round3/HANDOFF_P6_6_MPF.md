# v5 P6.6 Handoff — M/P/F Classifier + Router (直接生产模式)

**创建**: 2026-07-18 · **更新**: 2026-07-19 (已 wrong18 验证, SOP Patch B 撤回)
**目标**: 在 P6.5 之上加一层 M/P/F Classifier，把 ROI 按"必变/必保/自由"路由到不同 DP，
         切断 DP4/DP6/DP8 对整人/风格变换 op 的教条误报。
**验证目标**: train96 从 55.4% → 74~77% (超 v4.10 的 70.7% 才算真进步)
**执行路径**: 直接生产模式（不走 offline 中间验证），wrong18 sanity → train96 全跑

## 状态更新 (2026-07-19)

- ✅ MPF Classifier + DP-aware Router 已实施, wrong18 = **12-14/18** 采样波动范围
- ✅ 顽固 case `pico_8b68` 已归档不再优化 (Detector ROI 粒度问题)
- ❌ SOP Patch B (text/sign 强制拆 3 ROI) 试验后撤回 — wrong18 上 net -2, 治 gie_37cf
  但拖坏 3 个 GT=pass case
- 当前生产链 = P6.6 MPF (无 SOP Patch B), 准备上 train96

详见 memory `project_p66_current_state`.

---

## 背景：P6.5 在 train96 上的 15pp 回退

| 版本 | Binary | FP (漏 fail) | FN (过严) |
|---|---|---|---|
| v4.10 | 70.7% | 21 | 4 |
| **v5 P6.5** | **55.4%** | **2** | **39** |

诊断结论（跨 DP × op 交叉统计）：
- 整人/风格变换类 op（identity_swap 4/4, age_gender 5/5, stylize_preserve_id 4/4, stylize_symbolic 4/4, hair_edit 3/4）全部因为 DP4/DP6/DP8/DP1 **不看 instruction、按静态硬约束判决** 而误报
- **根因**：mini-SOP battery 假装自己维护"某维度必须保持"的静态约束，没人负责问"instruction 是不是明说要改这个维度"
- 详细统计见 `SOP_PATCH_CANDIDATES.md`

---

## 架构

**每个 ROI 在进 Judge 之前，先经 Classifier 打 M/P/F 标签。Sub-ROI 各自独立 Judge。**

```
Detector (Phase A, N=3 vote union)
    │
    ▼
per-ROI list
    │
    ▼  ← 新增
Classifier (per-ROI MLLM call, 并发 3)
    │  input: src, ROI bbox+label, instruction, task_context
    │  output: {label: M|P|F, reason, suggested_subrois?: [...]}
    │
    ├─ suggested_subrois 存在 → 拆分成子 ROI (parent bbox 共用, dimension 收敛)
    │
    ▼
Router:
    M → Judge 走 DP1_execution 判决语义 (M+no_change=fail)
    P → Judge 走 DP4_preserve / DP3_scope / DP7 判决语义
    F → 跳过 Judge (不产生 verdict)
    │
    ▼
Judge (Phase C) — 每 ROI/sub-ROI 独立调用 (生产模式)
    │  Sub-ROI 用 parent bbox 但 hypothesis 引导查该 dimension
    │
    ▼
Aggregator (Router 规则表锁定)
    │
    ▼
final verdict
```

---

## Q&A 签字记录（2026-07-18）

| Q | 决定 |
|---|---|
| Q1 复合 ROI 处理 | **(b) 拆 ROI**：Classifier 输出 `suggested_subrois` 让复合 face 拆成 style/identity 两条；**sub-ROI 各自独立 Judge**（生产模式） |
| Q2 F 定义 | 三来源（指令显式 / 指令可推测 / task_context 默认），**task_context 用硬映射表 + 未注册时自动扩表**；train96 用 STRICT |
| Q3 后验 override | Judge 后验 authorized 判决 **override** Classifier 的 P 先验分类（副产品豁免） |
| Q4 task_context 输入 | 从 `blinded_input_*.jsonl` 里加 `task_context` 字段透传；train96 默认 `precision_edit` |
| Q5 Classifier 权威 | 与 Detector 冲突时以 Classifier 为准 |
| Q6 并发 | Classifier 阶段并发 3（与 Detector N=3 一致） |
| Q7 Sub-ROI bbox | 共用原 ROI bbox，不做像素分割；hypothesis 里 narrow 到 dimension |
| Q8 执行路径 | **直接生产模式**（不走 offline 中间验证），思路统一 |
| Q9 dimension 词表 | **收敛到 5 个封闭词汇**：`style / identity / pose / content / structure` |
| Q10 sub-ROI 命名 | 统一格式 `"{parent_label} [{dimension}]"` |
| Q11 registry 并发 | `get_task_rules` 用 **double-check lock** 防重复 autogen |
| Q12 Classifier 失败 | fallback 到 `label=P`（保守走 preserve 检查） |

---

## Classifier 完整 prompt（spec）

新窗口按此 prompt 更新 `tools/mpf_classifier.py` 的 `_PROMPT_TEMPLATE`：

```
You are labeling a ROI before per-region checks in an image-edit
evaluation pipeline.

Task context: {task_id}
Task strictness rules:
{strictness_block}

Given the source image, an ROI (bbox + label), and the edit instruction,
decide the ROI's label:

  M (must-change): the instruction (or the task context) explicitly or
     implicitly requires this region to change in the target image.

  P (must-preserve): this region should look the same in tgt as in src.
     Default when no authorization is present.

  F (free): both "changed" and "unchanged" are acceptable. Authorization
     may come from:
       - instruction explicit permission
       - instruction implicit permission plausibly inferable given the
         task context
       - task context default tolerance for this region type
     Use F conservatively; default to P if unsure.

If the ROI has multiple attribute dimensions that would receive DIFFERENT
labels (e.g. a face where style/texture is M but identity/structure is P),
output a `suggested_subrois` array. Each sub-ROI keeps the same bbox but
narrows to a specific attribute dimension.

**Sub-ROI format (MANDATORY):**
- `sublabel`: use exactly `"{parent_label} [{dimension}]"`
- `dimension`: choose ONE from this closed vocabulary:
    - "style"     — visual style / texture / rendering / palette
    - "identity"  — recognizable identity, facial structure, distinguishing marks
    - "pose"      — body/head posture, gaze direction, orientation
    - "content"   — what object it is (semantic category / thing-ness)
    - "structure" — geometric / anatomical / physical structure

Examples (task_context = precision_edit, STRICT):

  instr: "Add sunglasses to the man"
    ROI "man's face" → M (target of accessory add)
    ROI "man's shirt" → P (not mentioned)

  instr: "Swap the knight with a clown"
    ROI "knight's helmet" → M (part of swapped subject)
    ROI "background lantern" → P (not part of swap)

  instr: "Convert to anime, preserving her identity"
    ROI "man's face" → suggested_subrois: [
      {"sublabel": "man's face [style]", "dimension": "style", "label": "M"},
      {"sublabel": "man's face [identity]", "dimension": "identity", "label": "P"}
    ]

  instr: "Change the man into a girl wearing a red dress"
    ROI "man's body" → M (whole subject transformation)
    ROI "background" → P

Current ROI to label:
  bbox_1000: {bbox}
  label: {label}
  Detector's dp_category hint: {dp_hint}

Instruction: {instruction}

Output JSON only:
{
  "label": "M" | "P" | "F",
  "reason": "one short sentence",
  "suggested_subrois": [ /* optional; omit if not needed */ ]
}
```

---

## Router 规则表（Aggregator 内部锁定）

| Classifier | Judge=violation | Judge=no_change | Judge=authorized | Judge=unverifiable |
|---|---|---|---|---|
| **M** | fail (方向错) | fail (该动没动) | pass | 保留待复查 (caveat) |
| **P** | fail (真违规) | pass | **pass (副产品豁免)** | 保留待复查 (caveat) |
| **F** | 不 Judge（无 verdict） | — | — | — |

**Safety fallback**：若一个 case 里 Classifier 把所有 ROI 都判 F（无 M 无 P），退回原 P6.5 无 gate 流程；打 `_mpf_fallback_all_f` 标记进 audit。

**未注册 task_context 处理**：调用 GPT-5.4 (text-only) 分析生成新条目 → 追加写入 registry → 之后统一使用。用 double-check lock 防并发 race。

---

## 治愈度预估

| Op 类别 | 治愈度 | 说明 |
|---|---|---|
| identity_swap | 4/4 | subject 内所有 ROI 判 M，DP4 不 fire |
| age_gender | 5/5 | 同上 |
| hair_edit | 3/4 | 主要 DP4 driver |
| stylize_preserve_id | 3~4/4 | 拆 face → style [M] + identity [P]；DP4/DP3 driver 治，DP8 内部误判仍需另修 |
| stylize_symbolic | 1~2/4 | DP4 driver 治；DP1 "没变到 LEGO" 的内部误判 Classifier 救不了 |
| body_edit / other_human | 各 1 | 主要 DP4 driver |

**乐观 17~20 case 可治** → train96 68~71/92 = **74~77%**，超 v4.10 (70.7%)。

**未治部分**（需要另外方案，非本次范围）：
- `stylize_preserve_id` DP8 "背景没跟着 stylize" 内部误判
- `stylize_symbolic` DP1 "没变成 LEGO" 内部实现度误判
- 需要单独改 dp8/dp1 mini-SOP

---

## 生产集成 spec（`judge_uid.py` 和 `aggregator.py` 修改点）

### `orchestrator/judge_uid.py` 修改

在 Phase A (detect_rois) 之后、Phase C (Judge loop) 之前插入 Classifier 阶段：

```python
from concurrent.futures import ThreadPoolExecutor
from rubric_learning_v5.tools.mpf_classifier import classify_roi, expand_subrois
from rubric_learning_v5.tools.mpf_router import route_verdict, all_f_fallback

# task_context 从 case 字段读，默认 precision_edit
task_context = case.get("task_context", "precision_edit")

# === Classifier 并发 ===
with ThreadPoolExecutor(max_workers=3) as ex:
    futures = [
        ex.submit(classify_roi,
                  src_path=src_path,
                  bbox=r["bbox"],
                  label=r.get("label", ""),
                  dp_hint=r.get("dp_category", "?"),
                  instruction=instruction,
                  task_context=task_context)
        for r in rois
    ]
    classify_results = [f.result() for f in futures]

# === Sub-ROI 展开 ===
expanded_rois = []
for parent_roi, cres in zip(rois, classify_results):
    expanded_rois.extend(expand_subrois(parent_roi, cres))

# === Safety fallback: all-F case ===
if all_f_fallback(expanded_rois):
    result["_mpf_fallback_all_f"] = True
    # 保持 P6.5 原流程：expanded_rois 视为 rois，全部走 Judge
    rois_to_judge = rois  # 原始 rois
else:
    rois_to_judge = expanded_rois

# === Phase C (Judge loop) — F 跳过, M/P 独立 Judge ===
per_roi_verdicts = []
for roi in rois_to_judge:
    if roi.get("_mpf_label") == "F":
        per_roi_verdicts.append({
            **roi_meta_only(roi),  # 保留 label/bbox/dp_category 供 audit
            "_routed_outcome": "skipped_F",
            "verdict": None,
        })
        continue

    # crop 用共享的 parent bbox（sub-ROI 也复用）
    src_crop = crop_by_bbox_1000(src_path, roi["bbox"], pad_ratio=0.30)
    tgt_crop = crop_by_bbox_1000(tgt_path, roi["bbox"], pad_ratio=0.30)
    stats = measure_pair(src_crop, tgt_crop, baseline=baseline)

    # 若是 sub-ROI，hypothesis 需要 dimension-aware 引导（见下）
    verdict = judge_crop(
        src_crop=src_crop, tgt_crop=tgt_crop,
        dp_category=roi["dp_category"],
        hypothesis=_build_hypothesis(roi),  # 见下
        label=roi.get("label"),
        instruction=instruction,
        cv2_stats=stats,
    )
    per_roi_verdicts.append({**roi_meta_only(roi), "verdict": verdict})

# === Aggregator: 用 Router 规则表把 verdict 映射后再聚合 ===
verdicts_for_agg = []
for r in per_roi_verdicts:
    if r.get("_mpf_label") == "F":
        continue  # F 不参与聚合
    routed = route_verdict(r["_mpf_label"], r.get("verdict"))
    r.update(routed)
    if routed["verdict"] is not None:
        verdicts_for_agg.append(r)

aggregated = aggregate(verdicts_for_agg)  # 现有 aggregator 不动
```

### `_build_hypothesis(roi)` — Sub-ROI dimension-aware 引导

新增 helper，若 roi 是 sub-ROI（有 `_mpf_dimension`），拼接 dimension 引导：

```python
def _build_hypothesis(roi: dict) -> str:
    base = roi.get("hypothesis", "")
    dim = roi.get("_mpf_dimension")
    if not dim:
        return base
    dim_hint = {
        "style":     "Focus ONLY on visual style / texture / rendering / palette. Identity, pose, and content are OUT OF SCOPE for this ROI.",
        "identity":  "Focus ONLY on recognizable identity, facial structure, distinguishing marks. Style, texture, and palette are OUT OF SCOPE.",
        "pose":      "Focus ONLY on body/head posture, gaze direction, orientation. Other dimensions are OUT OF SCOPE.",
        "content":   "Focus ONLY on WHAT the object is (semantic category). Style, pose, structure are OUT OF SCOPE.",
        "structure": "Focus ONLY on geometric / anatomical / physical structure. Style and identity are OUT OF SCOPE.",
    }.get(dim, "")
    return f"{base}\n\n[Dimension focus: {dim}] {dim_hint}"
```

### 新增文件 `tools/mpf_router.py`

抽出 Router 规则表和 fallback 判断为共享 module：

```python
"""Router: map (M/P/F label, Judge verdict) → final per-ROI outcome.

Shared by orchestrator (production) and apply_mpf_to_train96.py
(regression tool).
"""
from typing import Dict, List, Optional

def route_verdict(mpf_label: str, judge_verdict: Optional[Dict]) -> Dict:
    """Table-locked routing rules. See HANDOFF_P6_6_MPF.md."""
    if mpf_label == "F":
        return {"_routed_outcome": "skipped_F", "_routed_reason": "F: no judge needed",
                "verdict": None}
    if not judge_verdict or not isinstance(judge_verdict, dict):
        return {"_routed_outcome": "caveat", "_routed_reason": "no judge output",
                "verdict": judge_verdict}
    v = judge_verdict.get("verdict")
    if mpf_label == "M":
        if v == "authorized":
            return {"_routed_outcome": "pass", "_routed_reason": "M+authorized",
                    "verdict": judge_verdict}
        if v == "no_change":
            return {"_routed_outcome": "fail", "_routed_reason": "M+no_change: 该动没动",
                    "verdict": judge_verdict}
        if v == "violation":
            return {"_routed_outcome": "fail", "_routed_reason": "M+violation: 方向错",
                    "verdict": judge_verdict}
        return {"_routed_outcome": "caveat", "_routed_reason": f"M+{v}",
                "verdict": judge_verdict}
    if mpf_label == "P":
        if v == "no_change":
            return {"_routed_outcome": "pass", "_routed_reason": "P+no_change",
                    "verdict": judge_verdict}
        if v == "authorized":
            # KEY RULE: Judge 后验 override Classifier 先验
            return {"_routed_outcome": "pass",
                    "_routed_reason": "P+authorized: 副产品豁免 (Judge override)",
                    "verdict": judge_verdict}
        if v == "violation":
            return {"_routed_outcome": "fail", "_routed_reason": "P+violation",
                    "verdict": judge_verdict}
        return {"_routed_outcome": "caveat", "_routed_reason": f"P+{v}",
                "verdict": judge_verdict}
    return {"_routed_outcome": "caveat", "_routed_reason": f"unknown label {mpf_label}",
            "verdict": judge_verdict}

def all_f_fallback(expanded_rois: List[Dict]) -> bool:
    """True iff all ROIs classified F (safety fallback trigger)."""
    labels = {r.get("_mpf_label") for r in expanded_rois}
    return labels == {"F"} or len(labels) == 0
```

### `tools/task_context_registry.py` 修改

在 `get_task_rules()` 里改成 **double-check lock** 模式（防 CASE_WORKERS 并发下重复 autogen）：

```python
def get_task_rules(task_id: str, allow_autogen: bool = True) -> Dict:
    reg = _load()
    if task_id in reg:
        return reg[task_id]
    if not allow_autogen:
        raise KeyError(f"task_context '{task_id}' not registered")
    with _lock:
        reg = _load()  # double-check inside critical section
        if task_id in reg:
            return reg[task_id]
        entry = _autogen_entry(task_id, reg)
        entry.setdefault("created_by", "auto")
        entry.setdefault("created_at", datetime.utcnow().date().isoformat())
        reg[task_id] = entry
        _save(reg)
        return entry
```

### `scripts/apply_mpf_to_train96.py` 定位调整

**降级为"回归验证工具"**（不作为主验证路径）。在文件头 docstring 加：

```
NOTE: This is a REGRESSION TOOL, not the primary validation path.
Because Judge already ran once on parent ROIs, sub-ROI here reuses
parent verdict (lossy — sub-ROI dimension hint doesn't get its own
Judge look). Primary validation goes through the integrated pipeline
(judge_uid.py) with fresh sub-ROI Judge calls. Use this script only for
quick regression checks when tweaking Classifier prompt.
```

保持 `expand_subrois` 逻辑不动，但**在 offline 模式下不生成 sub-ROI**（改 `expand_subrois` 有 flag，或 offline 处理时忽略 `suggested_subrois`）。生产 pipeline 走独立 Judge。

---

## 交付文件清单

| 文件 | 状态 | 用途 |
|---|---|---|
| `rounds/round3/HANDOFF_P6_6_MPF.md`（本文档） | ✅ 已更新 | 主设计 + 集成 spec |
| `rounds/round3/EXECUTION_CHECKLIST_P6_6.md` | ✅ 已更新 | 6 步执行清单（直接生产模式） |
| `tools/task_context_registry.json` | ✅ 已交付 | 初始 `precision_edit` 条目 |
| `tools/task_context_registry.py` | ⚠️ 骨架，需按 spec 加 double-check lock | 表管理 + autogen |
| `tools/mpf_classifier.py` | ⚠️ 骨架，需按 spec 更新 prompt (sub-ROI 格式) | Classifier |
| `tools/mpf_router.py` | ❌ 未创建，按 spec 新建 | Router 规则表 |
| `scripts/apply_mpf_to_train96.py` | ⚠️ 骨架，需加 "regression tool" docstring | 回归工具（非主验证） |
| `orchestrator/judge_uid.py` | ❌ 未改，按 spec 加 Classifier + Router 集成 | 主 pipeline |
| `orchestrator/aggregator.py` | ✅ 无需改（Router 在 mpf_router.py，aggregator 只吃 verdict） | 保持现状 |

---

## 执行入口

新窗口 prompt:

> 读 `sampling_and_filter/rubric_learning_v5/rounds/round3/HANDOFF_P6_6_MPF.md` 和
> `EXECUTION_CHECKLIST_P6_6.md`。按 checklist 顺序落地 M/P/F Classifier + Router，
> **直接生产模式**（Detector → Classifier → Sub-ROI 独立 Judge → Router → Aggregator）。
> Step 1 sanity → Step 4 wrong18 sanity → Step 5 train96 全跑。别跳步、别改 shortcut。
> 数据说话，治不了的 op 老实承认。
