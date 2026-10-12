# V8 Quick Start Guide

**目标**: 在新窗口快速上手 v8 H/E/P 重构

---

## 一、背景速览

### v7 → v8 核心变化

| 维度 | v7 | v8 |
|------|----|----|
| **区域分类** | M/P/F (Modify/Preserve/Free) | M/K/F (Modify/Keep/Free) |
| **最终评分** | `verdict: pass/fail` | `H/E/P: (0-1, 0-1, 0-1)` |
| **输出** | `aggregated.verdict` | `hep: {H, E, P}` |
| **用途** | 二元判断 | RL rubric learning |

### 为什么要 v8？
1. **v7 太慢**: 多次 MLLM 调用，不适合大批量 RL 训练
2. **单一 verdict 不够**: RL 需要多维度优化（正确性、质量、精准度）
3. **分级筛选**: H 过滤不合格 → E 选美观 → P 选改动最小

---

## 二、文件结构

```
rubric_learning_v8/
├── V8_HEP_REFACTOR_PLAN.md          # 详细设计文档（本指南的母文档）
├── V8_QUICK_START.md                # 本文件
├── src/
│   ├── orchestrator/
│   │   ├── judge_one.py             # 主流程（需改）
│   │   └── hep_aggregator.py        # 新增：H/E/P 聚合器
│   └── tools/
│       ├── mpf_classifier.py        # 旧：需重命名 → mkf_classifier.py
│       ├── mkf_classifier.py        # 新：M/K/F 分类器
│       ├── mpf_router.py            # 旧：需重命名 → mkf_router.py
│       ├── mkf_router.py            # 新：M/K/F 路由器
│       └── quality_metrics.py       # 新增：E 的质量检测
└── tests/
    ├── test_hep_aggregator.py       # 新增：H/E/P 单元测试
    └── test_v8_integration.py       # 新增：v7 vs v8 对比测试
```

---

## 三、实施步骤

### Step 1: 重命名 M/P/F → M/K/F

**目标**: 避免 Preserve (P) 与 Preservation (P) 混淆

**改动文件**:
1. `src/tools/mpf_classifier.py` → `src/tools/mkf_classifier.py`
2. `src/tools/mpf_router.py` → `src/tools/mkf_router.py`
3. `src/orchestrator/judge_one.py` (全局替换)

**具体操作**:
```bash
cd rubric_learning_v8

# 1. 复制 + 重命名
cp src/tools/mpf_classifier.py src/tools/mkf_classifier.py
cp src/tools/mpf_router.py src/tools/mkf_router.py

# 2. 在新文件里全局替换
# mkf_classifier.py 内:
#   - 函数名保持不变（classify_roi, classify_rois_batch）
#   - 返回值的 label 保持 "M"/"P"/"F"（暂不改，Phase 4 再改）
#   - 注释里的 "P (Preserve)" → "K (Keep)"

# 3. 在 judge_one.py 里:
#   - import mpf_classifier → import mkf_classifier（保留旧 import 向后兼容）
#   - "_mpf_label" → "_mkf_label"（向后兼容：读取时都检查）
#   - "_mpf_reason" → "_mkf_reason"
#   - "_mpf_dimension" → "_mkf_dimension"
#   - "_mpf_parent_label" → "_mkf_parent_label"
#   - "_mpf_fallback_all_f" → "_mkf_fallback_all_f"
#   - "CLASSIFIER_WORKERS" 保持不变
```

**向后兼容处理**:
```python
# judge_one.py 读取时
def get_mkf_label(roi):
    """向后兼容读取 M/K/F 标签"""
    return roi.get("_mkf_label") or roi.get("_mpf_label")
```

---

### Step 2: 创建 H/E/P 聚合器

**新文件**: `src/orchestrator/hep_aggregator.py`

**从设计文档复制**:
- 打开 `V8_HEP_REFACTOR_PLAN.md`
- 找到 "Phase 2: H/E/P 聚合器"
- 复制完整代码到 `hep_aggregator.py`

