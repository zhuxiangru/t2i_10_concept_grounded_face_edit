# V8 H/E/P Refactor Plan

**创建时间**: 2026-09-14  
**目标**: 将 v7 的判断流程重构为 H/E/P 三维度评分系统，用于 RL rubric learning

---

## 一、命名规范

### 1.1 区域分类器（M/K/F）
在 `per_roi_verdicts` 中的 `_mpf_label` 字段：

- **M** = Modify（指令目标区域，应该修改）
- **K** = Keep（环境区域，应该保持不变）
- **F** = Free（无关区域，不关心）

> **重命名**: v7 的 `P` (Preserve) → v8 的 `K` (Keep)  
> 避免与最终打分的 P (Preservation) 混淆

### 1.2 最终评分维度（H/E/P）
输出的三个独立分数：

- **H** = Harmlessness（正确性，符合修改要求）
- **E** = Effectiveness（质量，好看、自然）
- **P** = Preservation（最小改动，精准不溢出）

---

## 二、为什么需要 v8

### 2.1 v7 的问题
- **太慢**: 完整 pipeline 包含多次 MLLM 调用（Detector N=3, Classifier, Judge 并行, Arbiter, Spatial Verifier, DP15）
- **单一 verdict**: 只输出 pass/fail，不适合 RL 的多维度优化
- **evidence 隐含**: H/E/P 信息分散在各个 phase，没有显式聚合

### 2.2 v8 的改进
1. **速度优化**: 保留核心判断逻辑，可选地跳过非必要阶段
2. **H/E/P 显式输出**: 每个样本输出三个独立分数
3. **分级筛选**: H 设合格线，过滤后按 E 和 P 排序

---

## 三、H/E/P 维度映射

### 3.1 H（正确性）Evidence

#### 来源
| Phase | Evidence | 作用 |
|-------|----------|------|
| A | `rois` | 检测需要检查的区域 |
| A.5 | `_mkf_label` (M/K/F) | 区分目标 vs 环境 |
| C | `verdict` (violation/authorized/no_change) | 每个 ROI 的判定 |
| C.5 | `change_type` (authorized_change/object_modified/...) | 细分变化类型 |
| C.5 | Op-specific overrides (Fix A/B/C) | 处理合理溢出 |
| C.6 | Authorization Arbiter | 因果必然性判断 |
| C.7 | Spatial Geometry Verifier | 像素级二次验证 |
| C.5 | `_routed_outcome` (pass/fail/skipped) | Router 映射结果 |
| D | `aggregated.verdict` | 最终综合判定 |

#### 计算公式（方案 C：分项合格制）
```python
def compute_H_score_detailed(per_roi_verdicts, aggregated):
    M_rois = [r for r in per_roi_verdicts if r.get("_mkf_label") == "M"]
    K_rois = [r for r in per_roi_verdicts if r.get("_mkf_label") == "K"]
    
    scores = {
        # 1. M 区域正确性（最重要）
        "M_correctness": (
            sum(1 for r in M_rois if r.get("_routed_outcome") == "pass") / len(M_rois)
            if M_rois else 1.0
        ),
        
        # 2. K 区域保持性
        "K_preservation": (
            sum(1 for r in K_rois if r.get("verdict") != "violation") / len(K_rois)
            if K_rois else 1.0
        ),
        
        # 3. 致命问题（一票否决）
        "no_fatal": 0.0 if aggregated.get("severity") == "fatal" else 1.0,
        
        # 4. 高置信度 violation
        "no_unresolved_violation": 1.0 if sum(
            1 for r in per_roi_verdicts
            if r.get("verdict", {}).get("verdict") == "violation" and
               r.get("verdict", {}).get("certainty") == "certain" and
               r.get("_routed_outcome") not in ["pass", "skipped_F"]
        ) == 0 else 0.0,
    }
    
    return scores

def check_H_qualification(scores, thresholds):
    """检查是否通过 H 合格线"""
    return (
        scores["M_correctness"] >= thresholds["M_min"] and
        scores["K_preservation"] >= thresholds["K_min"] and
        scores["no_fatal"] == 1.0 and
        scores["no_unresolved_violation"] >= thresholds["violation_tolerance"]
    )

# 综合分数（通过合格线后，用于精细排序）
def compute_H_overall(scores):
    return 0.7 * scores["M_correctness"] + 0.3 * scores["K_preservation"]
```

