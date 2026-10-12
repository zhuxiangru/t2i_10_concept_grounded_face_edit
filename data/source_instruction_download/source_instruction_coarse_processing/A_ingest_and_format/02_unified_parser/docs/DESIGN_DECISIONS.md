# Phase 2 设计决策文档

本文档汇总了 Phase 2 Unified Parser 的关键设计决策和策略。

---

# Part 1: Multi-Turn 数据的 Source/Target 填充策略

## 🎯 策略概述

为了避免使用低质量的模型输出作为训练 source，我们采用保守策略：

- **Turn 0**: `src_image_ref = original_image`, `tgt_image_ref = []` (留空)
- **Turn 1+**: `src_image_ref = None`, `tgt_image_ref = []` (全部留空)

**重要**：所有记录都会输出到 JSONL，**不会在 Phase 2 跳过或标记为 skipped**。
这样保留了完整的元数据，Phase 3+ 可以按需处理：
- 图片生成时：检查 `src_image_ref` 是否存在，不存在则跳过或从 `source_info.sequence.original_image` 重新生成
- 质量打分时：检查 `src_image_ref` 和 `tgt_image_ref` 是否都存在
- 后续补充时：可以填充高质量的重新生成图片

---

## 📋 具体实现

### Multi-Turn 记录的字段填充

```json
// Turn 0 记录
{
  "uid": "pico_101_attemptB_v0_turn0-1",
  "turn_index": 0,
  "instructions": ["Shift to warmer tone"],
  "src_image_ref": "original.jpg",        // ✅ 保留真实照片
  "tgt_image_ref": [],                    // ❌ 留空，待重新生成
  "previous_turns": [],
  "source_info": {
    "sequence": {
      "original_image": "original.jpg",
      "all_instructions": [...]
    }
  }
}

// Turn 1 记录
{
  "uid": "pico_101_attemptB_v0_turn1-2",
  "turn_index": 1,
  "instructions": ["Zoom in on car"],
  "src_image_ref": null,                  // ❌ 留空（不使用模型输出）
  "tgt_image_ref": [],                    // ❌ 留空
  "previous_turns": ["Shift to warmer tone"],
  "source_info": {
    "sequence": {
      "original_image": "original.jpg",   // 仍然可以追溯到原始图
      "all_instructions": [...]
    }
  }
}
```

---

## ✅ 优点

1. **避免质量问题**
   - 不使用低质量的模型输出作为 source
   - 避免 SD/Nano-Banana 输出的伪影和质量递减

2. **保留完整信息**
   - `source_info.sequence` 保存完整序列信息
   - 可以从 `original_image` 重新生成整条链

3. **明确标识**
   - `src_image_ref = null` 明确表示"信息不完整"
   - Phase 3+ 可以轻松识别并跳过或重新生成

4. **灵活性**
   - Turn 0 可以直接训练（有 source，待生成 target）
   - Turn 1+ 可以选择性生成（从 original_image 开始）

---

## 🚀 后续处理流程

### Phase 3: 质量检查 + 过滤

```python
def filter_records(records):
    for rec in records:
        # 跳过信息不完整的记录
        if not rec["src_image_ref"]:
            print(f"Skip {rec['uid']}: missing source")
            continue
        
        if not rec["tgt_image_ref"]:
            print(f"Skip {rec['uid']}: missing target (pending generation)")
            continue
        
        # 只处理信息完整的记录
        yield rec
```

### Phase 4: Target 重新生成

```python
def regenerate_targets(records, model):
    for rec in records:
        # Turn 0: 从 original_image 生成
        if rec["turn_index"] == 0 and rec["src_image_ref"]:
            src = rec["src_image_ref"]
            instruction = rec["instructions"][0]
            tgt = model.edit(src, instruction)
            rec["tgt_image_ref"] = [tgt]
            yield rec
        
        # Turn 1+: 从 original_image 重新生成整条链
        elif rec["turn_index"] > 0:
            seq = rec["source_info"]["sequence"]
            original = seq["original_image"]
            all_instructions = seq["all_instructions"]
            
            # 重新生成 turn 0 到 turn i 的完整链
            current_img = original
            for i in range(rec["turn_index"] + 1):
                current_img = model.edit(current_img, all_instructions[i])
            
            rec["src_image_ref"] = "regenerated_turn{}_src.jpg".format(rec["turn_index"])
            rec["tgt_image_ref"] = [current_img]
            yield rec
```