**核心函数**:
```python
def compute_H_score_detailed(per_roi_verdicts, aggregated):
    """计算 H 的分项分数"""
    # M 正确性 + K 保持性 + 致命问题 + 未解决 violation
    return {
        "M_correctness": ...,
        "K_preservation": ...,
        "no_fatal": ...,
        "no_unresolved_violation": ...,
    }

def check_H_qualification(scores, thresholds):
    """检查是否通过 H 合格线"""
    return scores["M_correctness"] >= thresholds["M_min"] and ...

def compute_E_score(per_roi_verdicts, quality_metrics, aesthetic_score=None):
    """计算 E 分数（质量）"""
    # 从 visual_observation 提取负面信号 + 质量指标扣分
    return E  # 0-1

def compute_P_score(per_roi_verdicts, tool_results):
    """计算 P 分数（最小改动）"""
    # DP15 + ROI 数量 + SSIM + K 区域溢出
    return P  # 0-1

def aggregate_hep(per_roi_verdicts, aggregated, quality_metrics, tool_results, thresholds=None):
    """主聚合函数"""
    return {
        "H": {"overall": ..., "qualified": ..., "details": ...},
        "E": {"score": ...},
        "P": {"score": ...},
    }
```

**测试**:
```bash
# 创建测试文件
cat > tests/test_hep_aggregator.py << 'EOF'
import sys
sys.path.insert(0, '/path/to/rubric_learning_v8')

from src.orchestrator.hep_aggregator import *

def test_H_score():
    verdicts = [
        {"_mkf_label": "M", "_routed_outcome": "pass"},
        {"_mkf_label": "K", "verdict": "no_change"},
    ]
    scores = compute_H_score_detailed(verdicts, {"severity": "minor"})
    print(scores)
    assert scores["M_correctness"] == 1.0

if __name__ == "__main__":
    test_H_score()
    print("✅ H score test passed")
EOF

python tests/test_hep_aggregator.py
```

---

### Step 3: E 增强（质量检测）

**新文件**: `src/tools/quality_metrics.py`

```python
"""图像质量检测工具（cv2 based，无 MLLM 调用）"""
import cv2
import numpy as np

def measure_sharpness(image):
    """清晰度：Laplacian 方差（高 = 清晰，低 = 模糊）"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    return laplacian_var

def estimate_noise(image):
    """噪声：高频噪声估计（高 = 噪点多）"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    noise = cv2.absdiff(gray, blurred)
    return float(noise.std())

def compute_quality_metrics(src_path, tgt_path):
    """计算 src 和 tgt 的质量指标"""
    src = cv2.imread(src_path)
    tgt = cv2.imread(tgt_path)
    
    if src is None or tgt is None:
        return {"error": "Failed to load images"}
    
    sharpness_src = measure_sharpness(src)
    sharpness_tgt = measure_sharpness(tgt)
    noise_src = estimate_noise(src)
    noise_tgt = estimate_noise(tgt)
    
    return {
        "sharpness_src": float(sharpness_src),
        "sharpness_tgt": float(sharpness_tgt),
        "sharpness_degradation": float((sharpness_src - sharpness_tgt) / sharpness_src) if sharpness_src > 0 else 0.0,
        "noise_level_src": float(noise_src),
        "noise_level_tgt": float(noise_tgt),
        "noise_increase": float(noise_tgt - noise_src),
    }
```

**集成到 judge_one.py**:
```python
# 在 Phase B（baseline 计算后，约 532 行）
from src.tools.quality_metrics import compute_quality_metrics

# 在 baseline = compute_baseline_stats(...) 后加入
try:
    quality_metrics = compute_quality_metrics(src_path, tgt_path)
    log(f"    quality: sharpness_deg={quality_metrics.get('sharpness_degradation', 0):.2f}, "
        f"noise_inc={quality_metrics.get('noise_increase', 0):.1f}")
except Exception as e:
    quality_metrics = {"error": str(e)}
    log(f"    quality_metrics failed: {e}")
```

---

### Step 4: 扩展 judge_one 输出

**改动文件**: `src/orchestrator/judge_one.py`

**在函数签名加参数**:
```python
def judge_one(
    ...,
    use_hep_aggregation: bool = True,  # 新增
    H_thresholds: Optional[Dict] = None,  # 新增
):
```

