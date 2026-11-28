# size 参数逻辑更新

## 修改总结

将 `size` 参数的处理逻辑从 `generate_one()` 移到了 `call_image_edit_refine()` 内部，实现了更合理的默认行为。

---

## 修改前的问题

**之前的逻辑**：
```python
# generate_one() 里
if size == "auto":
    size = _infer_size_from_image(str(src_path))  # 转成 "1920x1080"
    
# call_image_edit_refine() 的默认参数
def call_image_edit_refine(..., size: str = "auto", ...):
```

**问题**：
1. 默认值 `size="auto"` 会传给 API，但 API 的 `"auto"` 行为不可预测（可能改变宽高比）
2. 需要在 `generate_one()` 里手动判断并转换
3. 职责不清晰（业务逻辑层处理技术细节）

---

## 修改后的逻辑

**现在的逻辑**：
```python
# call_image_edit_refine() 的默认参数
def call_image_edit_refine(..., size: Optional[str] = None, ...):
    """
    Args:
        size: 图片尺寸（支持的值）
            - None（默认）: 自动读取原图尺寸，保持原图宽高比（推荐）
            - "1024x1024", "1024x768", "768x1024" 等: 明确指定尺寸
            - "auto": 让 gpt-image-2 模型自动选择输出分辨率
                     ⚠️ 注意：模型会自动选择输出分辨率，但这个自动选择可能不会保持原图比例，
                     你无法保证它生成的图和原图是相同比例
    """
    # 如果 size 为 None（默认），自动读取原图尺寸
    if size is None:
        if Image is None:
            log.warning("PIL not available, cannot infer image size, using size='auto'")
            size = "auto"
        else:
            try:
                with Image.open(src_path) as img:
                    width, height = img.size
                    size = f"{width}x{height}"
                    log.info(f"Auto-inferred size from source image: {size}")
            except Exception as e:
                log.warning(f"Failed to infer size from {src_path}: {e}, using size='auto'")
                size = "auto"
    
    # 传给 API（此时 size 已经是 "1920x1080" 或 "auto" 或用户指定的值）
    data = {
        "size": size,
        ...
    }
```

**generate_one() 简化了**：
```python
def generate_one(..., size, ...):
    # 不需要任何 size 处理，直接传下去
    image_bytes = call_image_edit_refine(
        src_image_path=str(src_path),
        instruction=instruction,
        size=size,  # None 或用户指定的值
        ...
    )
```

---

## 优势

### 1. **更合理的默认行为**
- ✅ 默认保持原图宽高比（`size=None` → 自动读取原图尺寸）
- ✅ 用户可以覆盖（传 `"1024x1024"` 或 `"auto"`）
- ✅ 避免了 `"auto"` 的不可预测行为

### 2. **职责更清晰**
- ✅ `call_image_edit_refine()` 负责处理尺寸逻辑（技术细节）
- ✅ `generate_one()` 只负责业务流程（不关心尺寸如何推断）

### 3. **调用更简单**
```python
# 最简单的用法（保持原图比例）
call_image_edit_refine(
    src_image_path="image.jpg",
    instruction="make smile",
    # size 不传，默认 None，自动读取原图尺寸
)

# 指定尺寸
call_image_edit_refine(
    src_image_path="image.jpg",
    instruction="make smile",
    size="1024x1024",  # 明确指定
)

# 使用 API 的 auto（不推荐，可能改变比例）
call_image_edit_refine(
    src_image_path="image.jpg",
    instruction="make smile",
    size="auto",  # 让 API 自己决定
)
```

---

## 删除的内容

### 删除了 `_infer_size_from_image()` 函数
**原因**：
- 这个函数是独立的工具函数，但实际上只在 `call_image_edit_refine()` 内部使用
- 将逻辑内联到 `call_image_edit_refine()` 更简洁，减少了不必要的导出

**之前**：
```python
from .llm_client.image_model_client import call_image_edit_refine, _infer_size_from_image

if size == "auto":
    size = _infer_size_from_image(str(src_path))
```

**现在**：
```python
from .llm_client.image_model_client import call_image_edit_refine

# 不需要任何处理，直接传 size（None 或用户指定的值）
call_image_edit_refine(..., size=size, ...)
```

---

## 关于 gpt-image-2 的 `size="auto"`

根据文档和测试：
- ✅ **API 接受 `size="auto"`**（不会报错）
- ⚠️ **但 `"auto"` 不保证保持原图比例**
  - 模型会自动选择输出分辨率
  - 可能会改变宽高比（例如：输入 1920×1080，输出 1384×1136）
  - **不可预测**：你无法保证它生成的图和原图是相同比例

**所以默认行为（`size=None`）更可靠**：
- 明确传 `size="{width}x{height}"` 给 API
- 保证输出和输入是相同比例

---

## 修改的文件

1. **07/llm_client/image_model_client.py**
   - 修改 `call_image_edit_refine()` 的 `size` 参数默认值：`"auto"` → `None`
   - 添加 `size is None` 的处理逻辑（自动读取原图尺寸）
   - 删除 `_infer_size_from_image()` 函数（逻辑内联）
   - 更新文档注释（说明 `None` / 明确尺寸 / `"auto"` 的区别）

2. **07/generate_targets.py**
   - 删除 `_infer_size_from_image` 的 import
   - 删除 `if size == "auto"` 的处理逻辑
   - 简化 `generate_one()` 函数（直接传 `size` 参数）

---

## 测试建议

测试不同的 `size` 参数行为：

```python
# 测试 1：默认行为（size=None，应该保持原图比例）
generate_one(rec, out_path, ..., size=None, ...)
# 预期：输入 1920×1080 → 输出 1920×1080

# 测试 2：明确指定尺寸（强制改变比例）
generate_one(rec, out_path, ..., size="1024x1024", ...)
# 预期：输入 1920×1080 → 输出 1024×1024

# 测试 3：使用 API 的 auto（不推荐）
generate_one(rec, out_path, ..., size="auto", ...)
# 预期：输入 1920×1080 → 输出 ?（API 自己决定，可能不保持比例）
```

---

## 总结

✅ **更合理的默认行为**：`size=None` 自动保持原图比例  
✅ **职责更清晰**：尺寸处理逻辑在 API 封装层  
✅ **调用更简单**：业务代码不需要关心尺寸如何推断  
✅ **向后兼容**：用户仍然可以传 `"1024x1024"` 或 `"auto"`  
✅ **文档更清晰**：明确说明了三种 `size` 值的行为差异