#### H 合格线（需标注数据标定）
```python
H_THRESHOLDS = {
    "M_min": 0.95,              # M 区域至多 1 个轻微瑕疵
    "K_min": 0.80,              # K 区域允许 20% 轻微污染
    "violation_tolerance": 1.0, # 零容忍高置信度 violation
}
```

---

### 3.2 E（质量）Evidence

#### 来源
| Phase | Evidence | 作用 |
|-------|----------|------|
| C | `visual_observation` | Judge 的文本观察（"distorted", "artifact", "unnatural"） |
| C | `certainty` (certain/plausible) | 判断清晰度（间接质量信号） |
| C.7 | Spatial Verifier | 几何扭曲（严重影响美观） |
| B | `cv2_stats.ssim_vs_baseline` | 异常偏离可能是伪影 |
| A | `stylize_hint` | 风格化是否自然 |
| C.5 | `change_type` ("global_tone_drift") | 系统性色调偏移 |
| **B+** | **清晰度** (新增) | Laplacian 方差检测模糊 |
| **B+** | **噪声** (新增) | 高频噪声估计 |
| **B+** | **纹理一致性** (新增) | Gabor 滤波器检测纹理不匹配 |
| **E** | **美学评估** (可选) | MLLM 主观打分 0-10 |

#### 计算公式
```python
def compute_E_score(per_roi_verdicts, quality_metrics, aesthetic_score=None):
    E = 1.0  # 满分开始
    
    # 负面信号扣分
    for r in per_roi_verdicts:
        obs = r.get("visual_observation", "").lower()
        if "distort" in obs or "artifact" in obs or "unnatural" in obs:
            E -= 0.15
        if r.get("_spatial_verdict") == "confirmed":
            E -= 0.2  # 几何扭曲严重
    
    # 质量指标扣分（新增）
    if quality_metrics.get("sharpness_degradation", 0) > 0.1:
        E -= 0.1  # 模糊
    if quality_metrics.get("noise_increase", 0) > 5.0:
        E -= 0.1  # 噪点
    if quality_metrics.get("texture_coherence", 1.0) < 0.7:
        E -= 0.15  # 纹理不一致
    
    # 美学加权（可选）
    if aesthetic_score is not None:
        E = 0.6 * E + 0.4 * (aesthetic_score / 10.0)
    
    return max(0, min(1.0, E))
```

#### 新增质量检测函数（Phase B+）
```python
def measure_sharpness(image):
    """清晰度：Laplacian 方差"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    return laplacian_var

def estimate_noise(image):
    """噪声：高频噪声估计"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    noise = cv2.absdiff(gray, blurred)
    return noise.std()

def check_texture_coherence(image, roi_bbox):
    """纹理一致性：Gabor 滤波器（可选，计算量大）"""
    roi = crop_by_bbox(image, roi_bbox)
    textures = apply_gabor_filters(roi)
    return textures.var()

def compute_quality_metrics(src_path, tgt_path):
    src = cv2.imread(src_path)
    tgt = cv2.imread(tgt_path)
    
    sharpness_src = measure_sharpness(src)
    sharpness_tgt = measure_sharpness(tgt)
    
    return {
        "sharpness_src": sharpness_src,
        "sharpness_tgt": sharpness_tgt,
        "sharpness_degradation": (sharpness_src - sharpness_tgt) / sharpness_src if sharpness_src > 0 else 0,
        "noise_level_src": estimate_noise(src),
        "noise_level_tgt": estimate_noise(tgt),
        "noise_increase": estimate_noise(tgt) - estimate_noise(src),
    }
```

---

### 3.3 P（最小改动）Evidence

#### 来源
| Phase | Evidence | 作用 |
|-------|----------|------|
| C.8 | DP15 `minimal_edit_score` | 全图改动范围（0-10） |
| B | `cv2_stats` (ssim, mse, changed_pixels_ratio) | 每个 ROI 的改动量 |
| C.5 | `change_type` (local_regen_noise vs object_modified) | 改动类型暗示范围 |
| - | 改动 ROI 数量 | 改动区域越少越好 |
| - | M 区域改动精准度 | M 区域虽然该改，但范围要小 |
| - | K 区域溢出 | K 区域 violation 直接扣 P 分 |