**在 return result 前加入**:
```python
# 在 result = {...} 定义完成后，return 前
if use_hep_aggregation:
    from src.orchestrator.hep_aggregator import aggregate_hep
    
    if H_thresholds is None:
        H_thresholds = {
            "M_min": 0.95,
            "K_min": 0.80,
            "violation_tolerance": 1.0,
        }
    
    hep_result = aggregate_hep(
        per_roi_verdicts=per_roi_verdicts,
        aggregated=aggregated,
        quality_metrics=quality_metrics,
        tool_results=result.get("tool_results", {}),
        thresholds=H_thresholds,
    )
    
    result["hep"] = hep_result
    
    # 向后兼容：在旧 aggregated 里加字段
    result["aggregated"]["H_score"] = hep_result["H"]["overall"]
    result["aggregated"]["H_qualified"] = hep_result["H"]["qualified"]
    result["aggregated"]["E_score"] = hep_result["E"]["score"]
    result["aggregated"]["P_score"] = hep_result["P"]["score"]

# 加入 quality_metrics
result["quality_metrics"] = quality_metrics

return result
```

---

### Step 5: 测试验证

**集成测试**:
```python
# test_v8_integration.py
import sys
sys.path.insert(0, '/path/to/rubric_learning_v8')

from src.orchestrator.judge_one import judge_one

def test_hep_output():
    result = judge_one(
        uid="test_v8_001",
        op="identity_swap",
        instruction="Change person A to person B",
        src_path="/path/to/src.jpg",
        tgt_path="/path/to/tgt.jpg",
        detector_engine="gemini-2.0-flash-exp",
        classifier_engine="gemini-2.0-flash-exp",
        judge_engine="gemini-2.0-flash-exp",
        arbiter_engine="gemini-2.0-flash-exp",
        verifier_engine="gemini-2.0-flash-exp",
        use_hep_aggregation=True,
        verbose=True,
    )
    
    # 检查新字段
    assert "hep" in result, "Missing 'hep' field"
    assert "H" in result["hep"], "Missing H in hep"
    assert "E" in result["hep"], "Missing E in hep"
    assert "P" in result["hep"], "Missing P in hep"
    
    print(f"✅ H: {result['hep']['H']['overall']:.2f} (qualified={result['hep']['H']['qualified']})")
    print(f"✅ E: {result['hep']['E']['score']:.2f}")
    print(f"✅ P: {result['hep']['P']['score']:.2f}")
    
    return result

if __name__ == "__main__":
    result = test_hep_output()
```

---

## 四、使用示例

### 4.1 单样本评分
```python
from src.orchestrator.judge_one import judge_one

result = judge_one(
    uid="sample_001",
    op="identity_swap",
    instruction="Change the person's identity to look like celebrity X",
    src_path="/data/src/001.jpg",
    tgt_path="/data/tgt/001.jpg",
    detector_engine="gemini-2.0-flash-exp",
    classifier_engine="gemini-2.0-flash-exp",
    judge_engine="gemini-2.0-flash-exp",
    arbiter_engine="gemini-2.0-flash-exp",
    verifier_engine="gemini-2.0-flash-exp",
    use_hep_aggregation=True,
)

# 提取 H/E/P
H = result["hep"]["H"]["overall"]
E = result["hep"]["E"]["score"]
P = result["hep"]["P"]["score"]
H_qualified = result["hep"]["H"]["qualified"]

print(f"H={H:.2f} (qualified={H_qualified}), E={E:.2f}, P={P:.2f}")
```

### 4.2 批量筛选
```python
from concurrent.futures import ThreadPoolExecutor

def judge_batch(samples, max_workers=4):
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(judge_one, **s): s for s in samples}
        results = []
        for fu in futures:
            try:
                results.append(fu.result())
            except Exception as e:
                print(f"Error: {e}")
        return results

# H → E → P 筛选
candidates = judge_batch(samples)

# Step 1: H 过滤
H_qualified = [c for c in candidates if c["hep"]["H"]["qualified"]]
print(f"H 筛选: {len(candidates)} → {len(H_qualified)}")

# Step 2: E 排序（取前 10）
E_sorted = sorted(H_qualified, key=lambda x: x["hep"]["E"]["score"], reverse=True)
top_E = E_sorted[:10]

# Step 3: P 排序（取最小改动）
P_sorted = sorted(top_E, key=lambda x: x["hep"]["P"]["score"], reverse=True)
best = P_sorted[0]

print(f"最佳候选: {best['uid']}, H={best['hep']['H']['overall']:.2f}, "
      f"E={best['hep']['E']['score']:.2f}, P={best['hep']['P']['score']:.2f}")
```

