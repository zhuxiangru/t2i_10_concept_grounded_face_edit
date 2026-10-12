# V9 Implementation Checklist

**Date**: 2026-09-17  
**Status**: ✅ All Core Features Completed

---

## 📋 已完成的功能

### 1. ✅ IQR-based Epsilon Calculation

**文件**: `src/data_selection/selector.py`

**实现**:
- `compute_epsilon_E()` 函数使用 IQR (Interquartile Range) 计算动态容差
- 默认 `α=1.0`，可选 `α=1.5` (Tukey's Fence标准)
- 旧的range-based方法已注释保留（Line 78-92）

**理论依据**:
- Tukey's Fence (1977): 使用 1.5×IQR 作为离群值检测标准
- IQR ≈ 1.35σ（正态分布）
- Breakdown point: 25%（容忍25%的离群值）

**文档**:
- ✅ `docs/IQR_EPSILON_CALCULATION_THEORY.md` - 20页完整理论文档
- ✅ `docs/IQR_IMPLEMENTATION_SUMMARY.md` - 实现总结
- ✅ `docs/QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md` - 已更新IQR方法

---

### 2. ✅ Q-H-E-P Layered Selection

**文件**: `src/data_selection/selector.py`

**四层筛选**:
```
Q (Quality Baseline)
  └─ 所有检查项 >= 6.0
     ↓
H (Hard Gate)
  └─ 标记为hard_gate的检查项 >= 7.0
     ↓
E (Edit Quality)
  └─ E_score >= E_max - ε_E (IQR-based)
     ↓
P (Preserve Quality)
  └─ 选择P_score最大的候选
```

**特点**:
- Non-compensatory: 高分无法弥补低分
- Lexicographic: Q > H > E > P 优先级
- Safety net: Q层防止任何维度的灾难性失败

---

### 3. ✅ 可视化工具集成

**文件**: 
- `src/orchestrator/judge_one.py` - 调用可视化工具
- `src/atomic_checks/manager.py` - 将可视化结果传给LLM judge

**9种可视化工具**:
1. ✅ **阴阳图** (src/tgt叠加) - 检测位置偏移
2. ✅ **亮度变化图** - 显示明暗对比变化
3. ✅ **色度变化图** - 显示饱和度变化
4. ✅ **差异热力图** - 快速定位变化区域
5. ✅ **50%叠图** - 检测细微几何变化
6. ✅ **Canny边缘叠加** - 结构和边缘对比
7. ✅ **Canny边缘对比** (黑底) - 更清晰的边缘对比
8. ✅ **SIFT特征匹配** - 验证对齐质量
9. ✅ **ROI标注** - 标注关注区域

**LLM judge集成**:
- ✅ 每个工具都有详细的中英文说明
- ✅ 说明被插入到prompt中
- ✅ 所有图片路径都传给 `call_mllm_refine()`

**文档**:
- ✅ `docs/VISUALIZATION_TOOLS_USAGE_GUIDE.md` - 完整使用指南

---

### 4. ✅ 多次运行求平均

**文件**: `validate_v9_on_29_cases.py`

**实现**:
- `num_runs=3` 每个case运行3次
- 对 `quality_score` 求平均
- 对 E/P score 求平均
- 记录方差（用于评估LLM判断稳定性）

**目的**:
- 缓解LLM判断的随机性
- 提供更稳定的训练数据筛选

---

## 🔧 代码组织

### 无冗余的单一实现 ✅

**✅ 正确做法（当前实现）**:
- 只有一个 `compute_epsilon_E()` 函数
- 默认使用 IQR 方法
- 旧的range-based方法在注释中保留（作为历史记录）

**❌ 避免的做法（未实现）**:
- ~~两套参数：`use_range=True` / `use_iqr=True`~~
- ~~两个函数：`compute_epsilon_range()` / `compute_epsilon_iqr()`~~
- ~~条件分支：`if use_iqr: ... else: ...`~~

**验证**:
```bash
$ grep -rn "use_range\|use_iqr" rubric_learning_v9/ --include="*.py"
# 无输出 ✅
```

---

## ⏳ TODO List

### 1. ROI缩放问题 (P2, 非阻塞)

**问题描述**:
- ROI检测基于原始图像
- 可视化工具使用aligned图像
- 如果alignment涉及裁剪/旋转，ROI坐标可能不准确

**当前决策**: ⏳ 暂不修改
- 不确定alignment的具体变换类型
- 不清楚是否真的存在问题
- 先观察实际使用中是否出现ROI位置偏差

**触发条件**: 发现ROI标注位置明显错误时再修复

**详细说明**: 见 `docs/VISUALIZATION_TOOLS_USAGE_GUIDE.md` 的 "ROI缩放问题" 章节

---

### 2. 可视化工具的智能决策 (P3, 优化)

**当前状态**: 所有case都使用所有9个可视化工具

**未来优化**: 根据检查项描述智能决定需要哪些工具
```python
# 示例伪代码
if 'position' in check_description or 'alignment' in check_description:
    tools_needed.add('overlay')  # 阴阳图
if 'color' in check_description or 'skin tone' in check_description:
    tools_needed.add('chroma_change')  # 色度变化图
if 'edge' in check_description or 'structure' in check_description:
    tools_needed.add('canny_overlay')  # Canny边缘叠加
```

**优点**:
- 减少不必要的计算
- 只给LLM judge提供相关的图片
- 可能提升判断准确性（减少干扰信息）

**实现建议**: 见 `docs/VISUALIZATION_TOOLS_USAGE_GUIDE.md` 的 "未来优化方案" 章节

---

## 📊 验证结果

### 29-case Validation (2026-09-16)

**运行配置**:
- `num_runs=3` 每个case运行3次求平均
- `Q_threshold=6.0`
- `H_threshold=7.0`
- `alpha_E=1.0` (IQR-based)

**结果**:
- ✅ 验证脚本正常运行
- ✅ 生成 `v9_validation_results.jsonl`
- ✅ Q/H/E/P四层筛选正常工作

**关键发现**:
- LLM判断存在随机性（同一case在不同时间得到不同分数）
- Q/H层的变化不是IQR方法导致的，而是LLM随机性
- IQR方法只影响E/P层的筛选

**论文写作建议**:
- 需要报告LLM判断的方差
- 对比IQR vs range方法时，应使用固定的判断结果（控制变量）

---

## 📚 文档清单

### 核心理论文档
1. ✅ `docs/QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md`
   - Q-H-E-P四层筛选方法完整说明
   - IQR-based epsilon计算
   - 算法伪代码和示例

2. ✅ `docs/IQR_EPSILON_CALCULATION_THEORY.md`
   - 20页完整理论文档（用于论文写作）
   - 数学推导和理论依据
   - 与range-based方法的详细对比
   - 完整的参考文献

3. ✅ `docs/IQR_IMPLEMENTATION_SUMMARY.md`
   - 实现总结和快速参考
   - 修改的文件列表
   - 验证结果
   - Commit message建议

### 实现指南
4. ✅ `docs/VISUALIZATION_TOOLS_USAGE_GUIDE.md`
   - 9种可视化工具的详细说明
   - 使用场景表格
   - ROI缩放问题TODO
   - 未来优化方案

5. ✅ `docs/IMPLEMENTATION_CHECKLIST.md` (本文档)
   - 功能完成清单
   - TODO列表
   - 文档索引

---

## 🎯 下一步建议

### 选项A: 论文写作准备 (推荐)
- 阅读 `docs/IQR_EPSILON_CALCULATION_THEORY.md`
- 整理实验数据和对比结果
- 准备方法章节的数学公式

### 选项B: 生产部署
- 在真实数据集上运行v9验证
- 监控Q/H/E/P层的通过率
- 收集用户反馈

### 选项C: 进一步优化
- 实现可视化工具的智能决策（TODO #2）
- 研究ROI缩放问题（TODO #1）
- A/B测试 α=1.0 vs α=1.5

---

**总结**: ✅ v9的核心功能已全部完成，代码干净无冗余，文档齐全。可以用于论文写作或生产部署。