### Phase 5: 多步合成（可选）

```python
def synthesize_multi_step(records, max_span=3):
    """从 Turn 0 记录合成多步样本"""
    for rec in records:
        if rec["turn_index"] != 0:
            continue  # 只从 Turn 0 开始合成
        
        seq = rec["source_info"]["sequence"]
        original = seq["original_image"]
        all_instructions = seq["all_instructions"]
        
        # 生成不同跨度的样本（都从 original 开始）
        for span in range(1, min(max_span + 1, len(all_instructions) + 1)):
            # 合并指令
            merged_instructions = all_instructions[0:span]
            
            # 从 original 生成最终结果
            tgt = model.edit(original, merged_instructions)
            
            yield {
                "uid": make_uid(rec["source_original_id"], turn=0, turn_end=span),
                "src_image_ref": original,
                "tgt_image_ref": [tgt],
                "instructions": merged_instructions
            }
```

---

## 📊 数据统计

### Turn 分布（Pico Multi-Turn + SEED 样例）

```
Turn 0: 100% 保留 (有 source，无 target)
Turn 1: 100% 输出 (无 source，无 target)
Turn 2: 100% 输出 (无 source，无 target)
Turn 3+: 100% 输出 (无 source，无 target)
```

### 实际可用训练数据

**Phase 2 输出后**:
- 可直接训练: 0 条（所有 target 都是空）
- Turn 0 待生成: ~50K (Pico) + ~20K (SEED) = ~70K
- Turn 1+ 待决策: 保留作为元数据，后续选择性生成

**Phase 4 重新生成后**:
- Turn 0 训练样本: ~70K (从 original 生成)
- Turn 1+ 训练样本: 可选（如果需要多轮训练数据）

**Phase 5 多步合成后** (可选):
- 跨度 1: ~70K (turn0-1)
- 跨度 2: ~50K (turn0-2)
- 跨度 3: ~30K (turn0-3)
- 总计: ~150K+ 多步样本

---

## 🔍 质量检查 Gate

Phase 3 在处理前需要检查：

```python
def validate_record_for_training(rec):
    """检查记录是否可用于训练"""
    
    # 1. Source 必须存在
    if not rec["src_image_ref"]:
        return False, "missing_source"
    
    # 2. Target 必须存在（或标记为待生成）
    if not rec["tgt_image_ref"] and rec.get("pending_generation") != True:
        return False, "missing_target"
    
    # 3. Source 必须是真实文件（不是模型输出）
    if rec["turn_index"] > 0 and not rec.get("regenerated"):
        return False, "low_quality_source"
    
    # 4. 人脸检测
    if not detect_face(rec["src_image_ref"]):
        return False, "no_face_detected"
    
    return True, "valid"
```

---

## 💾 Schema 兼容性

这个策略完全符合 UNIFIED_SCHEMA_V3：

- ✅ `src_image_ref` 可以是 `str` 或 `null`
- ✅ `tgt_image_ref` 可以是空列表 `[]`
- ✅ `source_info.sequence` 保存完整上下文
- ✅ Turn 1+ 记录仍然有效（只是信息不完整，待后续填充）

---

## 🎯 总结

### 当前输出（Phase 2）

| Turn | src_image_ref | tgt_image_ref | 状态 |
|------|---------------|---------------|------|
| 0    | original.jpg  | []            | 待生成 target |
| 1    | null          | []            | 待决策（可选生成） |
| 2+   | null          | []            | 待决策（可选生成） |

### 后续处理

1. **Phase 3**: 过滤 + 质量检查（跳过 src=null 的记录）
2. **Phase 4**: 从 original 重新生成所有 target
3. **Phase 5**: 可选的多步合成（turn0-2, turn0-3, ...）

### 核心理念

**宁缺毋滥** - 保留完整信息，但只使用高质量的真实照片作为 source，所有 target 重新生成，避免模型学到"修复低质量图"而非"精确编辑"。

---

**实施日期**: 2026-08-07  
**影响数据集**: Pico Multi-Turn, SEED-20K  
**修改文件**: `src/parsers/base.py`

---

---

# Part 2: UID 格式改进 + Source Info 增强

## 📋 修改概述

实现了两个关键改进：
1. **UID 格式改为 `turn{i}-{j}`** - 明确表示训练样本的起止步骤，支持后续多步合成
2. **增强 source_info** - 保存完整序列信息，供 Phase 3+ 灵活合成多步训练样本

---

