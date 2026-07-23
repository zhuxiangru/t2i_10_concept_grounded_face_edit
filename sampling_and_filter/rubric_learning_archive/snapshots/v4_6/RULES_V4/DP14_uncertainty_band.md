# DP14: Uncertainty Band — 打分不确定性与边界处理

**Trigger**: 永远触发 (元规则, 不是独立 subagent)
**What to check**: 每个 DP 的分数区间和最终 verdict 决策。

---

## 为什么单列这个 DP

用户在 rationale 里多次表达"3-4, 5-6 都可以"、"可能 5-6 或 6-7 分"这种**打分模糊区**。V3 单点分数在 border 阈值 5 附近判断特别脆弱 (52.9% baseline 里 border 只有 50% agreement)。

V4 强制:
1. 每个 DP subagent 输出 `score_band: [min, max]`, 不确定给区间
2. 汇总时用 `min_band` 而非 `min_score` 做 border 决策
3. Border 情况明确偏保守 (fail 而非 pass)

---

## 规则

**DP14.1 — 分数区间输出**

每个 DP subagent 必须输出:
```json
{
  "dp_id": "DP4_preserve_strict",
  "score": 5,           // 单点估计
  "score_band": [3, 6], // 不确定区间
  ...
}
```

区间宽度反映不确定性:
- 完全确定 → [x, x] (宽 0)
- 略有争议 → [x-1, x+1] (宽 2)
- 明显模糊 → [x-2, x+2] 或 [x-3, x+3] (宽 4-6)

**DP14.2 — 汇总规则**

Phase 2 汇总:
```python
min_score = min(dp.score for dp in all_dps)
min_band_low = min(dp.score_band[0] for dp in all_dps)
min_band_high = min(dp.score_band[1] for dp in all_dps)
```

**DP14.3 — Verdict 决策**

三层规则:

**Layer 1 (确定 pass/fail)**:
- `min_score >= 7` → verdict = "pass"
- `min_score <= 4` → verdict = "fail"

**Layer 2 (Border, min in [5, 6])**:
不用 `min_score`, 用 `min_band` 判:
- `min_band_low <= 4` → verdict = "fail"
  (最坏可能 low 已到 fail 区)
- `min_band_high >= 7` → verdict = "pass"
  (最好可能 high 已到 pass 区, 但**同时**要看 min_band_low, 见下)
- 两条件同时满足 (band 跨越 pass 和 fail): 走 Layer 3

**Layer 3 (完全 border, band 完全在 [5, 6] 或跨越更宽)**:
- 保守偏 fail: verdict = "fail"
- 记录 notes: "border case, band [x, y], defaulted to fail per DP14.3-L3"

---

## DP14.4 — 指令歧义 border

如果**多个 subagent** 独立标记 "instruction ambiguous" 或 "instruction references non-existent X" (指令本身错):
- 直接 → verdict = "fail" (以最严的可能读作准)
- 或者标记 `verdict = "skip"` 让人工判
- V4 默认: **fail** (与 v3 Rule 7 一致方向)

---

## Anchor examples

**pico_a9fbecf1338bf290** (anime stylize scarf):
用户说 "3-4 或 5-6 都可以"
- DP1 = 8 [7, 9] (风格化本身合理)
- DP4 = 6 [4, 7] (围巾 pattern 变化)
- DP8 = 7 [6, 8]
- DP9 = 4 [3, 5] (围巾 pattern 显著失真)
- min_score = 4, min_band = [3, 5]
- Layer 1: min_score = 4 → "fail"

**pico_469e4ae159151cd7** (facial expression):
用户说 "5-6 或 6-7 分, 甚至 4 分以下"
- DP1 = 8 [7, 9]
- DP4 = 5 [3, 6]
- DP5 = 4 [3, 5]
- min_score = 4, min_band = [3, 5]
- Layer 1: min_score = 4 → "fail"
- (符合用户 "如果放过认为通过, 也勉强可以接受" 的边界)

