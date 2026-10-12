# Tests 目录说明

## ✅ 核心测试脚本（有用）

### 1. `test_single_case.py`
**用途**：快速测试单个 case，验证代码能否运行
**运行**：`python tests/test_single_case.py`
**何时用**：调试代码、快速验证修改

### 2. `run_10_cases.py`
**用途**：运行 10 个候选图，保存结果到 JSON
**运行**：`python tests/run_10_cases.py`
**何时用**：生成测试数据，用于人工对比

### 3. `generate_html_from_json.py`
**用途**：从 JSON 生成 HTML 可视化报告
**运行**：`python tests/generate_html_from_json.py`
**何时用**：查看判决结果，进行人工对比

### 4. `validate_v7_on_29_cases.py`
**用途**：在 29 个标注好的 case 上验证 v7 效果
**运行**：`python tests/validate_v7_on_29_cases.py`
**何时用**：评估整体准确率

---

## 🗑️ 旧脚本（可能不需要）

- `generate_html_report.py` - 被 `generate_html_from_json.py` 替代
- `quick_test.py` - 被 `test_single_case.py` 替代
- `analyze_29_cases.py` - 旧版分析脚本
- `test_candidate_selection.py` - 候选选择测试（不确定是否还用）
- `test_composition_scale.py` - 单元测试（Phase B 工具）
- `test_face_landmark_registration.py` - 单元测试（配准工具）
- `test_pairwise_annotation.py` - 标注工具测试
- `test_registration_tools.py` - 单元测试（配准工具）
- `test_visualization_tools.py` - 单元测试（可视化工具）

---

## 📝 建议

**保留**：
- `test_single_case.py`
- `run_10_cases.py`
- `generate_html_from_json.py`
- `validate_v7_on_29_cases.py`

**删除或归档**：
- 其他旧脚本移到 `tests/archive/` 或直接删除

**当前工作流**：
```bash
# 1. 快速验证代码
python tests/test_single_case.py

# 2. 生成 10 个 case 的判决结果
python tests/run_10_cases.py

# 3. 生成 HTML 查看
python tests/generate_html_from_json.py

# 4. 评估 29 个 case 的准确率
python tests/validate_v7_on_29_cases.py
```
