# V8 原子检查项架构（最终确定版）

**日期**: 2026-09-14  
**状态**: ✅ 架构确定，待实施

---

## 核心理解

### 关键转变

```
v7（旧）：DP → 打分单元 → 聚合
v8（新）：原子问题 → 打分单元 → 聚合
```

### 三个核心概念

1. **原子问题（Atomic Check Item）= 打分单元**
   - 每个原子问题回答一个独立的检查问题
   - 每个原子问题得到一个 quality_score (0-10)
   - 例：「目标人物是否实现轻微微笑？」「肤色是否保持？」

2. **证据（Evidence）= ROI + 工具结果**
   - ROI 不是检查项，ROI 是证据
   - 工具（cv2_stats, spatial_verifier 等）也是证据
   - 多个证据共同回答一个原子问题

3. **分类标签不再需要**
   - ❌ 不需要 DP 编号（DP5、DP15 等）
   - ❌ 不需要 main_category / sub_category
   - ✅ 只需要 check_id + description

---

## 原子检查项结构

### 最小必需字段

```python
atomic_check = {
    # === 身份 ===
    "check_id": "ac_smile_execution",           # 唯一标识
    "description": "目标人物是否实现轻微微笑",   # 人类可读描述
    
    # === 要求类型 ===
    "requirement_mode": "modify",               # modify/keep/flexible (M/K/F)
    
    # === 评分结果 ===
    "quality_score": 9,                         # 0-10 分（这是核心！）
    "status": "pass",                           # pass/fail/unknown/error
    "confidence": "certain",                    # certain/plausible
    
    # === H/E/P 用途 ===
    "hep_usage": {
        "hard_gate": True,                      # 参与 H（合格性判断）
        "edit_quality": True,                   # 参与 E（编辑质量）
        "preserve_quality": False,              # 参与 P（保持质量）
    },
    
    # === 证据 ===
    "evidence": {
        "relevant_rois": [                      # 相关的 ROI
            {"roi_idx": 0, "bbox": [...], "label": "mouth"}
        ],
        "tool_results": {                       # 相关的工具结果
            "cv2_stats": {...},
            "spatial_verifier": {...},
        },
        "visual_observation": "明显微笑，程度适中",
        "reasoning": "嘴角上扬角度符合轻微微笑标准",
    },
}
```

---

## 完整工作流

### Phase 0: 确定原子检查项清单

**输入**: instruction, src_path  
**输出**: 原子检查项清单（未打分）

```python
def determine_atomic_checks(instruction, src_path):
    """
    根据指令和原图确定需要检查的原子问题
    
    示例指令: "让目标人物轻微微笑，其他保持不变"
    """
    # 方案 A: 预定义模板（简单）
    # 方案 B: LLM 动态生成（灵活）⭐ 推荐
    
    prompt = f"""
    Instruction: {instruction}
    Source image: [attached]
    
    List all atomic check items needed (JSON format):
    - check_id: unique identifier
    - description: what to check
    - requirement_mode: modify/keep/flexible
    - hep_usage: which dimensions (H/E/P) this check contributes to
    """
    
    return call_llm(prompt)
    
    # 返回示例:
    # [
    #   {
    #     "check_id": "ac_smile_execution",
    #     "description": "目标人物是否实现轻微微笑",
    #     "requirement_mode": "modify",
    #     "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
    #   },
    #   {
    #     "check_id": "ac_skin_tone_preserve",
    #     "description": "肤色是否保持",
    #     "requirement_mode": "keep",
    #     "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
    #   },
    #   ...
    # ]
```

### Phase A: ROI Detection（收集证据）

**输入**: src_path, tgt_path, instruction  
**输出**: ROI 列表（证据）

```python
# v7 已有，保持不变
rois = detect_rois(src_path, tgt_path, instruction)

# [
#   {"roi_idx": 0, "bbox": [...], "label": "mouth", "hypothesis": "..."},
#   {"roi_idx": 1, "bbox": [...], "label": "face skin", "hypothesis": "..."},
#   {"roi_idx": 2, "bbox": [...], "label": "background", "hypothesis": "..."},
# ]

# 注意：ROI 不是检查项，ROI 是证据！
```

