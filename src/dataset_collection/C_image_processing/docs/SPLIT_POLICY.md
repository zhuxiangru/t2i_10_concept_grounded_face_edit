# Target Generation 训练/测试集划分策略

> 原路径 `01_sample_for_test/docs/SAMPLING_STRATEGY.md`，2026-08-21 移到这里。
> 原目录名带 "sample_for_test"，但本文讲的是**训练/测试集划分与排除策略**，
> 与那个已归档的 smoke 抽样脚本无关。`01_sample_for_test/` 已移入
> `src/dataset_collection/_archive/`。

## 采样来源

**输入数据**：`04_filter_instruction_llm/outputs/gpt2_labeled.jsonl`
- 47,797 条已有 GPT-Image-2 target 图片的记录
- 每条都有 Taxonomy v2 标注（is_human_centric=true）

## 采样目标

从已生成的 GPT-Image-2 图片中，选择用于：
1. 训练数据集
2. 测试/验证集
3. 质量评估

## Part 分布（采样前）

| Part (一级) | Aspect (二级) | 数量 | Part 占比 | Aspect 占全部比 |
|-------------|---------------|------|-----------|-----------------|
| **face** | | **4,549** | **9.5%** | |
| | expression | 3,226 | | 6.7% |
| | features | 735 | | 1.5% |
| | skin | 393 | | 0.8% |
| | makeup | 140 | | 0.3% |
| | other | 55 | | 0.1% |
| **hair** | | **4,447** | **9.3%** | |
| | head_hair | 4,250 | | 8.9% |
| | facial_hair | 196 | | 0.4% |
| **body** | | **5,951** | **12.5%** | |
| | limbs | 2,670 | | 5.6% |
| | pose_gesture | 2,408 | | 5.0% |
| | shape | 502 | | 1.1% |
| | other | 371 | | 0.8% |
| **clothing** | | **6,952** | **14.5%** | |
| | outfit | 2,937 | | 6.1% |
| | shirt | 1,344 | | 2.8% |
| | jacket_coat | 1,141 | | 2.4% |
| | dress | 607 | | 1.3% |
| | other | 280 | | 0.6% |
| | shoes | 244 | | 0.5% |
| | tie | 170 | | 0.4% |
| | pants | 164 | | 0.3% |
| | skirt | 65 | | 0.1% |
| **accessory** | | **6,906** | **14.4%** | |
| | other | 3,162 | | 6.6% |
| | hat | 1,622 | | 3.4% |
| | bag | 511 | | 1.1% |
| | necklace | 354 | | 0.7% |
| | glasses | 281 | | 0.6% |
| | scarf | 244 | | 0.5% |
| | mask | 215 | | 0.4% |
| | sunglasses | 179 | | 0.4% |
| | bracelet | 134 | | 0.3% |
| | earring | 108 | | 0.2% |
| | ring | 96 | | 0.2% |
| **person** | | **18,951** | **39.6%** | |
| | style | 7,557 | | 15.8% |
| | presence | 6,169 | | 12.9% |
| | identity | 2,894 | | 6.1% |
| | age | 1,196 | | 2.5% |
| | gender | 1,135 | | 2.4% |
| **other_human** | | **41** | **0.1%** | |
| | (null) | 41 | | 0.1% |
| **总计** | | **47,797** | **100.0%** | |

## 采样策略

（待定）

## 数据源分布

| Source Subset | 数量 | 占比 |
|---------------|------|------|
| omniedit/original | 11,495 | 24.0% |
| pico/sft | 10,832 | 22.7% |
| omniedit/complex | 9,832 | 20.6% |
| hqedit/generate | 6,141 | 12.8% |
| pico/multi-turn | 3,970 | 8.3% |
| omniedit/rewrite | 3,486 | 7.3% |
| pico/preference | 1,520 | 3.2% |
| ultraedit | 521 | 1.1% |

## 质量考虑

### 训练集 vs 测试集划分原则

**训练集应排除以下挑战性数据**（这些应放入测试集）：

1. **多目标/多人编辑**
   - 识别方式：`verifier_category = "multi_person_edit"`
   - 数量：4,518 条（9.5%）
   - 原因：涉及多个同类物体或多人场景，语义较复杂

2. **低分辨率图像**
   - 识别方式：扫描图片实际尺寸
   - 阈值：短边 < 512 或长边 < 768
   - 原因：考验模型在低清晰度下的边缘识别与生成

