# 重构总结：图像生成 API 统一接口

## 背景

原来的 `07/generate_targets.py` 直接实现了图像生成的 HTTP 调用逻辑，没有遵循 `06/llm_client.py` 的设计模式。这导致：
- 缺少统一的重试/验证机制封装
- 与 `call_llm_refine` / `call_mllm_refine` 接口风格不一致
- 调用方需要自己处理错误和重试逻辑

## 重构方案

### 1. 新增 `07/llm_client/image_edit_client.py`

创建了统一的图像编辑 API 调用接口，完全模仿 `llm_client.py` 的设计：

```python
def call_image_edit_refine(
    src_image_path: str,
    instruction: str,
    engine: str = DEFAULT_IMAGE_MODEL,
    size: str = "auto",
    max_retries: int = 3,
    timeout: int = DEFAULT_TIMEOUT,
    post_verification_func: Optional[Callable] = None,
    kwargs: Optional[dict] = None,
) -> bytes
```

**核心特性**：
- ✅ **统一接口风格**：与 `call_llm_refine` / `call_mllm_refine` 保持一致
- ✅ **自动重试**：429 rate limit 指数退避，5xx/408 重试
- ✅ **验证机制**：支持 `post_verification_func` 验证生成结果
- ✅ **模型注册**：从 `model_registry.py` 解析端点（base_url + api_key）
- ✅ **错误处理**：统一的异常类型（RuntimeError, ValueError, FileNotFoundError）
- ✅ **日志记录**：完整的请求/响应日志

### 2. 重构 `07/generate_targets.py`

将原来的直接 HTTP 调用改为委托给 `call_image_edit_refine()`：

**变化前**：
```python
# 180+ 行代码，直接处理 HTTP 请求、重试、错误
response = requests.post(url, headers=headers, files=files, data=data, timeout=timeout)
# ... 复杂的重试逻辑和错误处理
```

**变化后**：
```python
# 简洁的包装，核心逻辑委托给 image_edit_client
image_bytes = call_image_edit_refine(
    src_image_path=str(src_path),
    instruction=instruction,
    engine=model,
    size=size,
    max_retries=max_retries,
    timeout=timeout,
)
```

**保持兼容性**：
- `generate_one()` 函数签名不变
- 返回值格式不变（`{uid, status, path, bytes, ...}`）
- 调用方（01/03）无需修改

## 代码对比

### 架构层次

**重构前**：
```
07/src/
├── 01_collect_and_generate_candidates.py  ──┐
├── 03_loop_generate_until_pass.py         ──┼──> 直接依赖
└── generate_targets.py                     <─┘   (180+ 行，自己处理 HTTP)
```

**重构后**：
```
07/src/llm_client/
├── llm_client.py              (call_llm_refine, call_mllm_refine)
├── image_edit_client.py       (call_image_edit_refine) ← 新增
└── model_registry.py          (resolve_endpoint)

07/src/
├── 01_collect_and_generate_candidates.py  ──┐
├── 03_loop_generate_until_pass.py         ──┼──> 间接依赖
└── generate_targets.py                     <─┘   (140 行，委托给 image_edit_client)
```

### 代码量对比

| 文件 | 重构前 | 重构后 | 变化 |
|------|--------|--------|------|
| `generate_targets.py` | 183 行 | 147 行 | -36 行 |
| `image_edit_client.py` | 0 行 | 234 行 | +234 行 |
| **总计** | 183 行 | 381 行 | +198 行 |

**看起来增加了代码量，但实际收益是**：
- ✅ 解耦：图像 API 调用逻辑集中在 `image_edit_client.py`
- ✅ 复用：未来任何需要调用图像编辑 API 的地方都可以用同一个接口
- ✅ 可测试：`call_image_edit_refine()` 可以独立测试
- ✅ 一致性：与 `llm_client.py` 的设计风格完全一致

## 使用示例

### 基础用法

```python
from llm_client.image_edit_client import call_image_edit_refine

image_bytes = call_image_edit_refine(
    src_image_path="path/to/source.jpg",
    instruction="make the person smile",
    engine="gpt-image-2-c",
)

# 保存到文件
with open("output.png", "wb") as f:
    f.write(image_bytes)
```

### 带验证的用法

```python
def verify_image_size(image_bytes, min_size=1024, **kwargs):
    """验证生成的图片大小"""
    if len(image_bytes) < min_size:
        return False, None, f"Image too small: {len(image_bytes)} < {min_size}"
    return True, image_bytes, None

image_bytes = call_image_edit_refine(
    src_image_path="path/to/source.jpg",
    instruction="make the person smile",
    post_verification_func=verify_image_size,
    kwargs={"min_size": 2048},
)
```

### 在现有流程中使用（兼容旧接口）

```python
from generate_targets import generate_one

result = generate_one(
    rec={"uid": "123", "src_path": "path/to/source.jpg", "instruction": "smile"},
    out_path="output.png",
    base_url="",  # 不再使用，从 model_registry 读取
    api_key="",   # 不再使用，从 model_registry 读取
    model="gpt-image-2-c",
    size="auto",
    timeout=180,
    max_retries=3,
)

if result["status"] == "ok":
    print(f"✓ Generated: {result['path']}")
else:
    print(f"✗ Failed: {result['error']}")
```

## 验证结果

所有文件编译通过：
```bash
✓ 07/llm_client/image_edit_client.py
✓ 07/generate_targets.py
✓ 07/01_collect_and_generate_candidates.py
✓ 07/02_judge_and_select_best.py
✓ 07/03_loop_generate_until_pass.py
```

## 未来扩展

如果需要添加其他图像 API（如 text-to-image），可以在 `image_edit_client.py` 中添加：

```python
def call_text_to_image_refine(
    instruction: str,
    engine: str = DEFAULT_IMAGE_MODEL,
    size: str = "1024x1024",
    **kwargs
) -> bytes:
    """文生图 API 统一接口"""
    ...
```

或者创建 `image_model_client.py` 包含所有图像相关的 API：
```
07/llm_client/
├── llm_client.py           # 文本 LLM
├── image_edit_client.py    # 图像编辑
├── image_gen_client.py     # 文生图（未来）
└── model_registry.py       # 统一的模型注册
```

## 总结

✅ **完成的工作**：
1. 创建了 `07/llm_client/image_edit_client.py`（统一的图像编辑 API 接口）
2. 重构了 `07/generate_targets.py`（委托给 `call_image_edit_refine`）
3. 保持了向后兼容性（调用方无需修改）
4. 所有文件编译通过

✅ **收益**：
- 代码解耦，图像 API 调用逻辑集中管理
- 接口风格与 `llm_client.py` 一致
- 支持验证机制，可扩展
- 便于测试和维护

✅ **命名选择**：
- 采用 `image_edit_client.py` 而非 `image_model_client.py`
- 原因：当前只有图像编辑功能，未来如果有其他图像任务再扩展
- 与 `llm_client.py` 的命名风格一致（具体功能 + client）
