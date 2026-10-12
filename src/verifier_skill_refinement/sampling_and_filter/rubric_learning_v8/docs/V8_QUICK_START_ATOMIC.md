# V8 快速启动指南（基于原子检查项架构）

**最新更新**: 2026-09-14  
**架构**: 原子检查项 → H/E/P  

⭐ **必读**: [V8_ATOMIC_CHECK_ARCHITECTURE.md](V8_ATOMIC_CHECK_ARCHITECTURE.md) - 完整架构说明

---

## 核心变化（5 秒理解）

```
v7: DP（DP4/DP5/DP15）→ 打分 → min_score → pass/fail
v8: 原子问题（ac_xxx）→ 打分 → H/E/P → 分级筛选
```

**关键点**：
- ✅ 原子问题 = 打分单元（如"肤色是否保持"）
- ✅ ROI = 证据，不是检查项
- ✅ 工具 = 证据，不是检查项
- ❌ 不再有 DP 编号
- ❌ 不需要分类标签

---

## 实施步骤

### Step 1: M/P/F → M/K/F 重命名

**目标**: 避免 Preserve (P) 与 Preservation (P) 混淆

```bash
cd rubric_learning_v8/src/tools

# 复制并重命名
cp mpf_classifier.py mkf_classifier.py
cp mpf_router.py mkf_router.py

# 全局替换
cd ../orchestrator
sed -i 's/_mpf_label/_mkf_label/g' judge_one.py
sed -i 's/_mpf_reason/_mkf_reason/g' judge_one.py
sed -i 's/_mpf_dimension/_mkf_dimension/g' judge_one.py
```

---

### Step 2: 创建原子检查项管理器

**新文件**: `src/atomic_checks/manager.py`

```python
"""原子检查项管理器"""

def determine_atomic_checks(instruction, src_path):
    """
    Phase 0: 根据指令和原图确定原子检查项清单
    
    Args:
        instruction: 编辑指令
        src_path: 原图路径
    
    Returns:
        List[Dict]: 原子检查项清单
        [
            {
                "check_id": "ac_smile_execution",
                "description": "目标人物是否实现轻微微笑",
                "requirement_mode": "modify",
                "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
            },
            ...
        ]
    """
    # 方案 A: 预定义模板（简单）
    # if "微笑" in instruction:
    #     return SMILE_TEMPLATE
    
    # 方案 B: LLM 动态生成（灵活）⭐ 推荐
    from src.tools.llm_client import call_llm
    
    prompt = f"""
根据编辑指令和原图，列出所有需要检查的原子问题。

指令: {instruction}

返回 JSON 格式:
[
    {{
        "check_id": "ac_smile_execution",
        "description": "目标人物是否实现轻微微笑",
        "requirement_mode": "modify",
        "hep_usage": {{"hard_gate": true, "edit_quality": true, "preserve_quality": false}}
    }},
    {{
        "check_id": "ac_skin_tone_preserve",
        "description": "肤色是否保持",
        "requirement_mode": "keep",
        "hep_usage": {{"hard_gate": true, "edit_quality": false, "preserve_quality": true}}
    }}
]

要求:
1. 列出所有必须修改的属性（requirement_mode: modify）
2. 列出所有必须保持的属性（requirement_mode: keep）
3. 每个检查项给出 hep_usage（参与 H/E/P 的哪些维度）
"""
    
    result = call_llm(prompt)
    return parse_json(result)


def judge_atomic_checks_batch(atomic_checks, src_path, tgt_path, rois, tool_results):
    """
    Phase C: 批量对原子检查项打分
    
    Args:
        atomic_checks: Phase 0 生成的检查项清单
        rois: Phase A 检测的 ROI（证据）
        tool_results: Phase B 的工具结果（证据）
    
    Returns:
        List[Dict]: 每个检查项的打分结果
    """
    from src.tools.mllm_client import call_mllm_batch
    
    # 构建批量打分 prompt
    check_list = "\n".join([
        f"{i+1}. {c['description']}: ___/10"
        for i, c in enumerate(atomic_checks)
    ])
    
    prompt = f"""
对比原图和目标图，对每个检查项打分（0-10 分）。

检查项:
{check_list}

返回 JSON:
[
    {{
        "check_id": "{atomic_checks[0]['check_id']}",
        "quality_score": 9,
        "status": "pass",
        "confidence": "certain",
        "visual_observation": "...",
        "reasoning": "..."
    }},
    ...
]
"""
    
    # 批量调用 MLLM（传入 ROI 和工具作为证据）
    results = call_mllm_batch(
        src_path=src_path,
        tgt_path=tgt_path,
        prompt=prompt,
        rois=rois,
        tool_results=tool_results,
    )
    
    # 合并检查项定义和打分结果
    for check, result in zip(atomic_checks, results):
        result.update({
            "check_id": check["check_id"],
            "description": check["description"],
            "requirement_mode": check["requirement_mode"],
            "hep_usage": check["hep_usage"],
            "evidence": {
                "relevant_rois": find_relevant_rois(check, rois),
                "tool_results": filter_tool_results(check, tool_results),
                **result,
            }
        })
    
    return results


def find_relevant_rois(check, rois):
    """找到与检查项相关的 ROI"""
    # 简单实现：根据关键词匹配
    keywords = extract_keywords(check["description"])
    return [roi for roi in rois if any(kw in roi["label"] for kw in keywords)]


def filter_tool_results(check, tool_results):
    """过滤与检查项相关的工具结果"""
    # 根据检查项类型选择相关工具
    # 例如：肤色检查 → 需要 color_similarity, color_change_heatmap
    return tool_results  # 简化版：返回全部
```

