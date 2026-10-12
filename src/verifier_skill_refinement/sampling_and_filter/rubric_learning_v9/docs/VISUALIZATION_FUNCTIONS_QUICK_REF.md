# Visualization Functions Quick Reference

**Location**: `src/tools/batch_visualization.py`

三个函数，三个用途，不要用错：

---

## 1. `run_visualization_tools_full()`

**用途**：判断阶段，喂给 MLLM

**输入**：`aligned_src`, `aligned_tgt` (numpy arrays, BGR, uint8)

**返回**：
```python
{
    'overlay_color': {
        'status': 'success',
        'image': np.ndarray,  # RGB, shape (H, W, 3)
        'summary': 'Aligned images overlaid with color channels'
    },
    'canny_black': {...},
    ...  # 共 7 个工具
}
```

**特点**：
- 保留完整的 numpy arrays
- 供 `manager.py` 转 base64 后传给 LLM
- **不要**直接序列化到 JSON（会失败或产生巨大文件）

**调用者**：
- `src/orchestrator/judge_one.py:375` - 判断流程

---

## 2. `run_visualization_tools_metadata()`

**用途**：轻量级调用，只要元数据

**输入**：`aligned_src`, `aligned_tgt` (numpy arrays, BGR, uint8)

**返回**：
```python
{
    'overlay_color': {
        'status': 'success',
        'summary': 'Aligned images overlaid with color channels'
        # 注意：无 'image' 字段
    },
    'canny_black': {...},
    ...
}
```

**特点**：
- 不返回图像数据，体积小
- 可直接序列化到 JSON
- **不能**用于 LLM 判断（LLM 看不到图）

**调用者**：
- 当前未使用（曾用于判断，但已废弃）
- 保留供未来"只需工具执行状态"的场景

---

## 3. `run_visualization_tools_with_images()`

**用途**：报告生成，嵌入 HTML

**输入**：`src_path`, `tgt_path` (图像文件路径), `task_type` (对齐类型)

**返回**：
```python
{
    'overlay_color': 'iVBORw0KGgoAAAANSUhEUg...',  # base64 PNG
    'canny_black': 'iVBORw0KGgoAAAANSUhEUg...',
    ...
}
```

**特点**：
- 从路径加载图像
- 用指定的 `task_type` 做对齐（与判断时一致）
- 返回 base64 编码的 PNG，可直接嵌入 HTML
- **必须**传入 `task_type`，否则可能与判断不一致

**调用者**：
- `scripts/generate_annotation_report.py:181` - HTML 报告生成

**示例**：
```python
# 从判断记录读取 task_type
task_type = case_data['tool_results']['task_type']

# 生成与判断时一致的辅助图
viz_b64 = run_visualization_tools_with_images(
    src_path='/path/to/src.jpg',
    tgt_path='/path/to/tgt.jpg',
    task_type=task_type  # 'zoom', 'non_zoom', 'similarity'
)

# 嵌入 HTML
html = f'<img src="data:image/png;base64,{viz_b64["overlay_color"]}">'
```

---

## 使用决策树

```
需要运行可视化工具？
├─ 是 → 用于什么？
│   ├─ 喂给 LLM 判断
│   │   → run_visualization_tools_full()
│   │   → 传 numpy arrays
│   │   → 返回带 'image' 的字典
│   │
│   ├─ 生成 HTML 报告
│   │   → run_visualization_tools_with_images()
│   │   → 传路径 + task_type
│   │   → 返回 base64 字符串
│   │
│   └─ 只要执行状态（不需要图）
│       → run_visualization_tools_metadata()
│       → 传 numpy arrays
│       → 返回只有 status/summary 的字典
│
└─ 否 → 不调用任何函数
```

---

## 常见错误

### ❌ 错误 1：判断时用了 metadata 版本
```python
# 错误
viz = run_visualization_tools_metadata(aligned_src, aligned_tgt)
all_tool_results['visualization'] = viz  # LLM 看不到图
```

**后果**：`manager.py:486` 的 `if img_array is not None` 永远跳过，LLM 收不到辅助图。

**正确做法**：
```python
viz = run_visualization_tools_full(aligned_src, aligned_tgt)
all_tool_results['visualization'] = viz
```

---

### ❌ 错误 2：报告生成时未传 task_type
```python
# 错误
viz = run_visualization_tools_with_images(src_path, tgt_path)  # 会重新推断 task_type
```

**后果**：报告展示的辅助图与判断时看到的不一致（比如判断用了 SIFT 对齐，报告用了仿射对齐）。

**正确做法**：
```python
task_type = case_data['tool_results']['task_type']
viz = run_visualization_tools_with_images(src_path, tgt_path, task_type=task_type)
```

---

### ❌ 错误 3：直接序列化 full 版本的返回值
```python
# 错误
viz = run_visualization_tools_full(aligned_src, aligned_tgt)
json.dump(viz, f)  # 失败或产生 700MB 文件
```

**后果**：JSON 无法序列化 numpy 数组，或者转成嵌套列表后文件巨大。

**正确做法**：
```python
viz_full = run_visualization_tools_full(aligned_src, aligned_tgt)
# ... 用于判断 ...
viz_stripped = _strip_visualization_images(viz_full)  # 剥离 'image' 字段
json.dump(viz_stripped, f)  # 只存元数据
```

---

## 数据流示意图

```
judge_one() 判断流程：
  ↓
run_alignment_tools() → aligned_src, aligned_tgt (numpy)
  ↓
run_visualization_tools_full() → {tool: {status, image(numpy), summary}}
  ↓
manager.py 遍历 image 字段 → 转 base64 → 传给 LLM
  ↓
LLM 看到 7 张辅助图 → 做出判断
  ↓
_strip_visualization_images() → 剥离 image 字段
  ↓
保存到 JSONL → {tool: {status, summary}}  # < 50MB

---

generate_annotation_report.py 报告生成流程：
  ↓
读取 JSONL → 获取 src_path, tgt_path, tool_results.task_type
  ↓
run_visualization_tools_with_images(src_path, tgt_path, task_type)
  ↓
内部调用 _resolve_aligned_pair() → 用记录的 task_type 对齐
  ↓
run_visualization_tools() → 7 个工具
  ↓
_numpy_to_base64() → 每个 image 转 PNG base64
  ↓
返回 {tool: base64_string}
  ↓
嵌入 HTML <img src="data:image/png;base64,...">
```

---

## 相关文档

- `FIXES_20260920.md` - 为什么需要三个函数（问题 3 的详细解答）
- `VISUALIZATION_TOOLS_USAGE_GUIDE.md` - 7 种可视化工具的详细说明
- `QHEP_LAYERED_SELECTION_20260915_P0_CRITICAL.md` - Q-H-E-P 判断框架
