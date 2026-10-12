# V8 最终清理计划

**日期**: 2026-09-14  
**状态**: v8 实施完成，等待验证后清理 v7

---

## 当前状态

### SOP 目录结构 ✅

```
src/sop/
├── README.md                        # ✅ 已更新
├── roi_detector.md                  # ✅ Phase A
├── atomic_check_determination.md    # ✅ Phase 0
├── atomic_check_judging.md          # ✅ Phase D
└── v7_bak/                          # ⚠️ 待删除（已重命名）
    └── dp*.md                       # 12 个 DP SOP 文件
```

### 备份文件

```
src/sop/v7_bak/             # ⚠️ 待删除（v7 DP SOPs）
src/sop/*.bak*              # ⚠️ 待删除（旧的备份文件）
```

---

## 清理计划

### 阶段 1: v8 验证（进行中）

在删除 v7 文件前，需要完成：

- [ ] **功能测试**: 用真实图像测试 v8 完整流程
- [ ] **准确性验证**: 对比 v8 vs v7 的评估结果
- [ ] **性能测试**: 确认 v8 延迟可接受
- [ ] **Prompt 优化**: 调整 v8 SOP 文档使其有效
- [ ] **代码审查**: 确认所有 v7 引用已更新

### 阶段 2: 清理执行

一旦验证通过，执行清理：

```bash
# 方式 1: 使用清理脚本（推荐）
cd rubric_learning_v8
./cleanup_v7.sh

# 方式 2: 手动清理
rm -rf src/sop/v7_bak/
rm -f src/sop/*.bak*
```

**清理后的目录结构**:
```
src/sop/
├── README.md
├── roi_detector.md
├── atomic_check_determination.md
└── atomic_check_judging.md
```

---

## 备份说明

### v7 完整备份位置

```
rubric_learning_v7/          # v7 完整备份
├── src/
│   ├── sop/
│   │   ├── roi_detector.md
│   │   └── dp*.md          # 所有 DP SOP
│   ├── orchestrator/
│   └── tools/
└── ...
```

**如何恢复 v7 文件**:
```bash
# 从备份复制
cp -r rubric_learning_v7/src/sop/* rubric_learning_v8/src/sop/
```

---

## 文件清单

### 待删除的 v7 文件

**SOP 文件** (12 个):
```
src/sop/v7_bak/dp1_execution_mini.md
src/sop/v7_bak/dp2_position_mini.md
src/sop/v7_bak/dp3_scope_mini.md
src/sop/v7_bak/dp4_preserve_mini.md
src/sop/v7_bak/dp5_body_skin_mini.md
src/sop/v7_bak/dp6_spatial_mini.md
src/sop/v7_bak/dp7_world_knowledge_mini.md
src/sop/v7_bak/dp8_stylize_mini.md
src/sop/v7_bak/dp9_local_texture_mini.md
src/sop/v7_bak/dp10_perspective_mini.md
src/sop/v7_bak/dp13_aspect_mini.md
src/sop/v7_bak/dp15_minimal_edit_mini.md
```

**备份文件** (多个):
```
src/sop/dp13_aspect_mini.md.bak_dp13fix
src/sop/dp1_execution_mini.md.bak
src/sop/dp1_execution_mini_original.bak
src/sop/dp3_scope_mini.md.bak
src/sop/dp3_scope_mini.md.bak3
```

### 保留的 v8 文件

**SOP 文件** (3 个):
```
src/sop/roi_detector.md                  # Phase A
src/sop/atomic_check_determination.md    # Phase 0
src/sop/atomic_check_judging.md          # Phase D
```

**文档文件** (1 个):
```
src/sop/README.md                           # 目录说明
```

---

## 验证检查清单

在执行清理前，确认：

### 代码层面
- [ ] `judge_one.py` 中没有硬编码的 v7 SOP 路径
- [ ] `mllm_crop_judge.py` 中的 DP SOP 引用已更新或不再使用
- [ ] 所有测试通过（v7 和 v8 模式）

### 功能层面
- [ ] v8 Phase 0 能正确生成原子检查项
- [ ] v8 Phase D 能正确批量打分
- [ ] v8 Phase E 能正确聚合 H/E/P
- [ ] v8 完整流程端到端测试通过

### 文档层面
- [ ] 所有文档中的路径引用已更新
- [ ] README 中明确标注 v7 待删除
- [ ] 备份说明清晰

---

## 清理脚本使用

### 查看脚本内容
```bash
cat cleanup_v7.sh
```

### 执行清理（需要确认）
```bash
./cleanup_v7.sh
```

**脚本会**:
1. 提示确认
2. 删除 `src/sop/v7/` 目录
3. 删除 `src/sop/*.bak*` 备份文件
4. 显示最终目录结构

**脚本不会**:
- 删除 v8 文件
- 删除 README.md
- 删除备份目录 `rubric_learning_v7/`

---

## 回滚方案

如果清理后发现问题：

### 恢复 v7 SOP
```bash
# 从备份恢复
cd rubric_learning_v8/src/sop
mkdir -p v7_bak
cp ../../rubric_learning_v7/src/sop/dp*.md v7_bak/
```

### 恢复完整 v7
```bash
# 如果需要完整回到 v7
cd ..
rm -rf rubric_learning_v8
cp -r rubric_learning_v7 rubric_learning_v8
```

---

## 时间表

| 阶段 | 预计时间 | 说明 |
|------|----------|------|
| **v8 实施** | 2026-09-14 | ✅ 已完成 |
| **v8 验证** | 2-4 周 | ⏳ 进行中 |
| **v7 清理** | 验证后 1 天 | ⏸️ 待执行 |

---

## 总结

### 现在可以做的
- ✅ 使用 v8 模式进行测试
- ✅ 优化 v8 SOP 文档
- ✅ 对比 v7 vs v8 效果

### 暂时不要做的
- ❌ 删除 v7 目录（等验证通过）
- ❌ 删除 v7 备份（永久保留）

### 验证通过后执行
- ⏸️ 运行 `./cleanup_v7.sh`
- ⏸️ 更新文档移除 v7 引用
- ⏸️ 宣布 v8 正式上线

---

**负责人**: 开发团队  
**备份位置**: `rubric_learning_v7/`  
**清理脚本**: `cleanup_v7.sh`  
**最后更新**: 2026-09-14