### Phase A.5: M/K/F Classifier（可选）

**作用**: 辅助判断 ROI 的要求类型

```python
# v7 已有，可以保留作为辅助
classify_results = classify_rois(rois, instruction)

# 但最终的 requirement_mode 由原子检查项决定，不是由 ROI 决定
```

### Phase B: 工具证据生成（收集更多证据）

**输入**: src_path, tgt_path  
**输出**: 工具结果（证据）

```python
# v7 已有，保持不变
tool_results = {
    "baseline": compute_baseline_stats(src_path, tgt_path),
    "alignment": run_alignment_tools(src_path, tgt_path),
    "visualization": run_visualization_tools(aligned_src, aligned_tgt),
    "signals": run_signal_tools(aligned_src, aligned_tgt),
    "quality_metrics": compute_quality_metrics(src_path, tgt_path),
}

# 注意：工具结果不是检查项，是证据！
```

### Phase C: 对每个原子问题打分

**输入**: atomic_checks (Phase 0), rois (Phase A), tool_results (Phase B)  
**输出**: 每个原子检查项的 quality_score

```python
def judge_atomic_checks(atomic_checks, src_path, tgt_path, rois, tool_results):
    """
    对每个原子问题打分
    """
    results = []
    
    for check in atomic_checks:
        # 找到相关证据
        relevant_rois = find_relevant_rois(check, rois)
        relevant_tools = filter_tool_results(check, tool_results)
        
        # 调用 MLLM Judge（可以批量）
        result = judge_one_atomic_check(
            check=check,
            src_path=src_path,
            tgt_path=tgt_path,
            relevant_rois=relevant_rois,
            relevant_tools=relevant_tools,
        )
        
        # result = {
        #   "check_id": check["check_id"],
        #   "quality_score": 9,  # 0-10 分
        #   "status": "pass",
        #   "confidence": "certain",
        #   "evidence": {
        #       "relevant_rois": relevant_rois,
        #       "tool_results": relevant_tools,
        #       "visual_observation": "...",
        #       "reasoning": "...",
        #   }
        # }
        
        results.append({**check, **result})
    
    return results
```

**批量优化**（推荐）:
```python
def judge_atomic_checks_batch(atomic_checks, src_path, tgt_path, rois, tool_results):
    """
    一次 MLLM 调用对所有原子问题打分
    """
    prompt = f"""
    Compare src and tgt images.
    
    Score each check item (0-10):
    
    1. {atomic_checks[0]["description"]}: ___/10
    2. {atomic_checks[1]["description"]}: ___/10
    3. {atomic_checks[2]["description"]}: ___/10
    ...
    
    Return JSON with quality_score, status, confidence for each.
    """
    
    return call_mllm_batch(src_path, tgt_path, prompt, rois, tool_results)
```

### Phase D: H/E/P 聚合

**输入**: atomic_check_results (Phase C)  
**输出**: H/E/P 分数

