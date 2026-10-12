# 统一 Schema 设计（v3）

## 设计原则

1. **兼容现有 schema**：基于 `01_filter_user_text_experiments/src/s00_unify/schema.py`
2. **支持所有 relation 类型**：single, sequential, parallel
3. **完整保留原始数据**：`source_info` 字段
4. **每个数据源独立解析**：但输出统一格式
5. **向后兼容**：新字段不破坏现有流程

## 完整 Schema 定义

```python
{
  # ==================== 基本信息 ====================
  "uid": str,                      # 唯一标识（稳定哈希生成）
  "source_name": str,              # 数据集名称
                                   # 例: "gpt-image-edit-1.5m", "pico-banana-400k"
  
  "source_subset": str,            # 子集名称
                                   # 例: "hqedit/edit", "pico/sft", "pico/multi-turn"
  
  # ==================== 任务分类 ====================
  "task_type": str,                # "edit" | "generation"
                                   # edit: 图像编辑（有源图和目标图）
                                   # generation: 文生图（只有目标图）
  
  "role": str,                     # "train_dev" | "source_pool"
                                   # train_dev: 可用于训练/开发
                                   # held_out_eval: 公开 benchmark，禁止训练
                                   # source_pool: 图像池，无真实指令
  
  "relation": str,                 # "single" | "sequential" | "parallel"
                                   # single: 单步编辑
                                   # sequential: 链式多步（Turn N+1 依赖 Turn N）
                                   # parallel: 并行多分支（多个独立编辑）
  
  # ==================== 指令与图像 ====================
  
  # --- 通用字段（所有 relation 都用） ---
  "instructions": list[str],       # 指令列表
                                   # single: 1个元素 ["edit instruction"]
                                   # sequential: 多个元素 ["turn0", "turn1", ...]
                                   # parallel: 多个元素（独立编辑）
  
  "src_image_ref": str,            # 源图片路径/URL
                                   # - single: 单步编辑的源图
                                   # - sequential: 序列的初始图
                                   # - parallel: 多分支的共同源图
  
  "tgt_image_ref": list[str],      # 目标图片列表（与 instructions 对齐）
                                   # single: 1个元素
                                   # sequential: 多个元素（每个 turn 的输出）
                                   # parallel: 多个元素（每个分支的输出）
                                   # 可以为 [] 如果没有目标图
  
  # --- Sequential 专用字段（多轮编辑） ---
  "turn_index": int | None,        # Turn 索引（展开后的单 turn 记录）
                                   # None 表示这是序列级记录
                                   # 0, 1, 2... 表示这是第几个 turn
  
  "previous_turns": list[str] | None,  # 前序 turn 的指令
                                       # 仅在 turn_index != None 时有值
  
  "parent_sequence_uid": str | None,   # 指向完整序列的 UID
                                       # 仅在 turn_index != None 时有值
  
  "intermediate_images": list[str] | None,  # 中间编辑结果（序列级记录）
                                            # 与 instructions 对齐
                                            # 仅在序列级记录时有值
  
  "final_image_ref": str | None,   # 最终图片（序列级记录）
  
  "chain_position": dict | None,   # 链中位置信息（turn级记录）
                                   # {"index": int, "total": int, 
                                   #  "is_first": bool, "is_last": bool}
  
  # ==================== 编辑类型标注 ====================
  "source_edit_type": str | None,  # 来源数据集的编辑类型标签
                                   # 例: "makeup", "pose", "expression"
                                   # 原始数据自带的标签
  
  "edit_type": dict,               # 我们的统一分类（后续填充）
                                   # 例: {"domain": "style", "category": "makeup"}
                                   # 初始为空 {}，由 s05_taxonomy 填充
  
  # ==================== 文本与摘要 ====================
  "generation_prompt": str | None, # 文生图 prompt（task_type="generation" 时）
  
  "summarized_text": str | None,   # 指令的摘要/简化版本
  
  # ==================== 人脸与区域 ====================
  "face_bboxes": list,             # 人脸边界框列表
                                   # [[x1, y1, x2, y2], ...]
                                   # 初始为 []，后续检测填充
  
  "edit_regions": list,            # 编辑区域（concept-grounded）
                                   # [{"bbox": [...], "label": "...", "caption": "..."}]
                                   # 初始为 []，后续检测填充
  
  # ==================== 原始数据保留 ====================
  "source_info": dict,             # 原始记录（完整保留）
                                   # 包含所有原始字段，不做任何修改
  
  # ==================== 扩展字段（可选） ====================
  "extra": dict | None,            # 数据源特有字段
                                   # 例: {"preference_score": 0.9, ...}
}
```

## Relation 类型详解

### 1. Single（单步编辑）

最常见的类型，一条指令、一个源图、一个目标图。

```json
{
  "uid": "gie_abc123",
  "source_name": "gpt-image-edit-1.5m",
  "source_subset": "hqedit/edit",
  "task_type": "edit",
  "role": "train_dev",
  "relation": "single",
  
  "instructions": ["Make the person smile"],
  "src_image_ref": "images/src/123.jpg",
  "tgt_image_ref": ["images/tgt/123.jpg"],
  
  "turn_index": null,
  "previous_turns": null,
  "parent_sequence_uid": null,
  
  "source_edit_type": "expression",
  "edit_type": {},
  "source_info": { /* 原始数据 */ }
}
```

### 2. Sequential（链式多步）

多个编辑步骤，每步基于前一步的结果。

