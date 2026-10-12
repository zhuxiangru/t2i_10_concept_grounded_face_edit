# SOP Directory Structure

本目录包含用于 LLM/MLLM 的 Standard Operating Procedure (SOP) 文档。

---

## 目录结构

```
sop/
├── README.md                          # 本文档
├── roi_detector.md                    # Phase A: ROI Detection
├── atomic_check_determination.md      # Phase 0: 确定原子检查项
├── atomic_check_judging.md            # Phase D: 原子检查项打分
└── v7_bak/                            # v7 备份（待删除）
    └── dp*.md                         # v7 DP-based SOPs
```

---

## V8 SOP 文档

| 文件 | Phase | 说明 |
|------|-------|------|
| `roi_detector.md` | Phase A | ROI Detection 指南 |
| `atomic_check_determination.md` | Phase 0 | 确定原子检查项清单 |
| `atomic_check_judging.md` | Phase D | 对原子检查项批量打分 |

---

## 使用方式

### Phase A: ROI Detection
```python
sop_path = "src/sop/roi_detector.md"
```

### Phase 0: Determine Atomic Checks
```python
sop_path = "src/sop/atomic_check_determination.md"
```

### Phase D: Judge Atomic Checks
```python
sop_path = "src/sop/atomic_check_judging.md"
```

---

## v7_bak 目录

⚠️ **临时备份目录**，仅供过渡期参考，待删除。

### 内容
- 12 个 DP-based SOP 文件（v7 架构）
- 用于 v7 模式的 Per-ROI Judge

### 删除计划
一旦 v8 验证通过，可以删除 `v7_bak/` 目录：
```bash
rm -rf src/sop/v7_bak/
```

**备份说明**: 
- v7 完整备份位于 `rubric_learning_v7/` 目录
- 删除 `v7_bak/` 后，如需 v7 SOP，从完整备份恢复

---

## 迁移说明

### 路径变化

| 用途 | 旧路径 | 新路径 |
|------|--------|--------|
| ROI Detection | `src/sop/v8/roi_detector.md` | `src/sop/roi_detector.md` |
| Determine Checks | `src/sop/v8/atomic_check_determination.md` | `src/sop/atomic_check_determination.md` |
| Judge Checks | `src/sop/v8/atomic_check_judging.md` | `src/sop/atomic_check_judging.md` |

---

## 清理检查清单

验证 v8 功能后，执行清理：

```bash
# 删除 v7 备份
rm -rf src/sop/v7_bak/

# 删除旧的 .bak 文件
rm -f src/sop/*.bak*
```

**清理后的最终结构**:
```
sop/
├── README.md
├── roi_detector.md
├── atomic_check_determination.md
└── atomic_check_judging.md
```

---

**版本**: v8  
**最后更新**: 2026-09-14  
**状态**: v8 活跃，v7_bak 待删除


