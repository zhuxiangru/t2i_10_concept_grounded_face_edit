# 代码简化变更日志

## 日期: 2026-09-19

## 问题
代码中存在不必要的版本区分命名（如 `load_v7_test_data`, `load_v9_test_data`），但实际上：
- **数据格式是相同的** - 都是测试 cases 的 JSON/JSONL
- **不需要按版本命名** - 数据就是数据，函数名不应该带版本号

## 改动内容

### 1. `src/data/loaders.py` - 简化数据加载器

**之前：**
```python
def load_test_cases(cases_file: Optional[str] = None) -> List[Dict[str, Any]]:
    """默认从 v7 数据加载..."""
    if cases_file is None:
        cases_file = module_dir / "../rubric_learning_v7/data/candidate_groups_all.jsonl"
    # 复杂的候选者展开逻辑
```

**之后：**
```python
def load_test_cases(data_path: str) -> List[Dict[str, Any]]:
    """加载测试数据
    
    支持三种格式：
    1. 目录路径 - 加载所有 .json 文件
    2. JSON 文件 - 单个 case
    3. JSONL 文件 - 每行一个 case
    """
    # 简单清晰的路径判断逻辑
```

**改进：**
- ✅ 移除版本号依赖
- ✅ 支持更多格式（目录、JSON、JSONL）
- ✅ 不做候选者展开（保持原始数据结构）
- ✅ 必需参数而非可选（更明确）

### 2. `scripts/generate_annotation_report.py` - 简化报告生成脚本

**之前：**
```python
def load_v7_test_data(v7_data_path: str = "...") -> List[Dict]:
    """加载 v7 测试数据"""
    
def load_v9_validation_results(v9_data_path: str = "...") -> List[Dict]:
    """加载 v9 验证结果"""

def merge_case_data(v7_case: Dict, v9_result: Dict) -> Dict:
    """合并 v7 和 v9 数据"""
    # 复杂的合并逻辑，处理多种格式
```

**之后：**
```python
def load_test_cases(data_path: str) -> List[Dict]:
    """加载测试数据（支持 JSON/JSONL/目录）"""

def normalize_case_data(case_data: Dict) -> Dict:
    """规范化数据格式"""
    # 简单的格式统一，无需合并
```

**改进：**
- ✅ 删除 3 个函数，保留 2 个
- ✅ 移除 `--v7_data` 和 `--v9_results` 参数
- ✅ 统一为 `--input` 参数
- ✅ 数据直接使用，不需要"合并"

### 3. 命令行简化

**之前：**
```bash
# 需要指定两个数据源
python scripts/generate_annotation_report.py \
    --v7_data ../rubric_learning_v7/data/candidate_groups_all.jsonl \
    --v9_results data/validation_results/test_with_tool_results.jsonl \
    --case_index 0

# 或者指定完整 JSON
python scripts/generate_annotation_report.py \
    --input data/test_cases/case_0.json
```

**之后：**
```bash
# 统一使用 --input
python scripts/generate_annotation_report.py \
    --input data/test_cases/case_0.json \
    --case_index 0

# 或者从 JSONL
python scripts/generate_annotation_report.py \
    --input candidate_groups_all.jsonl \
    --case_index 0

# 或者从目录
python scripts/generate_annotation_report.py \
    --input data/test_cases/ \
    --case_index 0
```

**改进：**
- ✅ 统一入口，一个参数搞定
- ✅ 自动识别格式
- ✅ 更灵活的数据源支持

## 设计原则

### ✅ 数据与版本解耦
- 函数名不应该包含版本号（v7, v9）
- 数据格式应该通过文件扩展名和内容结构判断
- 版本演进不应该导致函数名膨胀

### ✅ 单一职责
- `load_test_cases()` - 只负责加载
- `normalize_case_data()` - 只负责格式统一
- 不要在加载器里做业务逻辑（展开、合并、过滤）

### ✅ 最小假设
- 不假设默认路径（让调用者明确指定）
- 不假设数据来源（支持多种格式）
- 不假设数据结构（通过 normalize 适配）

## 影响范围

### 需要更新的代码
如果有其他脚本调用了旧的函数，需要更新：

```python
# 旧代码
from src.data.loaders import load_test_cases
cases = load_test_cases()  # 默认从 v7

# 新代码
from src.data.loaders import load_test_cases
cases = load_test_cases("data/test_cases.jsonl")  # 明确指定
```

### 不受影响的代码
- 核心判断逻辑（`judge_one`）
- 原子检查项
- 可视化工具
- 报告生成逻辑

## 迁移指南

### 如果你之前这样用：
```bash
python scripts/generate_annotation_report.py --case_index 5
```

### 现在需要：
```bash
python scripts/generate_annotation_report.py \
    --input data/test_cases/ \
    --case_index 5
```

### 数据存放建议
```
data/
├── test_cases/              # V9 完整测试数据（推荐）
│   ├── case_0.json
│   ├── case_1.json
│   └── ...
├── test_cases.jsonl         # 或者 JSONL 格式
└── legacy/                  # 历史数据（如果需要）
    └── v7_candidate_groups.jsonl
```

## 总结

这次简化删除了：
- ❌ 3 个带版本号的函数
- ❌ 2 个命令行参数
- ❌ 1 个复杂的合并逻辑
- ❌ ~100 行代码

保留了：
- ✅ 通用的数据加载
- ✅ 灵活的格式支持
- ✅ 清晰的职责划分
- ✅ 简单的使用方式

**核心理念：数据就是数据，不要用版本号命名函数。**
