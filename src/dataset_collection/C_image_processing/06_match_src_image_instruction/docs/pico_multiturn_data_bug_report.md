# Pico Multi-Turn 数据处理的两大严重问题

## 问题 Case
**UID**: `pico_9916483a3c4066eb`
**发现**: 人工标注时发现方向标反了

## 问题1: 源图用错了 🔴

### 影响范围
- **受影响样本**: 229,357 / 306,607 (74.8%)
- **只有 Turn 0 是对的**: 77,250 (25.2%)

### 问题细节
旧脚本 `unify.py` 在处理 pico/multi-turn 时，**所有 turn 都错误地使用了 `original_input_image` 作为源图**。

#### 应该的逻辑（链式编辑）：
```
original_input_image 
  ↓ Turn 0: "Simpsonize"
edit_turn1 (辛普森风格)
  ↓ Turn 1: "Transform to 1980s"  
edit_turn2 (80年代风格)
  ↓ Turn 2: ...
edit_turn3
```

#### 实际的逻辑（错误）：
```
Turn 0: original_input_image → edit_turn1 ✓
Turn 1: original_input_image → edit_turn2 ✗ (应该用 edit_turn1)
Turn 2: original_input_image → edit_turn3 ✗ (应该用 edit_turn2)
Turn 3: original_input_image → edit_turn4 ✗ (应该用 edit_turn3)
...
```

### 具体案例 (pico_9916483a3c4066eb)
- **原始序列**: 真实照片(80年代风) → Turn0:辛普森化 → Turn1:转80年代风
- **指令**: "Transform their Simpsonized environment to 1980s retro style"
- **应该用**: edit_turn1 (辛普森风格) → edit_turn2 (80年代风格)
- **实际用**: original_input_image (80年代风格) → ??? 

**结果**: 源图本身就是80年代风格，指令却要求转成80年代风格，完全矛盾！

### 代码位置
`src/dataset_collection/01_filter_user_text_experiments/_archive/superseded_by_s00_unify_20260807/unify.py:179-183`

```python
# 错误代码
src_url = None
for fi in files:
    if fi.get("id") == "original_input_image":  # ← 所有 turn 都用这个！
        src_url = fi.get("url")
        break
```

## 问题2: Target 图片完全丢弃了 🔴

### 影响范围
- **所有 306,607 个 pico/multi-turn cases 的 `tgt_image_ref` 都是 None**
- 原始数据里明明有 `edit_turn1`, `edit_turn2`, ..., `final_image`

### 问题细节
旧脚本把 `tgt_image_ref` 设置为 `None`，完全没有提取中间编辑结果的图片路径。

原始 Pico 数据有：
```json
"files": [
  {"id": "edit_turn1", "url": "images/multi-turn/56504_attemptB_turn1.png"},
  {"id": "edit_turn2", "url": "images/multi-turn/56504_attemptB_turn2.png"},
  {"id": "edit_turn3", "url": "images/multi-turn/56504_attemptB_turn3.png"},
  ...
]
```

但脚本完全忽略了这些！

### 代码位置
`unify.py:204`
```python
"tgt_image_ref": None,  # ← 直接写死成 None！
```

## 问题3: 新脚本改成"每序列一条"，进一步丢弃了样本 🟡

### 变化
- **旧脚本** (`unify.py`): 每个 turn 展开成一条记录 = 306,607 条
- **新脚本** (`s00_unify/unify_gie_pico.py`): 每个序列一条记录 = ~77,229 条
- **差值**: 229,378 条 turn 级样本不再单独存在

### 新脚本代码
```python
# s00_unify/unify_gie_pico.py:162-174
rec_out = schema.make_record(
    uid=schema.stable_uid("pico", "multi-turn:{0}:{1}".format(seq_idx, turns[0][:80])),
    source_name="pico-banana-400k",
    source_subset="pico/multi-turn",
    task_type="edit",
    role="train_dev",
    relation="sequential",  # ← 改成序列
    instructions=turns,      # ← 所有 turn 打包在一起
    src_image_ref=src_url,
    tgt_image_ref=[],        # ← 还是空的！
    source_info=rec,
)
```

虽然新脚本的设计理念（保持序列完整性）可能更合理，但：
1. **Target 图片仍然没提取**
2. **如果想用单个 turn 做训练，需要额外处理**

## 根本原因

**脚本作者没有理解 multi-turn 的链式编辑性质**，错误地：
1. 把所有 turn 都当成从原始图出发的独立编辑
2. 忽略了中间编辑结果图片的存在

## 建议修复方案

### 如果保留"每 turn 一条"模式：
```python
for turn_idx, instruction in enumerate(turns):
    # 正确的源图
    if turn_idx == 0:
        src_ref = original_input_image
    else:
        src_ref = f"images/multi-turn/{seq_id}_attemptB_turn{turn_idx}.png"
    
    # 正确的目标图
    tgt_ref = f"images/multi-turn/{seq_id}_attemptB_turn{turn_idx+1}.png"
    
    # 或者从 files 列表中正确提取
    src_file_id = "original_input_image" if turn_idx == 0 else f"edit_turn{turn_idx}"
    tgt_file_id = f"edit_turn{turn_idx+1}" if turn_idx < len(turns)-1 else "final_image"
```

### 如果保留"每序列一条"模式：
至少应该提取所有中间图片到一个列表：
```python
intermediate_images = [fi['url'] for fi in files if fi['id'].startswith('edit_turn')]
tgt_image_ref=intermediate_images + [final_image_url]
```

## 影响评估

### 训练数据质量
- **74.8%** 的 pico/multi-turn 样本源图不匹配指令
- 这些样本如果进入训练集，会严重误导模型

### 评测数据
- 如 `pico_9916483a3c4066eb` 这样的 case，方向完全反了
- 人工标注时会发现矛盾，但很难判断是模型错还是数据错

### 数据浪费
- Pico 原始数据提供了完整的编辑链，每个序列平均 ~4 turns
- 当前处理方式要么用错图片，要么丢弃 turn 级粒度
- 实际可用的高质量样本大幅减少