**序列级记录**（保留完整链）：
```json
{
  "uid": "pico_mt_seq_abc123",
  "source_name": "pico-banana-400k",
  "source_subset": "pico/multi-turn",
  "task_type": "edit",
  "role": "train_dev",
  "relation": "sequential",
  
  "instructions": [
    "Simpsonize the person",
    "Transform to 1980s style",
    "Add warm color tone"
  ],
  "src_image_ref": "images/original.jpg",
  "tgt_image_ref": [],  // 序列级不用这个
  
  "intermediate_images": [
    "images/turn1.jpg",
    "images/turn2.jpg",
    "images/turn3.jpg"
  ],
  "final_image_ref": "images/turn3.jpg",
  
  "turn_index": null,
  "source_info": { /* 原始数据 */ }
}
```

**Turn 级记录**（展开后，用于训练）：
```json
{
  "uid": "pico_abc123_turn_1",
  "source_name": "pico-banana-400k",
  "source_subset": "pico/multi-turn",
  "task_type": "edit",
  "role": "train_dev",
  "relation": "sequential",
  
  "instructions": ["Transform to 1980s style"],
  "src_image_ref": "images/turn1.jpg",  // 前一个 turn 的输出
  "tgt_image_ref": ["images/turn2.jpg"],
  
  "turn_index": 1,
  "previous_turns": ["Simpsonize the person"],
  "parent_sequence_uid": "pico_mt_seq_abc123",
  "chain_position": {
    "index": 1,
    "total": 3,
    "is_first": false,
    "is_last": false
  },
  
  "source_info": { /* 原始数据 */ }
}
```

### 3. Parallel（并行多分支）

一个源图 → 多个独立的编辑结果（如 FFHQ-Makeup）。

```json
{
  "uid": "ffhqmk_abc123",
  "source_name": "ffhq-makeup",
  "source_subset": "ffhq-makeup/bare2makeup",
  "task_type": "edit",
  "role": "source_pool",
  "relation": "parallel",
  
  "instructions": ["", "", ""],  // 待模板填充
  "src_image_ref": "images/00001/bare.jpg",
  "tgt_image_ref": [
    "images/00001/makeup_01.jpg",
    "images/00001/makeup_02.jpg",
    "images/00001/makeup_03.jpg"
  ],
  
  "turn_index": null,
  "source_edit_type": "makeup",
  "source_info": { /* 原始数据 */ }
}
```

## 字段使用矩阵

| 字段 | Single | Sequential (Seq) | Sequential (Turn) | Parallel |
|------|--------|------------------|-------------------|----------|
| `instructions` | ✅ (1个) | ✅ (多个) | ✅ (1个) | ✅ (多个) |
| `src_image_ref` | ✅ | ✅ (初始图) | ✅ (前turn输出) | ✅ |
| `tgt_image_ref` | ✅ (1个) | ❌ | ✅ (1个) | ✅ (多个) |
| `turn_index` | ❌ | ❌ | ✅ | ❌ |
| `previous_turns` | ❌ | ❌ | ✅ | ❌ |
| `parent_sequence_uid` | ❌ | ❌ | ✅ | ❌ |
| `intermediate_images` | ❌ | ✅ | ❌ | ❌ |
| `final_image_ref` | ❌ | ✅ | ❌ | ❌ |
| `chain_position` | ❌ | ❌ | ✅ | ❌ |

## 与现有 Schema 的差异

### 保留的设计
✅ `role`, `task_type`, `relation` 枚举值  
✅ `instructions`, `tgt_image_ref` 为 list  
✅ `source_info` 完整保留原始数据  
✅ `edit_type` 后续填充  

### 新增的字段
🆕 `turn_index` - 标识 turn 级记录  
🆕 `previous_turns` - 前序指令上下文  
🆕 `parent_sequence_uid` - 链接到完整序列  
🆕 `intermediate_images` - 序列的中间结果  
🆕 `final_image_ref` - 序列的最终图片  
🆕 `chain_position` - 链中位置信息  

### 调整的设计
🔄 `tgt_image_ref` 统一为 list（现有已经是）  
🔄 Sequential 分为两种记录（序列级 + Turn 级）  

## 验证规则

### 所有记录
- `uid` 必须唯一
- `relation` 必须是 "single" | "sequential" | "parallel"
- `task_type` 必须是 "edit" | "generation"
- `role` 必须是 "train_dev" | "held_out_eval" | "source_pool"

### Single
- `instructions` 长度 = 1
- `tgt_image_ref` 长度 = 0 或 1
- `turn_index` = null

### Sequential (序列级)
- `instructions` 长度 >= 2
- `intermediate_images` 长度 = `instructions` 长度
- `turn_index` = null

### Sequential (Turn级)
- `instructions` 长度 = 1
- `tgt_image_ref` 长度 = 1
- `turn_index` >= 0
- `parent_sequence_uid` 不为空
- `previous_turns` 长度 = `turn_index`

### Parallel
- `instructions` 长度 = `tgt_image_ref` 长度
- `turn_index` = null

## 下一步

1. ✅ 运行 `02_inspect_all_sources` 查看各数据源字段
2. ⬜ 根据实际字段调整 schema（如果需要）
3. ⬜ 实现 `03_unified_parser` 的 BaseParser
4. ⬜ 为每个数据源实现 Parser
5. ⬜ 测试和验证

## 参考

- 现有 schema: `src/dataset_collection/01_filter_user_text_experiments/src/s00_unify/schema.py`
- Multi-turn schema: `src/dataset_collection/01_filter_multi-turn_text_experiments/docs/SCHEMA.md`
