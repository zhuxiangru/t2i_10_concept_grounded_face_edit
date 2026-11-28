# 简化版图片生成脚本

这个目录包含简化版的图片生成脚本，用于快速生成少量样本而无需完整的 rubric 判定流程。

## 文件说明

- `src/simple_generate.py` - 主要生成脚本
- `scripts/run_sample_for_rubric.sh` - Shell 入口脚本

## 与完整流程的区别

| 特性 | 完整流程 (run.sh) | 简化流程 (run_sample_for_rubric.sh) |
|------|------------------|------------------------|
| 判定 | 使用 rubric_learning_v6 | 无判定，图片存在即接受 |
| 池子复用 | 支持 edited_ref 和 source_hash | **完全支持池子复用** |
| 已生成图检查 | 检查 gen1/gen2/gen3 | **完全支持** |
| 采样 | 全量或指定范围 | top50/random/all 三种模式 |
| 并发控制 | 判定和生成分别控制 | 串行处理 |
| 适用场景 | 生产环境批量生成 | 快速采样和测试 |

## 阶梯顺序

与完整流程 `run.sh` 一致，按以下顺序查找/生成图片：

1. **edited_ref** - 数据集自带的图（nano-banana 生成的）
2. **source_hash** - 之前用 gpt-image-2 生成过的图（同源图 + 同指令）
3. **gen1/gen2/gen3** - 已经生成在盘上的图（检查 `gen_pool_dir` 下是否存在）
4. **新生成** - 调用 API 生成新图（只有前面都没有才会调用）

**与完整流程的关键区别**：不使用 rubric 判定，只要图片文件存在就接受。

## 使用方法

### 基本用法

```bash
# 从 sft 采样 top50，收集最多 10 张
bash scripts/run_sample_for_rubric.sh pico sft

# 从所有 subset 采样
bash scripts/run_sample_for_rubric.sh pico all
```

### 自定义参数

```bash
# 收集 20 张图片
MAX_IMAGES=20 bash scripts/run_sample_for_rubric.sh pico sft

# 使用随机采样模式
SAMPLE_MODE=random bash scripts/run_sample_for_rubric.sh pico sft

# 处理所有记录（不采样）
SAMPLE_MODE=all bash scripts/run_sample_for_rubric.sh pico sft

# 更换随机种子
SEED=123 bash scripts/run_sample_for_rubric.sh pico sft

# 组合使用
MAX_IMAGES=15 SAMPLE_MODE=random SEED=456 bash scripts/run_sample_for_rubric.sh pico preference
```

### 更换数据档位

与 `run.sh` 一样，可以指定不同的阈值档：

```bash
# 使用 512_5_5 档
MIN_SHORT_SIDE=512 MIN_AESTHETIC_SCORE=5.5 MIN_IMAGE_AESTHETIC=5 \
    bash scripts/run_sample_for_rubric.sh pico sft
```

## 参数说明

| 环境变量 | 默认值 | 说明 |
|---------|--------|------|
| MAX_IMAGES | 10 | 最多收集多少张图片 |
| SAMPLE_MODE | top50 | 采样模式：top50/random/all |
| SEED | 42 | 随机种子（用于 random 模式） |
| MIN_SHORT_SIDE | 1024 | 图片最短边阈值 |
| MIN_AESTHETIC_SCORE | 5.5 | 美学分数阈值 |
| MIN_IMAGE_AESTHETIC | 6 | 图片美学分数阈值 |

## 输出格式

生成的 `selected_images.jsonl` 每行包含：

```json
{
  "uid": "pico_sft_230078_v0",
  "pool_path": "/path/to/image.png",
  "accepted_from": "edited_ref"
}
```

`accepted_from` 可能的值：
- `edited_ref` - 来自数据集自带的图
- `source_hash` - 来自之前生成的图（同源图同指令）
- `gen1`, `gen2`, `gen3`, ... - 来自已生成或新生成的图

## 输出目录结构

```
outputs/pico-banana-400k/pico/{subset}/{TIER}/{MIN_IMAGE_AESTHETIC}/simple_gen/
├── selected_images.jsonl          # 收集结果索引

data/generated_image_pool/pico-banana-400k/{subset}/simple_gen/generator/gpt-image-2/round0/png/
├── {uid}/
│   ├── gen1.png
│   ├── gen2.png
│   └── ...
```

## 断点续传

脚本会检查 `selected_images.jsonl` 中已有的记录，跳过已收集的 uid，支持多次运行：

```bash
# 第一次运行：收集 10 张
bash scripts/run_simple.sh pico sft

# 第二次运行：再收集 10 张（总共 20 张）
MAX_IMAGES=20 bash scripts/run_simple.sh pico sft
```

## 池子复用示例

假设你已经运行过完整流程 `run.sh`，现在想快速收集 10 张样本：

```bash
# 脚本会自动复用：
# 1. 数据集自带的图（如果质量好）
# 2. 完整流程已经生成的图（gen1/gen2/gen3）
# 3. 只有前两者都不够时才调用 API 生成新图

bash scripts/run_simple.sh pico sft
```

## 注意事项

1. **无质量保证**：此脚本不进行质量判定，图片存在即接受。仅用于快速测试和样本采集。

2. **API 调用成本**：只有池子和已生成图都不够时才会调用 API。如果池子里图多，可能完全不调用 API。

3. **采样多样性**：
   - `top50` 模式：取输入文件的前 50 条记录，按阶梯查找
   - `random` 模式：随机采样最多 `MAX_IMAGES * 3` 条作为候选池
   - `all` 模式：使用全部记录，打乱顺序处理

4. **与完整流程的兼容性**：
   - 输出目录独立（`simple_gen/`），不会影响完整流程的结果
   - **可以复用完整流程生成的图**（检查 `gen_pool_dir` 下的 gen1/gen2/gen3）
   - 新生成的图写入独立目录，不与完整流程混淆

5. **图片查找优先级**：
   - 先检查数据集自带的图（最便宜）
   - 再检查之前生成过的图（免费）
   - 再检查已经在盘上的 gen 图（免费）
   - 最后才调用 API 生成新图（要花钱）

## 常见用例

### 快速测试新指令

```bash
# 从 preference 随机采样 5 张测试
MAX_IMAGES=5 SAMPLE_MODE=random bash scripts/run_simple.sh pico preference
```

### 收集不同来源的样本

```bash
# 从所有 subset 各采样一些，总共 30 张
MAX_IMAGES=30 SAMPLE_MODE=random bash scripts/run_simple.sh pico all
```

### 复用现有图片池

```bash
# 尽量从池子里捞图，只有不够才生成
# 如果池子里有很多图，可能完全不调用 API
MAX_IMAGES=10 SAMPLE_MODE=top50 bash scripts/run_simple.sh pico sft
```

### 查看收集了多少张图

```bash
# 运行后查看
wc -l outputs/pico-banana-400k/pico/sft/1024_5_5/6/simple_gen/selected_images.jsonl

# 查看来源分布
cat outputs/pico-banana-400k/pico/sft/1024_5_5/6/simple_gen/selected_images.jsonl | \
    jq -r '.accepted_from' | sort | uniq -c
```