## 🆕 新的 UID 格式

### 格式说明

```
序列级:   pico_101_attemptB_v0
Turn级:   pico_101_attemptB_v0_turn{i}-{j}
```

- `{i}` = 起始 turn 索引
- `{j}` = 结束 turn 索引
- `turn0-1` = 从 turn0 到 turn1（单步）
- `turn0-3` = 从 turn0 到 turn3（多步合成样本）

### 示例

原始序列: A → B → C → D → E (5 个 turn)

**Phase 2 输出（标准 1-step）**:
```
序列级: pico_101_attemptB_v0
Turn 0: pico_101_attemptB_v0_turn0-1  (A→B)
Turn 1: pico_101_attemptB_v0_turn1-2  (B→C)
Turn 2: pico_101_attemptB_v0_turn2-3  (C→D)
Turn 3: pico_101_attemptB_v0_turn3-4  (D→E)
```

**Phase 3+ 可以合成**（从 source_info.sequence 提取信息）:
```
pico_101_attemptB_v0_turn0-2  (A→C, 合并指令 0+1)
pico_101_attemptB_v0_turn0-3  (A→D, 合并指令 0+1+2)
pico_101_attemptB_v0_turn0-4  (A→E, 合并指令 0+1+2+3, 全序列)
pico_101_attemptB_v0_turn1-3  (B→D, 合并指令 1+2)
pico_101_attemptB_v0_turn2-4  (C→E, 合并指令 2+3)
...
```

### 优点

✅ **层级关系清晰** - 所有 UID 以 `pico_101_attemptB_v0` 开头  
✅ **语义明确** - `turn0-3` 一眼就能看出是从第 0 步到第 3 步  
✅ **避免重名** - 单步 `turn0-1` vs 多步 `turn0-3` 不会冲突  
✅ **支持合成** - 为后续的多步合成预留了命名空间

---

## 🔧 增强的 source_info

### 新结构

```json
{
  "uid": "pico_101_attemptB_v0_turn1-2",
  "turn_index": 1,
  "instructions": ["Zoom in on car"],
  "src_image_ref": "turn1.png",
  "tgt_image_ref": ["turn2.png"],
  
  "source_info": {
    "raw": {
      // 原始数据完整保留
      "files": [...],
      "metadata_edit_turn_prompts": [...]
    },
    "sequence": {
      // 解析后的序列信息（方便后续使用）
      "original_image": "original.jpg",
      "length": 5,
      "all_instructions": [
        "Shift to warmer tone",
        "Zoom in on car",
        "Apply comic style",
        "Add graffiti",
        "Increase contrast"
      ],
      "all_intermediate_images": [
        "turn1.png",
        "turn2.png",
        "turn3.png",
        "turn4.png",
        "turn5.png"
      ],
      "final_image": "turn5.png"
    }
  }
}
```

### 关键设计

1. **原始数据保留** - `source_info.raw` 完整保存原始记录
2. **结构化信息** - `source_info.sequence` 提供解析后的序列信息
3. **所有 Turn 共享** - 序列级和所有 Turn 级记录都有相同的 `source_info`
4. **不污染顶层** - Turn 级记录的顶层字段保持简洁

---

## 📝 修改的文件

### 1. `src/schema.py`

```python
def make_uid(prefix, original_id, version=0, turn=None, turn_end=None, suffix=None):
    """
    新增参数：
      - turn_end: turn 结束索引（多步合成用）
    
    行为：
      - turn=0, turn_end=None  →  turn0-1（默认单步）
      - turn=0, turn_end=3     →  turn0-3（多步）
      - turn=None              →  无 turn 后缀（序列级）
    """
```

### 2. `src/parsers/base.py`

**`make_uid()` 方法**:
```python
def make_uid(self, original_id, version=0, turn=None, turn_end=None, suffix=None):
    # 新增 turn_end 参数
```

**`build_sequence_records()` 方法**:
```python
# 1. 构造增强的 source_info
enhanced_source_info = {
    "raw": source_info or {},
    "sequence": {
        "original_image": src_image_ref,
        "length": total,
        "all_instructions": list(instructions),
        "all_intermediate_images": list(step_images),
        "final_image": step_images[-1] if step_images else None,
    }
}

# 2. 去掉 suffix='seq'
seq_uid = seq_uid  # 外部传入，不再加后缀

# 3. 使用新的 UID 格式: turn{i}-{i+1}
turn_uid = self.make_uid(original_id, turn=i, turn_end=i+1)

# 4. 所有记录使用增强的 source_info
source_info=enhanced_source_info
```

