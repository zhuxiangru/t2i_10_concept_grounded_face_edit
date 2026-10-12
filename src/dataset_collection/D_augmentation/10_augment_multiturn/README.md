# Phase 5: Multi-Turn Augmentation（多轮数据增强）

**状态**: 🚧 占位 - 待实现

**依赖**: Phase 2 输出 (`02_unified_parser/outputs/unified_all.jsonl`)

**范围**: 仅处理 Multi-Turn 数据（Pico Multi-Turn, SEED-20K）

**注**: Single-Turn 数据的增强不在此模块范围内

---

## 目标

对 Multi-Turn 序列数据进行增强，扩大数据集规模 10-30 倍。

---

## 核心策略

### 问题
Multi-Turn 的中间图是模型生成的，质量可能很低：
- Stable Diffusion 的伪影
- Nano-Banana 模型的质量递减
- 累积误差

### 解决方案
**用真实照片替换中间图 + 质量过滤**

```
原始序列: A(原图) → B(模型) → C(模型) → D(模型)
增强策略: A(原图) → B'(真实照片) → C'(真实照片) → D'(真实照片)

其中 B'/C'/D' 从数据池（FFHQ, SFHQ, CelebA等）中选择
```

---

## 增强策略（仅 Multi-Turn）

### 策略 1: Multi-Step Synthesis（多步合成）

从序列级记录合成不同跨度的训练样本：

```
原始序列: A → B → C → D → E (4个指令)

Phase 2 输出:
  序列级: pico_101_v0
  Turn级: turn0-1, turn1-2, turn2-3, turn3-4 (单步)

Phase 5 合成:
  turn0-2: A + [inst0, inst1] → C        (2步合成)
  turn0-3: A + [inst0, inst1, inst2] → D (3步合成)
  turn0-4: A + [inst0, inst1, inst2, inst3] → E (全链)
```

**优点**：
- 技术简单（从 `source_info.sequence` 读取）
- 数据质量高（直接从原始序列合成）
- 不依赖外部资源

**实现位置**: `scripts/synthesize_multi_step.py`

---

### 策略 2: Turn 0 Source Replacement（Turn 0 源图替换）

仅对 **Turn 0** 用真实照片替换 source：

```python
原始: pico_101_v0_turn0-1  src=original.jpg  inst="暖色调"
增强: 
  pico_101_v0_turn0-1_aug_001  src=ffhq_00123.jpg  inst="暖色调"
  pico_101_v0_turn0-1_aug_002  src=ffhq_00456.jpg  inst="暖色调"
  ...  ×100
  
数据量: 70K → 7M 候选对 → 700K-2.1M 通过质量检测
```

**为什么只替换 Turn 0？**
- Turn 0 的指令是独立的（不依赖前序结果）
- Turn 1+ 的指令依赖前序上下文（如"把粉色天空改蓝色"）

**质量保证**: Phase 4 图文匹配检测自动过滤不匹配的组合

**实现位置**: `scripts/replace_turn0_sources.py`

---

## 预期效果

### 数据规模

```
输入 (Phase 2):
  Turn 0: 70K (Pico Multi-Turn + SEED-20K)

多步合成:
  turn0-2: 50K
  turn0-3: 30K
  turn0-4: 20K
  小计: 100K

源图替换 (Turn 0):
  70K × 100 候选 = 7M
  × 通过率 10-30% = 700K-2.1M ✅

总计: 800K - 2.2M 高质量样本 (10-30倍增长)
```

### 数据质量

- **全部是真实照片作为 source**（避免模型输出的伪影）
- **通过图文匹配检测**（Phase 4 自动过滤）
- **多样性提升**（不同场景、光照、风格）

---

## 目录结构（规划）

```
05_multiturn_augmentation/
├── README.md                         # 本文档
├── docs/
│   ├── MULTI_STEP_DESIGN.md          # 多步合成设计文档
│   └── TURN0_REPLACEMENT_STRATEGY.md # Turn 0 源图替换策略
├── scripts/
│   ├── synthesize_multi_step.py      # 策略1: 多步合成
│   ├── replace_turn0_sources.py      # 策略2: Turn 0 源图替换
│   ├── build_source_pool.py          # 构建真实照片池（FFHQ等）
│   └── run_augmentation.py           # 主流程
├── src/
│   ├── multi_step_synthesizer.py     # 多步合成器
│   ├── turn0_replacer.py             # Turn 0 替换器
│   └── source_pool.py                # 源图池管理
└── outputs/
    └── augmented_multiturn.jsonl     # 增强后的 Multi-Turn 数据
```

---

## 依赖关系

```
Phase 2 (02_unified_parser)
  ↓ outputs/unified_all.jsonl
Phase 3 (03_quality_filter) [待实现]
  ↓ 文本过滤、人脸检测
Phase 4 (04_image_instruction_matcher) [待实现]
  ↓ 图文匹配检测
Phase 5 (05_data_augmentation) ← 当前
  ↓
训练数据集
```

---

## 实现优先级

### P0: Multi-Step Synthesis（优先实现）
- ✅ 技术简单（从 `source_info.sequence` 读取）
- ✅ 数据质量高（直接从原始序列合成）
- ✅ 可立即使用（不依赖 Phase 4）
- 增量：100K 样本

### P1: Turn 0 Source Replacement（推荐）
- 需要 Phase 4 的图文匹配检测
- 数据量提升最大（10-30倍）
- 只替换 Turn 0（指令独立，风险低）
- 增量：700K-2.1M 样本

**注**: Turn 1+ 的源图替换不在范围内（指令依赖性强，收益低）

---

## 关键设计

### 1. UID 格式兼容

Phase 2 已经预留了多步合成的 UID 格式：

```python
# schema.make_uid() 支持 turn_end 参数
make_uid("pico", "101", turn=0, turn_end=4)
→ "pico_101_v0_turn0-4"
```

### 2. source_info 完整性

每条 Turn 级记录都包含完整序列信息：

```json
{
  "uid": "pico_101_v0_turn1-2",
  "turn_index": 1,
  "source_info": {
    "sequence": {
      "original_image": "A.jpg",
      "all_instructions": ["inst0", "inst1", "inst2", "inst3"],
      "all_intermediate_images": ["B", "C", "D", "E"]
    }
  }
}
```

可以从任意 Turn 级记录重建多步样本。

### 3. 增强记录标记

增强生成的记录需要标记来源：

```json
{
  "uid": "pico_101_v0_turn0-3_synthesized",
  "augmentation_meta": {
    "type": "multi_step_synthesis",
    "source_uid": "pico_101_v0",
    "span": 3
  }
}

{
  "uid": "pico_101_v0_turn0-1_aug_ffhq_123",
  "augmentation_meta": {
    "type": "source_replacement",
    "original_src": "original.jpg",
    "replaced_src": "ffhq_00123.jpg",
    "match_score": 0.85
  }
}
```

---

## 下一步

1. **实现 `synthesize_multi_step.py`**（P0，简单）
   - 读取 Phase 2 输出的序列级记录
   - 生成不同跨度的多步样本
   - 测试 UID 生成和 schema 校验

2. **等待 Phase 4 完成**（图文匹配检测）
   - 然后实现 `augment_with_real_photos.py`

3. **构建源图池**
   - 收集 FFHQ / SFHQ / CelebA 等高质量人脸图
   - 建立索引和检索系统

---

**创建日期**: 2026-08-09  
**状态**: 占位 - 等待 Phase 3/4 完成后实施
