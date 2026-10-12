# Phase: Instruction Synthesis（指令合成）

为源图池（FFHQ/SFHQ/CelebAMask-HQ）合成**复杂编辑指令**（至少 3 处改动），用于补充学术数据集缺失的类目。

**状态**: ✅ Mini pipeline 已实现（100 条/数据集）

---

## 快速开始

### 一键运行（三个数据集各 100 条）

```bash
cd src
bash run_mini_pipeline.sh
```

### 手动分步运行

```bash
cd src

# 1. 抽样源图（各 100 条）
for ds in ffhq sfhq celebamask-hq; do
    python3 -m sample_source_pool --dataset $ds --target 100 \
        --output ../outputs/$ds/sampled_uids.jsonl
done

# 2. 下载图片
for ds in ffhq sfhq celebamask-hq; do
    python3 -m download_images \
        --input ../outputs/$ds/sampled_uids.jsonl \
        --output-dir ../outputs/$ds/images/
done

# 3. 生成复杂指令（multimodal LLM 看图）
for ds in ffhq sfhq celebamask-hq; do
    python3 -m generate_complex_inst \
        --input ../outputs/$ds/sampled_uids.jsonl \
        --images ../outputs/$ds/images/ \
        --output ../outputs/$ds/generated_instructions.jsonl \
        --model gemini-2.0-flash-exp
done

# 4. 用 Phase 04 标注器验证
for ds in ffhq sfhq celebamask-hq; do
    python3 -m validate_with_04 \
        --input ../outputs/$ds/generated_instructions.jsonl \
        --output ../outputs/$ds/validated.jsonl \
        --engine gemini-3.6-flash
done
```

---

## 增量扩展（100 → 1000）

所有脚本支持断点续跑，直接改 `--target` 数字：

```bash
# 扩展到 1000 条
for ds in ffhq sfhq celebamask-hq; do
    python3 -m sample_source_pool --dataset $ds --target 1000 \
        --output ../outputs/$ds/sampled_uids.jsonl
done

# 其他步骤同上（自动跳过已完成的）
```

---

## 核心逻辑

### 1. `sample_source_pool.py`
- 从 `02_unified_parser/outputs/unified_source_pool.jsonl` 抽样
- 支持增量：读取已有记录，只抽新的
- 输出：`sampled_uids.jsonl`（uid + src_image_ref）

### 2. `download_images.py`
- 下载 `src_image_ref` 指向的图片
- 断点续传：扫描 `images/` 目录，跳过已下载的
- 失败记录写入 `download_failed.jsonl`

### 3. `generate_complex_inst.py`
- **核心**：用 multimodal LLM（Gemini 2.0 Flash Exp）看图生成指令
- Prompt 要求：至少 3 处改动，覆盖 face/hair/body/clothing 等多类目
- 断点续跑：跳过已生成的 uid
- 输出：`generated_instructions.jsonl`

### 4. `validate_with_04.py`
- 调用 Phase 04 的 LLM 标注器，给指令打 taxonomy v2 标签
- 输出统计：
  - is_human_centric 比例（目标 >95%）
  - 平均 edits 数（目标 >=3）
  - part 分布（face/hair/body/clothing/...）
- 输出：`validated.jsonl`

---

## 指令质量要求

**好指令**（至少 3 处改动）：
- ✅ "Change hair to blonde with loose curls, add smoky eye makeup, and make the expression more cheerful"
- ✅ "Add red lipstick, change eyebrow shape to arched, darken hair color to black, and add subtle blush"
- ✅ "Transform hairstyle to bob cut, apply natural makeup with mascara, and change clothing to formal suit"

**坏指令**（太简单）：
- ❌ "Make the person look better" (vague, 1 edit)
- ❌ "Change hair color" (1 edit)
- ❌ "Beautify face" (vague)

---

## 目录结构

```
03_instruction_synthesis/
├── src/
│   ├── sample_source_pool.py
│   ├── download_images.py
│   ├── generate_complex_inst.py
│   ├── validate_with_04.py
│   └── run_mini_pipeline.sh        一键运行脚本
├── outputs/
│   ├── ffhq/
│   │   ├── sampled_uids.jsonl
│   │   ├── images/
│   │   ├── generated_instructions.jsonl
│   │   └── validated.jsonl
│   ├── sfhq/
│   └── celebamask-hq/
└── README.md
```

---

## 依赖

- **Phase 02 输出**：`unified_source_pool.jsonl`（源图池）
- **Phase 04 代码**：复用 LLM 客户端和标注器
- **Multimodal LLM**：Gemini 2.0 Flash Exp（或其他支持 vision 的模型）
- **Python 包**：`requests`, `Pillow`

---

## 下一步

验证通过后（平均 edits ≥3，is_human_centric >95%），扩展到全量：
1. 各数据集抽 5000+ 条
2. 合成指令
3. 喂给 `C_image_processing` 生成目标图
4. 并入主 pipeline