### 3. `src/parsers/pico_parser.py`

```python
# PicoMultiTurnParser.parse()
uid = self.make_uid(original_id)  # 去掉 suffix='seq'
```

### 4. `src/parsers/seed_parser.py`

```python
# SEEDParser.parse()
uid = self.make_uid(case_id)  # 去掉 suffix='seq'
```

---

## ✅ 验证结果

### UID 格式验证

```bash
序列级:   pico_101_attemptB_v0
Turn 0-1: pico_101_attemptB_v0_turn0-1
Turn 0-2: pico_101_attemptB_v0_turn0-2
Turn 0-3: pico_101_attemptB_v0_turn0-3
Turn 1-2: pico_101_attemptB_v0_turn1-2
Turn 1-3: pico_101_attemptB_v0_turn1-3

✅ 所有 UID 都以共同前缀开头
✅ turn{i}-{j} 格式语义清晰
✅ 支持后续多步合成
```

### Source Info 结构验证

```json
{
  "source_info": {
    "raw": { /* 原始数据 */ },
    "sequence": {
      "original_image": "...",
      "length": 5,
      "all_instructions": [...],
      "all_intermediate_images": [...],
      "final_image": "..."
    }
  }
}

✅ 原始数据完整保留
✅ 序列信息结构化
✅ 所有 Turn 共享相同信息
```

---

## 🚀 后续使用（Phase 3+）

### 多步合成示例

```python
def synthesize_multi_step_samples(turn_records, max_span=3):
    """从 Turn 级记录合成多步训练样本"""
    
    for turn in turn_records:
        # 从 source_info 提取完整序列信息
        seq = turn["source_info"]["sequence"]
        i = turn["turn_index"]
        
        # 生成不同跨度的样本
        for span in range(1, max_span + 1):
            j = i + span
            if j > seq["length"]:
                break
            
            # 合成样本
            yield {
                "uid": f"pico_{turn['source_original_id']}_v0_turn{i}-{j}",
                "src_image_ref": seq["all_intermediate_images"][i] if i > 0 
                                else seq["original_image"],
                "tgt_image_ref": [seq["all_intermediate_images"][j]],
                "instructions": seq["all_instructions"][i:j],
                "span": span
            }
```

### 使用场景

1. **单步训练** - 使用 Phase 2 输出的标准 Turn 级记录
2. **多步训练** - 合成 `turn0-2`, `turn0-3` 等多步样本
3. **全序列训练** - 合成 `turn0-N` 覆盖完整编辑链
4. **灵活组合** - 按需选择跨度和数据增强策略

---

## 📊 数据体积影响

### source_info 增量

每个 Turn 级记录增加约 **200-500 bytes**:
- `sequence.original_image`: ~20 bytes
- `sequence.length`: 5 bytes
- `sequence.all_instructions`: ~100-300 bytes (取决于指令长度)
- `sequence.all_intermediate_images`: ~100 bytes

### 权衡

✅ **信息完整** - 无需回溯查询序列级记录  
✅ **合成灵活** - Phase 3+ 可以自由组合多步样本  
⚠️ **体积增加** - 每个 Turn 多 ~0.5KB，百万级数据约增加 500MB

对于百万级数据集，这个增量是可接受的（相比原始图片，元数据占比很小）。

---

## 🎯 总结

### 改进点

1. ✅ UID 格式从 `turn{i}` 改为 `turn{i}-{j}`
2. ✅ 去掉 `'seq'` 后缀，统一前缀
3. ✅ 增强 `source_info` 结构（raw + sequence）
4. ✅ 所有 Turn 级记录共享完整序列信息

### 收益

- **可追溯性**: UID 完全可读，层级关系清晰
- **灵活性**: 支持后续任意跨度的多步合成
- **完整性**: 每条记录都包含完整序列上下文
- **扩展性**: 为 Phase 3+ 的数据增强预留了设计空间

### 兼容性

- ✅ 向后兼容：单步 Turn 级记录的核心字段未变
- ✅ Schema 一致：仍然符合 UNIFIED_SCHEMA_V3 规范
- ⚠️ UID 格式变化：需要更新任何依赖 UID 格式的代码

---

**修改完成日期**: 2026-08-07  
**修改文件数**: 4 个核心文件  
**测试状态**: ✅ UID 格式验证通过