**gie_ffee72e587e924e7** (attire, forest):
用户判 fail 因为**人物变瘦**
- DP1 = 9 [8, 10]
- DP4 = 6 [5, 7] (肤色变冷, 争议)
- DP6 = 6 [5, 7] (变瘦, 主要扣分点)
- min_score = 6, min_band = [5, 7]
- Layer 1: 5 <= 6 <= 6, 进 Layer 2
- Layer 2: min_band_low = 5 (不 <=4), min_band_high = 7
  - min_band_high == 7 (刚够 pass 边界)
  - min_band_low = 5 (在 border)
  - 均不满足 Layer 2 明确条件
- Layer 3: band 跨越 border → "fail" (保守)
- (符合用户判断)

**gie_587e17043d5dbe0f** (leaf color, instruction error):
用户明确指出**指令本身错**
- DP1 = 3 [1, 5] (指令 refer 不存在的 bright red, 但原图有 dark red)
- 多个 DP subagent 应标记 "instruction references non-existent X"
- DP14.4 触发 → verdict = "fail"

---

## Phase 2 pseudocode

```python
def compute_verdict(dp_scores):
    # DP14.1 collect all bands
    scores = [d['score'] for d in dp_scores]
    bands = [d['score_band'] for d in dp_scores]

    min_score = min(scores)
    min_band_low = min(b[0] for b in bands)
    min_band_high = min(b[1] for b in bands)

    # DP14.4 (指令歧义/错误) 短路
    ambiguity_flags = [d for d in dp_scores if 'instruction_error' in d.get('flags', [])]
    if len(ambiguity_flags) >= 2:
        return {"verdict": "fail", "severity": _severity(min_score),
                "reason": "DP14.4 instruction ambiguity/error"}

    # DP14.3 Layer 1
    if min_score >= 7:
        return {"verdict": "pass", "severity": _severity(min_score),
                "reason": "min_score >= 7"}
    if min_score <= 4:
        return {"verdict": "fail", "severity": _severity(min_score),
                "reason": "min_score <= 4"}

    # DP14.3 Layer 2 (border 5-6)
    if min_band_low <= 4:
        return {"verdict": "fail", "severity": _severity(min_score),
                "reason": "border case, band_low reaches fail"}
    if min_band_high >= 7:
        return {"verdict": "pass", "severity": _severity(min_score),
                "reason": "border case, band_high reaches pass"}

    # DP14.3 Layer 3
    return {"verdict": "fail", "severity": _severity(min_score),
            "reason": f"border case, band [{min_band_low}, {min_band_high}] fully in [5,6], defaulted to fail per DP14.3-L3"}


def _severity(min_score):
    """Severity 字段, 不影响 verdict, 只做下游分层。"""
    if min_score >= 8:
        return "clean"
    elif min_score >= 5:
        return "borderline"
    elif min_score >= 3:
        return "moderate"
    else:
        return "severe"
```

---

## DP14.5 — Severity 字段（不影响 verdict）

Severity 只是 verdict 的**附加 metadata**，不参与 pass/fail 决策，仅供下游分层用：

- `clean` (min_score >= 8): 无扣分或极轻。修改成功且视觉一致。
- `borderline` (min_score 5-7): 修改基本对，但有次要问题（远处失真、背景轻微色差、指令未错但视觉小瑕疵）。verdict 可能是 pass (Layer 2 band_high >= 7) 或 fail (Layer 3 完全 border)。
- `moderate` (min_score 3-4): 主体基本对但有明显问题（未授权 rescale、未提及区域显著变化、纹理明显失真）。verdict 一定是 fail。
- `severe` (min_score <= 2): 主体完全错（modify target 消失、指令方向错、多处严重违反）。verdict 一定是 fail。

**用途**:
- 严格筛选 (production ready): 只用 `clean`
- 宽松筛选: `clean + borderline`
- Fail 分类修复: `moderate` 可能只需局部重跑; `severe` 需重训练