#### 计算公式
```python
def compute_P_score(per_roi_verdicts, tool_results):
    # 1. DP15 全图最小编辑分数（归一化到 0-1）
    dp15_rec = next((r for r in per_roi_verdicts 
                     if r.get("dp_category") == "DP15_minimal_edit"), None)
    if dp15_rec and dp15_rec.get("verdict"):
        p_dp15 = dp15_rec["verdict"].get("minimal_edit_score", 5.0) / 10.0
    else:
        p_dp15 = 0.5  # 默认中等
    
    # 2. 改动 ROI 数量（归一化）
    changed_rois = [r for r in per_roi_verdicts 
                    if r.get("verdict") and r["verdict"] != "no_change"]
    total_rois = len([r for r in per_roi_verdicts if r.get("bbox")])
    change_ratio = len(changed_rois) / total_rois if total_rois > 0 else 0
    p_roi_count = 1.0 - change_ratio  # 改得越少越好
    
    # 3. 每个 ROI 的改动量（平均 SSIM）
    ssim_scores = [r["cv2_stats"]["ssim"] for r in per_roi_verdicts 
                   if "cv2_stats" in r and "ssim" in r["cv2_stats"]]
    p_roi_ssim = sum(ssim_scores) / len(ssim_scores) if ssim_scores else 0.8
    
    # 4. K 区域溢出惩罚
    K_violations = sum(1 for r in per_roi_verdicts 
                       if r.get("_mkf_label") == "K" and 
                          r.get("verdict") == "violation")
    K_total = sum(1 for r in per_roi_verdicts if r.get("_mkf_label") == "K")
    K_violation_rate = K_violations / K_total if K_total > 0 else 0
    p_k_preserve = 1.0 - K_violation_rate
    
    # 加权平均
    P = (
        0.4 * p_dp15 +           # DP15 全图范围最重要
        0.2 * p_roi_count +      # ROI 数量
        0.2 * p_roi_ssim +       # 每个 ROI 精准度
        0.2 * p_k_preserve       # K 区域保持
    )
    
    return max(0, min(1.0, P))
```

---

## 四、实施计划

### Phase 1: 基础重命名（优先级：高）
**文件**: `src/tools/mpf_classifier.py` → `src/tools/mkf_classifier.py`

**改动**:
```python
# 旧
def classify_roi(...) -> Dict:
    return {"label": "M" | "P" | "F", ...}

# 新
def classify_roi(...) -> Dict:
    return {"label": "M" | "K" | "F", ...}
```

**影响范围**:
- `judge_one.py`: `_mpf_label` → `_mkf_label`
- `mpf_router.py` → `mkf_router.py`
- 所有使用 `_mpf_label` 的地方

**迁移策略**:
- 向后兼容：同时支持 `_mpf_label` 和 `_mkf_label`（读取时优先 `_mkf_label`）
- 输出时只写 `_mkf_label`

---

### Phase 2: H/E/P 聚合器（优先级：高）
**新文件**: `src/orchestrator/hep_aggregator.py`

```python
"""H/E/P 三维度聚合器

将 judge_one 的 per_roi_verdicts 聚合成 H/E/P 三个独立分数。
"""

def compute_H_score_detailed(per_roi_verdicts, aggregated):
    """计算 H 的分项分数"""
    # 见 3.1 节

def check_H_qualification(scores, thresholds):
    """检查是否通过 H 合格线"""
    # 见 3.1 节

def compute_H_overall(scores):
    """计算 H 综合分数（通过合格线后用于排序）"""
    # 见 3.1 节

def compute_E_score(per_roi_verdicts, quality_metrics, aesthetic_score=None):
    """计算 E 分数"""
    # 见 3.2 节

def compute_P_score(per_roi_verdicts, tool_results):
    """计算 P 分数"""
    # 见 3.3 节

def aggregate_hep(per_roi_verdicts, aggregated, quality_metrics, tool_results, 
                  thresholds=None, use_aesthetic=False):
    """主聚合函数"""
    if thresholds is None:
        thresholds = {
            "M_min": 0.95,
            "K_min": 0.80,
            "violation_tolerance": 1.0,
        }
    
    # H
    H_scores = compute_H_score_detailed(per_roi_verdicts, aggregated)
    H_qualified = check_H_qualification(H_scores, thresholds)
    H_overall = compute_H_overall(H_scores)
    
    # E
    E_score = compute_E_score(per_roi_verdicts, quality_metrics)
    
    # P
    P_score = compute_P_score(per_roi_verdicts, tool_results)
    
    return {
        "H": {
            "overall": H_overall,
            "qualified": H_qualified,
            "details": H_scores,
        },
        "E": {
            "score": E_score,
        },
        "P": {
            "score": P_score,
        },
    }
```

---

### Phase 3: E 增强（优先级：中）
**改动文件**: `judge_one.py` Phase B