```python
def aggregate_hep(atomic_check_results, H_threshold=7):
    """
    基于 RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md 的 EQ1/EQ2/EQ3
    """
    
    # === EQ1: H（合格性，二值）===
    H_qualified = True
    failed_checks = []
    
    for check in atomic_check_results:
        if check["hep_usage"]["hard_gate"]:
            if check["quality_score"] < H_threshold:
                H_qualified = False
                failed_checks.append({
                    "check_id": check["check_id"],
                    "description": check["description"],
                    "score": check["quality_score"],
                    "threshold": H_threshold,
                })
    
    # === EQ2: E（编辑质量，0-1）===
    E_scores = [c["quality_score"] for c in atomic_check_results 
                if c["hep_usage"]["edit_quality"]]
    E = (sum(E_scores) / len(E_scores) / 10.0) if E_scores else None
    E_check_ids = [c["check_id"] for c in atomic_check_results 
                   if c["hep_usage"]["edit_quality"]]
    
    # === EQ3: P（保持质量，0-1）===
    P_scores = [c["quality_score"] for c in atomic_check_results 
                if c["hep_usage"]["preserve_quality"]]
    P = (sum(P_scores) / len(P_scores) / 10.0) if P_scores else None
    P_check_ids = [c["check_id"] for c in atomic_check_results 
                   if c["hep_usage"]["preserve_quality"]]
    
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

## 完整输出结构

```python
{
    # === 核心：原子检查项结果 ===
    "atomic_checks": [
        {
            "check_id": "ac_smile_execution",
            "description": "目标人物是否实现轻微微笑",
            "requirement_mode": "modify",
            "quality_score": 9,                  # 打分单元！
            "status": "pass",
            "confidence": "certain",
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": True,
                "preserve_quality": False,
            },
            "evidence": {
                "relevant_rois": [
                    {"roi_idx": 0, "bbox": [...], "label": "mouth"},
                ],
                "tool_results": {"cv2_stats": {...}},
                "visual_observation": "明显微笑，程度适中",
                "reasoning": "嘴角上扬角度符合轻微微笑标准",
            }
        },
        {
            "check_id": "ac_mouth_structure",
            "description": "嘴部结构是否自然",
            "requirement_mode": "modify",
            "quality_score": 9,
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": True,
                "preserve_quality": False,
            },
            "evidence": {...}
        },
        {
            "check_id": "ac_skin_tone_preserve",
            "description": "肤色是否保持",
            "requirement_mode": "keep",
            "quality_score": 10,
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": False,
                "preserve_quality": True,
            },
            "evidence": {
                "relevant_rois": [
                    {"roi_idx": 1, "label": "face skin"},
                    {"roi_idx": 2, "label": "neck skin"},
                ],
                "tool_results": {"color_similarity": 0.92},
                ...
            }
        },
        {
            "check_id": "ac_facial_structure_preserve",
            "description": "未授权的面部特征是否保持",
            "requirement_mode": "keep",
            "quality_score": 9,
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": False,
                "preserve_quality": True,
            },
            "evidence": {...}
        },
        {
            "check_id": "ac_background_preserve",
            "description": "背景是否保持",
            "requirement_mode": "keep",
            "quality_score": 9,
            "hep_usage": {
                "hard_gate": True,
                "edit_quality": False,
                "preserve_quality": True,
            },
            "evidence": {...}
        },
    ],
    
    # === 辅助：证据保留供参考 ===
    "rois_detected": [
        {"roi_idx": 0, "bbox": [...], "label": "mouth"},
        {"roi_idx": 1, "bbox": [...], "label": "face skin"},
        {"roi_idx": 2, "bbox": [...], "label": "neck skin"},
        {"roi_idx": 3, "bbox": [...], "label": "background"},
    ],
    
    "tool_results": {
        "baseline": {...},
        "alignment": {...},
        "quality_metrics": {...},
    },
    
    # === H/E/P 聚合结果 ===
    "hep": {
        "H": {
            "qualified": True,
            "failed_checks": [],
        },
        "E": {
            "score": 0.90,
            "evidence_check_ids": ["ac_smile_execution", "ac_mouth_structure"],
            "evidence_scores": [9, 9],
        },
        "P": {
            "score": 0.93,
            "evidence_check_ids": ["ac_skin_tone_preserve", "ac_facial_structure_preserve", "ac_background_preserve"],
            "evidence_scores": [10, 9, 9],
        },
    }
}
```

---

## 示例：完整流程

### 输入

```python
instruction = "让目标人物轻微微笑，其他保持不变"
src_path = "/data/src/001.jpg"
tgt_path = "/data/tgt/001.jpg"
```

### Phase 0 输出

```python
atomic_checks = [
    {
        "check_id": "ac_smile_execution",
        "description": "目标人物是否实现轻微微笑",
        "requirement_mode": "modify",
        "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
    },
    {
        "check_id": "ac_mouth_structure",
        "description": "嘴部结构是否自然",
        "requirement_mode": "modify",
        "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
    },
    {
        "check_id": "ac_skin_tone_preserve",
        "description": "肤色是否保持",
        "requirement_mode": "keep",
        "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
    },
    {
        "check_id": "ac_facial_structure_preserve",
        "description": "未授权的面部特征是否保持",
        "requirement_mode": "keep",
        "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
    },
    {
        "check_id": "ac_background_preserve",
        "description": "背景是否保持",
        "requirement_mode": "keep",
        "hep_usage": {"hard_gate": True, "edit_quality": False, "preserve_quality": True},
    },
]
```

### Phase A+B 输出（证据）

```python
rois = [
    {"roi_idx": 0, "bbox": [...], "label": "mouth"},
    {"roi_idx": 1, "bbox": [...], "label": "face skin"},
    {"roi_idx": 2, "bbox": [...], "label": "background"},
]