---

### Step 3: 创建 H/E/P 聚合器

**新文件**: `src/orchestrator/hep_aggregator.py`

```python
"""H/E/P 聚合器（基于原子检查项）"""

def aggregate_hep(atomic_check_results, H_threshold=7):
    """
    从原子检查项结果聚合 H/E/P
    
    基于 RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md 的 EQ1/EQ2/EQ3
    
    Args:
        atomic_check_results: 原子检查项打分结果
        H_threshold: H 合格线（默认 7 分）
    
    Returns:
        {
            "H": {"qualified": bool, "failed_checks": [...]},
            "E": {"score": float, "evidence_check_ids": [...], "evidence_scores": [...]},
            "P": {"score": float, "evidence_check_ids": [...], "evidence_scores": [...]},
        }
    """
    
    # === EQ1: H（合格性，二值）===
    H_qualified = True
    failed_checks = []
    
    for check in atomic_check_results:
        if check.get("hep_usage", {}).get("hard_gate"):
            score = check.get("quality_score", 0)
            if score < H_threshold:
                H_qualified = False
                failed_checks.append({
                    "check_id": check["check_id"],
                    "description": check["description"],
                    "score": score,
                    "threshold": H_threshold,
                    "reasoning": check.get("evidence", {}).get("reasoning", ""),
                })
    
    # === EQ2: E（编辑质量，0-1）===
    E_checks = [c for c in atomic_check_results 
                if c.get("hep_usage", {}).get("edit_quality")]
    E_scores = [c["quality_score"] for c in E_checks]
    E = (sum(E_scores) / len(E_scores) / 10.0) if E_scores else None
    E_check_ids = [c["check_id"] for c in E_checks]
    
    # === EQ3: P（保持质量，0-1）===
    P_checks = [c for c in atomic_check_results 
                if c.get("hep_usage", {}).get("preserve_quality")]
    P_scores = [c["quality_score"] for c in P_checks]
    P = (sum(P_scores) / len(P_scores) / 10.0) if P_scores else None
    P_check_ids = [c["check_id"] for c in P_checks]
    
    return {
        "H": {
            "qualified": H_qualified,
            "failed_checks": failed_checks,
        },
        "E": {
            "score": E,
            "evidence_check_ids": E_check_ids,
            "evidence_scores": E_scores,
        },
        "P": {
            "score": P,
            "evidence_check_ids": P_check_ids,
            "evidence_scores": P_scores,
        },
    }
```