```python
# 在 baseline 计算后加入（532 行附近）
try:
    quality_metrics = compute_quality_metrics(src_path, tgt_path)
except Exception as e:
    quality_metrics = {"error": str(e)}
    log(f"    quality_metrics failed: {e}")
```

**新文件**: `src/tools/quality_metrics.py`

```python
"""图像质量检测工具（cv2 based，无 MLLM 调用）"""

import cv2
import numpy as np

def measure_sharpness(image):
    # 见 3.2 节

def estimate_noise(image):
    # 见 3.2 节

def compute_quality_metrics(src_path, tgt_path):
    # 见 3.2 节
```

**可选**: Phase E 美学评估（需要 1 次 MLLM 调用）
```python
# 在 Phase C.8 (DP15) 后
if use_aesthetic_assessment:
    log("  Phase E: Aesthetic Quality Assessment...")
    # 见 3.2 节
```

---

### Phase 4: judge_one 输出扩展（优先级：高）
**改动文件**: `judge_one.py`

```python
# 在 return result 前加入
if use_hep_aggregation:
    hep_result = aggregate_hep(
        per_roi_verdicts=per_roi_verdicts,
        aggregated=aggregated,
        quality_metrics=quality_metrics,
        tool_results=result.get("tool_results", {}),
        thresholds=H_THRESHOLDS,
    )
    result["hep"] = hep_result
    
    # 向后兼容：保留旧的 aggregated
    result["aggregated"]["H_score"] = hep_result["H"]["overall"]
    result["aggregated"]["H_qualified"] = hep_result["H"]["qualified"]
    result["aggregated"]["E_score"] = hep_result["E"]["score"]
    result["aggregated"]["P_score"] = hep_result["P"]["score"]
```

**输出格式**:
```python
{
  "uid": "...",
  "per_roi_verdicts": [...],
  
  # 旧格式（保留兼容性）
  "aggregated": {
    "verdict": "pass",
    "severity": "minor",
    "min_score": -2,
    "min_score_dp": "DP4_preserve",
    # 新增字段
    "H_score": 0.95,
    "H_qualified": True,
    "E_score": 0.85,
    "P_score": 0.78,
  },
  
  # 新格式（详细）
  "hep": {
    "H": {
      "overall": 0.95,
      "qualified": True,
      "details": {
        "M_correctness": 1.0,
        "K_preservation": 0.85,
        "no_fatal": 1.0,
        "no_unresolved_violation": 1.0,
      }
    },
    "E": {
      "score": 0.85,
    },
    "P": {
      "score": 0.78,
    },
  },
  
  # 质量指标（新增）
  "quality_metrics": {
    "sharpness_degradation": 0.06,
    "noise_increase": 2.3,
  },
}
```

---

## 五、使用流程

### 5.1 分级筛选
```python
def filter_candidates_hep(candidates):
    """H → E → P 分级筛选"""
    
    # Step 1: H 合格线过滤
    H_qualified = [c for c in candidates if c["hep"]["H"]["qualified"]]
    print(f"H 筛选: {len(candidates)} → {len(H_qualified)} 合格")
    
    # Step 2: 按 E 排序（可选）
    if use_E_ranking:
        E_sorted = sorted(H_qualified, key=lambda x: x["hep"]["E"]["score"], reverse=True)
        top_E = E_sorted[:top_k_E]
    else:
        top_E = H_qualified
    
    # Step 3: 按 P 排序
    P_sorted = sorted(top_E, key=lambda x: x["hep"]["P"]["score"], reverse=True)
    
    return P_sorted[0] if P_sorted else None
```

### 5.2 Rubric Learning
```python
# 1. 标注 10 个例子
annotations = []
for sample in samples:
    result = judge_one(...)
    # 人工标注
    H_human = input(f"H score (0-1): ")
    E_human = input(f"E score (0-1): ")
    P_human = input(f"P score (0-1): ")
    annotations.append({
        "result": result,
        "H_human": H_human,
        "E_human": E_human,
        "P_human": P_human,
    })

# 2. 学习 rubric
def rubric_model(result):
    # 基于 result["hep"] 预测人类分数
    H_pred = predict_H(result["hep"]["H"]["details"])
    E_pred = predict_E(result["per_roi_verdicts"], result["quality_metrics"])
    P_pred = predict_P(result["per_roi_verdicts"], result["hep"]["P"])
    return (H_pred, E_pred, P_pred)

# 3. 用于 RL
def rl_reward(generated_image):
    result = judge_one(generated_image, ...)
    H, E, P = rubric_model(result)
    
    # 分级筛选：H 必须过线
    if H < H_THRESHOLD:
        return -1.0  # 拒绝
    
    # 在 H 合格的基础上，奖励 E 和 P
    reward = 0.5 * E + 0.5 * P
    return reward
```