tool_results = {
    "cv2_stats": {...},
    "quality_metrics": {...},
}
```

### Phase C 输出（打分）

```python
atomic_check_results = [
    {
        "check_id": "ac_smile_execution",
        "description": "目标人物是否实现轻微微笑",
        "requirement_mode": "modify",
        "quality_score": 9,  # 打分！
        "status": "pass",
        "confidence": "certain",
        "hep_usage": {"hard_gate": True, "edit_quality": True, "preserve_quality": False},
        "evidence": {...},
    },
    {
        "check_id": "ac_mouth_structure",
        "quality_score": 9,
        ...
    },
    {
        "check_id": "ac_skin_tone_preserve",
        "quality_score": 10,
        ...
    },
    {
        "check_id": "ac_facial_structure_preserve",
        "quality_score": 9,
        ...
    },
    {
        "check_id": "ac_background_preserve",
        "quality_score": 9,
        ...
    },
]
```

### Phase D 输出（聚合）

```python
hep = {
    "H": {
        "qualified": True,  # 所有检查项 >= 7
        "failed_checks": [],
    },
    "E": {
        "score": 0.90,  # (9 + 9) / 2 / 10 = 0.90
        "evidence_check_ids": ["ac_smile_execution", "ac_mouth_structure"],
        "evidence_scores": [9, 9],
    },
    "P": {
        "score": 0.93,  # (10 + 9 + 9) / 3 / 10 = 0.93
        "evidence_check_ids": ["ac_skin_tone_preserve", "ac_facial_structure_preserve", "ac_background_preserve"],
        "evidence_scores": [10, 9, 9],
    },
}
```

---

## 与 v7 的对比

| 维度 | v7 | v8 |
|------|----|----|
| **打分单元** | DP（如 DP4, DP5, DP15） | 原子检查项（如 ac_smile_execution） |
| **ROI 角色** | 检测区域，可能对应检查项 | 纯证据，不是检查项 |
| **工具角色** | 辅助 Judge | 纯证据，不是检查项 |
| **DP 的作用** | 打分和聚合单元 | ❌ 不再使用 |
| **分类标签** | DP5、DP15 等数字编号 | ❌ 不需要 |
| **聚合逻辑** | 按 DP 聚合 min_score | 按 hep_usage 聚合 |
| **输出** | `aggregated.verdict: pass/fail` | `hep: {H, E, P}` |

---

## 关键原则

1. **原子问题 = 打分单元**
   - 每个原子问题一个 quality_score
   - 不按 ROI 数量打分
   - 不按工具数量打分

2. **证据复用**
   - 一个 ROI 可以作为多个原子问题的证据
   - 工具结果可以被多个原子问题使用

3. **去除分类编号**
   - 不需要 DP 编号
   - 不需要 main_category
   - check_id + description 足够

4. **H/E/P 基于用途**
   - 聚合只看 hep_usage
   - 不看 DP、不看分类
   - 等权平均（当前确定）

---

## 参考文档

- [RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md](RL_RUBRIC_EXPLAINED_20260915_P0_CRITICAL.md) - H/E/P 的理论基础和 EQ1/EQ2/EQ3
- [CONCRETE_CHECK_ITEM_SPEC.md](CONCRETE_CHECK_ITEM_SPEC.md) - 原子检查项的详细规范

---

**状态**: ✅ 架构确定  
**下一步**: 实施 Phase 0-D