---

### Step 4: 修改 judge_one.py

**文件**: `src/orchestrator/judge_one.py`

```python
def judge_one(
    uid: str,
    op: str,
    instruction: str,
    src_path: str,
    tgt_path: str,
    # ... 其他参数
    use_atomic_checks: bool = True,  # 新增：启用原子检查项
):
    """
    v8: 基于原子检查项的判断流程
    """
    
    if not use_atomic_checks:
        # 向后兼容：使用 v7 逻辑
        return judge_one_v7(...)
    
    # === Phase 0: 确定原子检查项清单 ===
    from src.atomic_checks.manager import determine_atomic_checks
    
    log("Phase 0: Determine atomic checks...")
    atomic_checks = determine_atomic_checks(instruction, src_path)
    log(f"  -> {len(atomic_checks)} atomic checks")
    
    # === Phase A: ROI Detection（证据收集）===
    log("Phase A: ROI Detection (evidence)...")
    rois = detect_rois(src_path, tgt_path, instruction, ...)
    log(f"  -> {len(rois)} ROIs detected")
    
    # === Phase A.5: M/K/F Classifier（可选，辅助）===
    # 可以保留作为辅助信息
    
    # === Phase B: Tool Evidence（证据收集）===
    log("Phase B: Tool Evidence...")
    tool_results = {
        "baseline": compute_baseline_stats(src_path, tgt_path),
        "quality_metrics": compute_quality_metrics(src_path, tgt_path),
        # ... 其他工具
    }
    
    # === Phase C: Judge Atomic Checks（打分）===
    from src.atomic_checks.manager import judge_atomic_checks_batch
    
    log("Phase C: Judge atomic checks...")
    atomic_check_results = judge_atomic_checks_batch(
        atomic_checks=atomic_checks,
        src_path=src_path,
        tgt_path=tgt_path,
        rois=rois,
        tool_results=tool_results,
    )
    log(f"  -> {len(atomic_check_results)} checks scored")
    
    # === Phase D: H/E/P Aggregation ===
    from src.orchestrator.hep_aggregator import aggregate_hep
    
    log("Phase D: H/E/P Aggregation...")
    hep = aggregate_hep(atomic_check_results, H_threshold=7)
    log(f"  -> H={hep['H']['qualified']}, E={hep['E']['score']:.2f}, P={hep['P']['score']:.2f}")
    
    return {
        "uid": uid,
        "op": op,
        "instruction": instruction,
        
        # 核心：原子检查项结果
        "atomic_checks": atomic_check_results,
        
        # 辅助：证据保留供参考
        "rois_detected": rois,
        "tool_results": tool_results,
        
        # H/E/P 聚合
        "hep": hep,
        
        # 向后兼容：保留旧字段
        "aggregated": {
            "verdict": "pass" if hep["H"]["qualified"] else "fail",
            "H_qualified": hep["H"]["qualified"],
            "E_score": hep["E"]["score"],
            "P_score": hep["P"]["score"],
        },
    }
```

---

### Step 5: 测试

**测试文件**: `tests/test_atomic_checks.py`

