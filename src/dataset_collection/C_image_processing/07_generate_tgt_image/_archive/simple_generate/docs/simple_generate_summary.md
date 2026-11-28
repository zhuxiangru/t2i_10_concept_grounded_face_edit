# 简化版图片生成脚本 - 项目总结

## 创建的文件

1. **`src/simple_generate.py`** - 主要生成脚本（~500 行）
2. **`scripts/run_sample_for_rubric.sh`** - Shell 入口脚本
3. **`docs/simple_generate_usage.md`** - 详细使用文档

## 核心功能

### 完整的阶梯复用逻辑（与 run.sh 一致）

脚本会按以下顺序查找图片，**只有前面都没有才会生成新图**：

1. ✅ **edited_ref** - 检查数据集自带的图（nano-banana 生成的）
2. ✅ **source_hash** - 检查之前生成过的图（同源图 + 同指令）
3. ✅ **gen1/gen2/gen3** - 检查已经在盘上的生成图
4. ✅ **新生成** - 调用 API 生成新图（最后一步）

### 与完整流程的区别

唯一的区别是：**不使用 rubric 判定**。只要图片文件存在就接受，不检查质量。

其他所有逻辑都与 `run.sh` 保持一致：
- ✅ 复用两个池子（edited_ref、source_hash）
- ✅ 检查已生成的图（gen1/gen2/gen3）
- ✅ 支持断点续传
- ✅ 输入输出格式完全兼容

## 快速开始

### 基本使用（收集 10 张）

```bash
# 基本用法：从 sft 采样 top50，收集 10 张
bash scripts/run_sample_for_rubric.sh pico sft

# 从所有 subset 收集
bash scripts/run_sample_for_rubric.sh pico all

# 自定义数量
MAX_IMAGES=20 bash scripts/run_sample_for_rubric.sh pico sft

# 随机采样
SAMPLE_MODE=random bash scripts/run_sample_for_rubric.sh pico sft
```

## 输出示例

`selected_images.jsonl` 每行：

```json
{
  "uid": "pico_sft_231829_v0",
  "pool_path": "/path/to/image.png",
  "accepted_from": "edited_ref"
}
```

`accepted_from` 可能的值：
- `edited_ref` - 来自数据集
- `source_hash` - 来自之前生成的池子
- `gen1`, `gen2`, `gen3` - 来自已生成或新生成的图

## 成本控制

由于完整的池子复用逻辑，如果池子里图片充足，可能**完全不调用 API**：

1. 先检查数据集自带的 11 张图（免费）
2. 再检查之前生成的池子（免费）
3. 再检查已经在盘上的 gen 图（免费）
4. 只有都不够才调用 API（花钱）

## 使用场景

### ✅ 适用

- 快速采样测试（不需要质量判定）
- 收集样本用于人工审核
- 验证指令是否能生成图片
- 从现有池子快速收集图片

### ❌ 不适用

- 生产环境批量生成（应该使用完整的 `run.sh`）
- 需要质量保证的场景（没有 rubric 判定）

## 验证脚本正确性

```bash
# 1. 语法检查（已通过）
python -m py_compile src/simple_generate.py

# 2. 查看帮助信息
python -m src.simple_generate --help

# 3. 运行测试（收集 3 张）
MAX_IMAGES=3 bash scripts/run_sample_for_rubric.sh pico sft

# 4. 查看结果
cat outputs/pico-banana-400k/pico/sft/1024_5_5/6/simple_gen/selected_images.jsonl

# 5. 查看来源分布
cat outputs/pico-banana-400k/pico/sft/1024_5_5/6/simple_gen/selected_images.jsonl | \
    jq -r '.accepted_from' | sort | uniq -c
```

## 注意事项

1. **无质量保证** - 图片存在即接受，不检查是否符合指令
2. **独立输出目录** - 使用 `simple_gen/` 目录，不影响完整流程
3. **完整池子支持** - 可以复用 `run.sh` 生成的所有图片
4. **断点续传** - 支持多次运行累加到目标数量

## 文件位置

```
07_generate_tgt_image/
├── src/
│   └── simple_generate.py                # 主脚本
├── scripts/
│   └── run_sample_for_rubric.sh          # 入口脚本
└── docs/
    ├── simple_generate_usage.md          # 详细文档
    └── simple_generate_summary.md        # 本文档
```
