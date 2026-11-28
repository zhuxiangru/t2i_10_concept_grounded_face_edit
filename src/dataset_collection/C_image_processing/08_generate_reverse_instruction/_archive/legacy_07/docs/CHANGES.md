# 07/01 代码校验修改总结

## 修改日期
2026-09-05

## 修改原因
校验 07/01 的代码，使其与 06/01、06/02、06/03 的设计模式保持一致。

## 关键设计原则（从 06 步骤学到的）
1. **filter_records() 筛选上游业务字段**：
   - 06/02 筛选了 01 的业务字段（in_taxonomy）
   - 06/03 筛选了 01 的业务字段（in_taxonomy）+ 02 的业务字段（is_portrait, aesthetic_score）
   - 07/01 应该筛选 06/03 的业务字段（forward_verdict）

2. **不为失败的 case 生成图片**：
   - forward_verdict=fail 表示指令在源图上落不了地
   - 生成图片是浪费资源，应该在 filter_records() 中筛选掉

3. **load_subset_seen_uid2info_map() 的冗余筛选**：
   - 虽然 has_complete_field() 会二次筛选，但 06/02、06/03 都保留了这个"冗余"筛选
   - 07/01 应该保持代码风格一致

## 具体修改

### 1. filter_records() 函数（Line 159-211）

**修改前**：
- 只筛选通用阈值：is_human_centric, short_side, aesthetic_clip
- 缺少上游业务字段的筛选

**修改后**：
- 添加参数：`min_aesthetic_portrait`
- 添加筛选条件（按顺序）：
  1. `is_human_centric`（通用阈值）
  2. `short_side >= min_short_side`（通用阈值）
  3. `aesthetic_clip >= min_aesthetic_clip`（通用阈值）
  4. `in_taxonomy = True`（01 的业务字段）
  5. `is_portrait = True`（02 的业务字段）
  6. `aesthetic_score >= min_aesthetic_portrait`（02 的业务字段）
  7. `forward_verdict = "pass"`（**06/03 的业务字段，新增**）

- 更新统计信息和日志输出

**理由**：与 06/03 的设计模式保持一致，筛选所有上游步骤的业务判定结果。

### 2. load_subset_seen_uid2info_map() 函数（Line 120-145）

**修改前**：
- 没有任何筛选，直接收录所有记录

**修改后**：
- 添加 `in_taxonomy` 筛选（跳过 in_taxonomy=false 的记录）
- 添加详细注释说明这是"冗余筛选"，但为了保持与 06 步骤的代码风格一致而保留

**理由**：与 06/02、06/03 保持代码风格一致。

### 3. _extract_instruction() 函数（Line 202-229）

**修改前**：
```python
if fix_info.get("changed"):
    instruction = fix_info.get("instruction")
    ...
```

**修改后**：
```python
if fix_info.get("forward_verdict") == "pass":
    instruction = fix_info.get("instruction")
    ...
```

**关键发现**：
通过检查 06/03 的实际输出数据，发现 **`changed` 字段并不存在于最终的 fix_info 中**！

06/03 的实际 fix_info 结构：
```json
{
  "instruction": "...",
  "forward_verdict": "pass",
  "fix_attempts": 0,
  "overwritten_steps": [],
  "dropped": [],
  "reason": "original instruction passed"
}
```

虽然 `changed` 在 06/03 的 `make_fix_verifier()` 中被计算（Line 642-646），但在构建最终的 fix_info 时（Line 796-803, 811-819）并没有写入。

**修改逻辑**：
- 只检查 `forward_verdict="pass"`（不检查不存在的 `changed` 字段）
- 如果 `forward_verdict="pass"`：
  - `fix_attempts=0`：fix_info.instruction = instructions[0]（原始指令）
  - `fix_attempts>0`：fix_info.instruction = 改写后的指令
- 两种情况都直接用 fix_info.instruction 即可

**理由**：
- 增加代码健壮性（虽然 filter_records() 已经筛选了 forward_verdict）
- 逻辑更清晰：forward_verdict="pass" 的记录，fix_info.instruction 就是最终要用的指令

### 4. main() 函数调用（Line 450）

**修改前**：
```python
passed_records, filtered_out_records, filter_stats = filter_records(
    to_process, args.min_short_side, args.min_aesthetic_clip)
```

**修改后**：
```python
passed_records, filtered_out_records, filter_stats = filter_records(
    to_process, args.min_short_side, args.min_aesthetic_clip, args.min_aesthetic_portrait)
```

**理由**：传递新增的参数 `min_aesthetic_portrait`。

## 验证清单

- [x] filter_records() 筛选了所有上游业务字段（in_taxonomy, is_portrait, aesthetic_score, forward_verdict）
- [x] load_subset_seen_uid2info_map() 添加了冗余筛选（与 06 步骤一致）
- [x] _extract_instruction() 检查了 forward_verdict（增强健壮性）
- [x] 代码结构与 06/01、06/02、06/03 保持一致
- [x] 参数传递正确（min_aesthetic_portrait 已存在）

## 数据流验证

### 输入数据结构（06/03 的输出）
```json
{
  "uid": "...",
  "instructions": ["原始指令"],
  "classify_info": {
    "in_taxonomy": true/false,
    "categories": [...]
  },
  "image_info": {
    "is_portrait": true/false,
    "aesthetic_score": 1-10
  },
  "judge_info": {
    "verdict": "pass"/"fail",
    "grounding": [...]
  },
  "fix_info": {
    "instruction": "最终指令",
    "changed": true/false,
    "forward_verdict": "pass"/"fail",
    "fix_attempts": 0/1/2/...
  }
}
```

### 筛选逻辑
1. filter_records() 筛选：只有 forward_verdict="pass" 的记录进入生成流程
2. _extract_instruction() 提取：
   - 如果 changed=True 且 forward_verdict="pass"，用 fix_info.instruction
   - 否则用 instructions[0]
3. collect_one() 生成：收集池子图 + 生成 N 张候选图

### 输出数据结构
```json
{
  ...原记录...,
  "candidate_edited_image_info": {
    "candidates": [
      {"slot": "edited_ref", "path": "...", "source": "pool"},
      {"slot": "source_hash", "path": "...", "source": "pool"},
      {"slot": "gen1", "path": "...", "source": "generate"},
      {"slot": "gen2", "path": "...", "source": "generate"},
      ...
    ],
    "n_pool": 2,
    "n_generated": 8,
    "n_gen_error": 0
  }
}
```

## 总结

修改后的 07/01 代码：
1. ✅ 与 06/01、06/02、06/03 的设计模式保持一致
2. ✅ 筛选了所有上游业务字段（包括 forward_verdict）
3. ✅ 不为 forward_verdict=fail 的记录生成图片（节省资源）
4. ✅ 代码结构清晰，健壮性增强
5. ✅ 注释完整，便于理解设计意图