### 4.3 Rubric Learning
```python
# 标注 10 个例子
annotations = []
for sample in samples[:10]:
    result = judge_one(**sample, use_hep_aggregation=True)
    
    # 人工标注
    print(f"\n{'='*60}")
    print(f"UID: {result['uid']}")
    print(f"自动评分: H={result['hep']['H']['overall']:.2f}, "
          f"E={result['hep']['E']['score']:.2f}, "
          f"P={result['hep']['P']['score']:.2f}")
    
    H_human = float(input("人工 H 分数 (0-1): "))
    E_human = float(input("人工 E 分数 (0-1): "))
    P_human = float(input("人工 P 分数 (0-1): "))
    
    annotations.append({
        "uid": result["uid"],
        "auto": result["hep"],
        "human": {"H": H_human, "E": E_human, "P": P_human},
    })

# 保存标注
import json
with open("hep_annotations.json", "w") as f:
    json.dump(annotations, f, indent=2)
```

---

## 五、调试技巧

### 5.1 检查 M/K/F 分类
```python
result = judge_one(...)

for i, roi in enumerate(result["per_roi_verdicts"]):
    mkf = roi.get("_mkf_label", roi.get("_mpf_label", "?"))
    print(f"ROI {i}: {mkf} | {roi.get('label')} | {roi.get('verdict')}")
```

### 5.2 查看 H 分项
```python
H_details = result["hep"]["H"]["details"]
print(f"M correctness: {H_details['M_correctness']:.2f}")
print(f"K preservation: {H_details['K_preservation']:.2f}")
print(f"No fatal: {H_details['no_fatal']}")
print(f"No unresolved violation: {H_details['no_unresolved_violation']}")
```

### 5.3 查看质量指标
```python
qm = result["quality_metrics"]
print(f"Sharpness degradation: {qm.get('sharpness_degradation', 0):.2f}")
print(f"Noise increase: {qm.get('noise_increase', 0):.1f}")
```

---

## 六、常见问题

### Q1: `_mkf_label` 和 `_mpf_label` 同时存在？
A: 向后兼容期间会同时写入。读取时优先 `_mkf_label`。

### Q2: H 合格线如何调整？
A: 在 `judge_one()` 调用时传入 `H_thresholds`:
```python
judge_one(..., H_thresholds={"M_min": 0.90, "K_min": 0.75, "violation_tolerance": 1.0})
```

### Q3: E 分数太低？
A: 检查 `quality_metrics` 和 `visual_observation`：
- `sharpness_degradation > 0.1` → 扣 0.1
- `noise_increase > 5.0` → 扣 0.1
- `"distort"` in observation → 扣 0.15

### Q4: v7 和 v8 结果不一致？
A: 正常。v8 的 `H_qualified` 比 v7 的 `verdict=="pass"` 更严格（多了合格线检查）。

---

## 七、下一步

1. **Phase 1-4 完成后**: 运行 10 个测试样本，对比 v7 vs v8
2. **标注阶段**: 人工标注 H/E/P，建立 ground truth
3. **Rubric 学习**: 训练 f(evidence) → (H, E, P) 映射
4. **RL 集成**: 用 rubric 作为 reward signal

---

**快速命令**:
```bash
cd rubric_learning_v8

# 1. 重命名
cp src/tools/mpf_classifier.py src/tools/mkf_classifier.py
cp src/tools/mpf_router.py src/tools/mkf_router.py

# 2. 创建新文件
touch src/orchestrator/hep_aggregator.py
touch src/tools/quality_metrics.py
touch tests/test_hep_aggregator.py
touch tests/test_v8_integration.py

# 3. 运行测试
python tests/test_hep_aggregator.py
python tests/test_v8_integration.py
```

---

**状态**: ✅ v8 已创建，文档已就绪  
**下一步**: 在新窗口打开此文档，按 Step 1-5 执行