```python
"""测试原子检查项流程"""

def test_determine_atomic_checks():
    """测试 Phase 0"""
    from src.atomic_checks.manager import determine_atomic_checks
    
    instruction = "让目标人物轻微微笑，其他保持不变"
    src_path = "/path/to/src.jpg"
    
    checks = determine_atomic_checks(instruction, src_path)
    
    assert len(checks) > 0
    assert all("check_id" in c for c in checks)
    assert all("description" in c for c in checks)
    assert all("hep_usage" in c for c in checks)
    print(f"✅ Generated {len(checks)} atomic checks")


def test_aggregate_hep():
    """测试 H/E/P 聚合"""
    from src.orchestrator.hep_aggregator import aggregate_hep
    
    # Mock 数据
    atomic_check_results = [
        {
            "check_id": "ac_smile",
            "quality_score": 9,
            "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        },
        {
            "check_id": "ac_skin",
            "quality_score": 10,
            "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
        },
    ]
    
    hep = aggregate_hep(atomic_check_results, H_threshold=7)
    
    assert hep["H"]["qualified"] == True
    assert hep["E"]["score"] == 0.9  # 9/10
    assert hep["P"]["score"] == 1.0  # 10/10
    print(f"✅ H/E/P aggregation works")


def test_full_pipeline():
    """测试完整流程"""
    from src.orchestrator.judge_one import judge_one
    
    result = judge_one(
        uid="test_001",
        op="smile",
        instruction="让目标人物轻微微笑",
        src_path="/path/to/src.jpg",
        tgt_path="/path/to/tgt.jpg",
        detector_engine="gemini-2.0-flash-exp",
        classifier_engine="gemini-2.0-flash-exp",
        judge_engine="gemini-2.0-flash-exp",
        arbiter_engine="gemini-2.0-flash-exp",
        verifier_engine="gemini-2.0-flash-exp",
        use_atomic_checks=True,
    )
    
    assert "atomic_checks" in result
    assert "hep" in result
    assert "H" in result["hep"]
    assert "E" in result["hep"]
    assert "P" in result["hep"]
    
    print(f"✅ Full pipeline works")
    print(f"   H: {result['hep']['H']['qualified']}")
    print(f"   E: {result['hep']['E']['score']:.2f}")
    print(f"   P: {result['hep']['P']['score']:.2f}")


if __name__ == "__main__":
    test_determine_atomic_checks()
    test_aggregate_hep()
    test_full_pipeline()
```

---

## 使用示例

### 基础调用

```python
from src.orchestrator.judge_one import judge_one

result = judge_one(
    uid="sample_001",
    op="smile",
    instruction="让目标人物轻微微笑，其他保持不变",
    src_path="/data/src/001.jpg",
    tgt_path="/data/tgt/001.jpg",
    detector_engine="gemini-2.0-flash-exp",
    classifier_engine="gemini-2.0-flash-exp",
    judge_engine="gemini-2.0-flash-exp",
    arbiter_engine="gemini-2.0-flash-exp",
    verifier_engine="gemini-2.0-flash-exp",
    use_atomic_checks=True,  # 启用 v8
)

# 查看原子检查项
for check in result["atomic_checks"]:
    print(f"{check['check_id']}: {check['quality_score']}/10 - {check['description']}")

# 查看 H/E/P
print(f"H: {result['hep']['H']['qualified']}")
print(f"E: {result['hep']['E']['score']:.2f}")
print(f"P: {result['hep']['P']['score']:.2f}")
```

### 分级筛选

```python
def filter_candidates_hep(candidates):
    """H → E → P 分级筛选"""
    
    # Step 1: H 过滤
    H_pass = [c for c in candidates if c["hep"]["H"]["qualified"]]
    print(f"H 筛选: {len(candidates)} → {len(H_pass)}")
    
    # Step 2: E 排序（取前 k）
    E_sorted = sorted(H_pass, key=lambda x: x["hep"]["E"]["score"], reverse=True)
    top_E = E_sorted[:10]
    
    # Step 3: P 排序（取最优）
    P_sorted = sorted(top_E, key=lambda x: x["hep"]["P"]["score"], reverse=True)
    best = P_sorted[0]
    
    return best
```

---

## 关键改动总结

| 维度 | v7 | v8 |
|------|----|----|
| **打分单元** | DP | 原子检查项 |
| **ROI** | 检查区域 | 证据 |
| **工具** | 辅助 | 证据 |
| **Phase 0** | 无 | 确定原子检查项清单 ⭐ 新增 |
| **Phase C** | Judge per ROI | Judge per atomic check ⭐ 改 |
| **Phase D** | min_score | H/E/P ⭐ 改 |
| **输出** | pass/fail | {H, E, P} |

---

**下一步**: 运行测试，验证流程

```bash
python tests/test_atomic_checks.py
```