3. **低美学评分图像**
   - 当前数据：无 LAION 来源（已满足）
   - 识别方式：如需进一步筛选，可用 CLIP aesthetic 评分

### 具体筛选步骤

#### 步骤1：排除多人编辑
```python
# 过滤掉 multi_person_edit
train_data = [rec for rec in data 
              if rec.get('verifier_category') != 'multi_person_edit']
```

**影响：**
- 排除前：47,797 条
- 排除后：43,279 条（保留 90.5%）
- person 类别从 18,951 → 14,808 条

#### 步骤2：检查图片分辨率
```python
# 扫描图片，过滤低分辨率
from PIL import Image
low_res = []
for rec in train_data:
    img_path = rec['gpt2_image']
    img = Image.open(img_path)
    if img.width < 512 or img.height < 512:
        low_res.append(rec)
```

**建议阈值：**
- 最小值：短边 >= 512

> ⚠ **原文这里写的"推荐值：短边 >= 768（更安全）"对本批数据是错的。**
> `../05_filter_src_image/README.md` 对 pico 源图 2000 张随机样本实测：
> 短边 < 768 会砍掉 **61.4%**，而 512 只砍 1.8%。
> 根因是池子分辨率本身就低（Open Images 原生，短边中位数 685），
> 不是 LAION 那种可以奢侈挑高分辨率的量级。**按 512 走，不要用 768。**

#### 步骤3：（可选）美学评分
- 当前数据无 LAION 来源，美学质量相对有保证
- 如需进一步筛选，使用 CLIP aesthetic predictor

### 筛选后的预期分布

假设排除 multi_person_edit 后：

| Part | 排除前 | 排除后 | 变化 |
|------|--------|--------|------|
| face | 4,549 | ~4,515 | -0.7% |
| hair | 4,447 | ~4,414 | -0.7% |
| body | 5,951 | ~5,870 | -1.4% |
| clothing | 6,952 | ~6,799 | -2.2% |
| accessory | 6,906 | ~6,834 | -1.0% |
| person | 18,951 | ~14,808 | **-21.9%** |
| other_human | 41 | ~39 | -4.9% |
| **总计** | **47,797** | **~43,279** | **-9.5%** |

person 类别受影响最大（因为 multi_person_edit 主要被标注为 person/presence）。

### 需要过滤的其他情况
1. **原图↔指令不匹配**
   - 通过 `../06_match_src_image_instruction/` 检测（🚧 尚未实现，目前只有 README）
   - 例如：指令说"remove hat"但原图无帽子

2. **图片生成失败**
   - 检查 `gpt2_image` 路径是否存在
   - 检查图片是否损坏

3. **标注质量问题**
   - `edits` 为空
   - part/aspect/operation 缺失

### 优先级排序
1. **高优先级**：单一 part 的编辑（更清晰）
2. **中优先级**：跨 part 但主次分明
3. **低优先级**：多 part 混合且难以区分

## 采样输出

**输出文件**：
- `outputs/sampled_for_generation.jsonl` — 采样后的记录
- `outputs/sampling_stats.json` — 采样统计

**输出字段**：
- 保留原始记录的所有字段
- 添加 `sampling_priority`：high/medium/low
- 添加 `sampled_reason`：说明为何被选中

> ⚠ 上面两个输出文件是**设计意图，尚未有脚本产出**。

## 后续流程

```
05_filter_src_image/      原图质量筛查（分辨率/美学评分）
                              ⚠ 只打分出 HTML，阈值待定，
                                filter_by_score.py 未写 → 尚无 keep/drop 出口
    ↓
06_match_src_image_instruction/ 图文匹配（原图↔指令一致性，VLM）
                              🚧 空壳，只有 README + TODO
    ↓
07_generate_tgt_image/          生成 target 图片（唯一能跑的一环）
```

> 原图里这条链前面还有一步 `01_sample_for_test/`（smoke 抽样），
> 已归档 —— 抽样职责被 `07_generate_tgt_image/scripts/run_generate.sh`
> 的 `--start_idx/--end_idx` 取代。

## 实现脚本

（无）本文档目前只是策略，`sample_by_part.py` / `sample_by_verifier.py` /
`analyze_distribution.py` 均**未实现**，不要按名字去找。