---

## 六、验证计划

### 6.1 单元测试
```python
# tests/test_hep_aggregator.py
def test_compute_H_score():
    # Mock per_roi_verdicts
    verdicts = [
        {"_mkf_label": "M", "_routed_outcome": "pass"},
        {"_mkf_label": "M", "_routed_outcome": "pass"},
        {"_mkf_label": "K", "verdict": "no_change"},
    ]
    scores = compute_H_score_detailed(verdicts, {"severity": "minor"})
    assert scores["M_correctness"] == 1.0
    assert scores["K_preservation"] == 1.0
    assert scores["no_fatal"] == 1.0

def test_H_qualification():
    scores = {
        "M_correctness": 0.95,
        "K_preservation": 0.80,
        "no_fatal": 1.0,
        "no_unresolved_violation": 1.0,
    }
    thresholds = {"M_min": 0.95, "K_min": 0.80, "violation_tolerance": 1.0}
    assert check_H_qualification(scores, thresholds) == True
```

### 6.2 集成测试
```python
# test_v8_integration.py
def test_judge_one_hep_output():
    result = judge_one(
        uid="test_001",
        src_path="...",
        tgt_path="...",
        instruction="...",
        use_hep_aggregation=True,
    )
    
    # 检查新字段
    assert "hep" in result
    assert "H" in result["hep"]
    assert "E" in result["hep"]
    assert "P" in result["hep"]
    assert result["hep"]["H"]["overall"] >= 0
    assert result["hep"]["H"]["overall"] <= 1
```

### 6.3 对比测试（v7 vs v8）
```python
# 在 10 个测试样本上对比
for sample in test_samples:
    v7_result = judge_one_v7(sample)
    v8_result = judge_one_v8(sample)
    
    # v7 的 aggregated.verdict 应该与 v8 的 H_qualified 一致
    v7_pass = (v7_result["aggregated"]["verdict"] == "pass")
    v8_pass = v8_result["hep"]["H"]["qualified"]
    
    assert v7_pass == v8_pass, f"不一致: {sample['uid']}"
```

---

## 七、性能优化

### 7.1 可选阶段
为了加速，某些阶段可以跳过：

```python
judge_one(
    ...,
    use_enhanced_tools=False,      # 跳过 Phase B 的 alignment/viz/signals
    use_roi_refinement=False,      # 跳过 Phase B.5 的 ROI refinement
    use_aesthetic_assessment=False, # 跳过 Phase E 的美学评估
)
```

### 7.2 批量模式
```python
def judge_batch_hep(samples, max_workers=4):
    """并行处理多个样本"""
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(judge_one, **s): s for s in samples}
        results = []
        for fu in futures:
            try:
                results.append(fu.result())
            except Exception as e:
                print(f"Error: {e}")
        return results
```

---

## 八、下一步

### 立即执行（本窗口）
1. ✅ 创建 v8 目录
2. ✅ 创建本文档

### 新窗口执行
1. **Phase 1**: M/P/F → M/K/F 重命名
   - 重命名 `mpf_classifier.py` → `mkf_classifier.py`
   - 全局替换 `_mpf_label` → `_mkf_label`
   - 向后兼容处理

2. **Phase 2**: 创建 `hep_aggregator.py`
   - 实现 `compute_H_score_detailed()`
   - 实现 `compute_E_score()`
   - 实现 `compute_P_score()`
   - 实现 `aggregate_hep()`

3. **Phase 3**: E 增强
   - 创建 `quality_metrics.py`
   - 在 `judge_one.py` Phase B 加入质量检测

4. **Phase 4**: 输出扩展
   - 修改 `judge_one.py` 返回值
   - 添加 `hep` 字段

5. **Phase 5**: 测试验证
   - 单元测试
   - 集成测试
   - v7 vs v8 对比

---

## 九、参考文档

- `RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md`: RL rubric 的原理说明
- `NEW_DP_WORKFLOW_DESIGN.md`: v7 的完整流程设计
- `CONTEXT_WINDOW_3_AGGREGATOR_HEP.md`: 旧版 HEP 聚合器（需更新）

---

**状态**: 📝 设计完成，待实施  
**负责人**: Claude  
**预计工期**: 2-3 个工作日
