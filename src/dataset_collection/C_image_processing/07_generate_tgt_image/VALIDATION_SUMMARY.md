# 07/01 代码校验最终总结

## 校验日期
2026-09-05

## 校验结果
✅ **已完成所有必要修改**，代码现在与 06/01、06/02、06/03 的设计模式完全一致。

## 关键发现

### 1. 设计模式的一致性
通过仔细阅读 06/01、06/02、06/03 的代码，确认了统一的设计模式：
- **每个步骤的 filter_records() 都筛选上游步骤的业务判定字段**
- 06/01：只筛选通用阈值（is_human_centric, short_side, aesthetic_clip）
- 06/02：筛选通用阈值 + 01 的业务字段（in_taxonomy）
- 06/03：筛选通用阈值 + 01 的业务字段（in_taxonomy）+ 02 的业务字段（is_portrait, aesthetic_score）
- **07/01：应该筛选通用阈值 + 01 的业务字段 + 02 的业务字段 + 06/03 的业务字段（forward_verdict）**

### 2. 数据结构的验证
通过检查 06/03 的实际输出文件，发现了一个重要问题：
- **`changed` 字段并不存在于最终的 fix_info 中**
- 虽然 `changed` 在 06/03 代码的 `make_fix_verifier()` 中被计算，但没有写入最终输出
- 07/01 的原始代码错误地依赖了不存在的 `changed` 字段

### 3. 实际的 fix_info 结构
```json
{
  "instruction": "最终指令（原始或改写后）",
  "forward_verdict": "pass",
  "fix_attempts": 0,
  "overwritten_steps": [],
  "dropped": [],
  "reason": "original instruction passed"
}
```

或（改写后通过）：
```json
{
  "instruction": "改写后的指令",
  "forward_verdict": "pass",
  "fix_attempts": 1,
  "overwritten_steps": [],
  "dropped": [],
  "reason": "passed after 1 fix attempt(s)"
}
```

## 修改清单

### ✅ 修改 1：filter_records() 函数
- 添加参数：`min_aesthetic_portrait`
- 添加 7 层筛选（按顺序）：
  1. `is_human_centric = True`
  2. `short_side >= min_short_side`
  3. `aesthetic_clip >= min_aesthetic_clip`
  4. `in_taxonomy = True`（01 的业务字段）
  5. `is_portrait = True`（02 的业务字段）
  6. `aesthetic_score >= min_aesthetic_portrait`（02 的业务字段）
  7. **`forward_verdict = "pass"`**（06/03 的业务字段，**核心修改**）
- 更新统计信息和日志输出

### ✅ 修改 2：load_subset_seen_uid2info_map() 函数
- 添加 `in_taxonomy` 筛选（保持与 06 步骤代码风格一致）
- 添加详细注释说明"冗余筛选"的设计意图

### ✅ 修改 3：_extract_instruction() 函数
**关键修改**：移除对不存在的 `changed` 字段的依赖

**修改前**（错误）：
```python
if fix_info.get("changed"):
    instruction = fix_info.get("instruction")
```

**修改后**（正确）：
```python
if fix_info.get("forward_verdict") == "pass":
    instruction = fix_info.get("instruction")
```

**逻辑说明**：
- `fix_attempts=0`：fix_info.instruction = instructions[0]（原始指令通过）
- `fix_attempts>0`：fix_info.instruction = 改写后的指令
- 两种情况都用 fix_info.instruction 即可，无需区分

### ✅ 修改 4：main() 函数调用
- 传递 `min_aesthetic_portrait` 参数给 filter_records()

## 验证结果

### 代码结构一致性 ✅
- Section 1: JSONL 工具函数 ✅
- Section 2: 跨 subset 去重 ✅
- Section 3: 筛选逻辑（含上游业务字段）✅
- Section 4: 业务逻辑（生成候选图）✅

### 数据流验证 ✅
```
输入（06/03）
  → filter_records()：筛选 forward_verdict="pass"
  → _extract_instruction()：提取 fix_info.instruction
  → collect_one()：收集池子图 + 生成 N 张
  → 输出：原记录 + candidate_edited_image_info
```

### 设计理念验证 ✅
1. ✅ 不为 forward_verdict=fail 的记录生成图片（节省资源）
2. ✅ filter_records() 筛选所有上游业务字段（与 06 步骤一致）
3. ✅ _extract_instruction() 逻辑正确（不依赖不存在的字段）
4. ✅ 代码健壮性增强（防御性检查）

## 测试建议

### 1. 单元测试
测试 `_extract_instruction()` 在不同场景下的行为：

```python
# 场景 1：fix_attempts=0（原始指令通过）
rec1 = {
    "instructions": ["original instruction"],
    "fix_info": {
        "instruction": "original instruction",
        "forward_verdict": "pass",
        "fix_attempts": 0
    }
}
assert _extract_instruction(rec1) == "original instruction"

# 场景 2：fix_attempts>0（改写后通过）
rec2 = {
    "instructions": ["original instruction"],
    "fix_info": {
        "instruction": "rewritten instruction",
        "forward_verdict": "pass",
        "fix_attempts": 1
    }
}
assert _extract_instruction(rec2) == "rewritten instruction"

# 场景 3：没有 fix_info（回退）
rec3 = {
    "instructions": ["original instruction"]
}
assert _extract_instruction(rec3) == "original instruction"
```

### 2. 集成测试
用 06/03 的实际输出测试 07/01：
- 确认 forward_verdict="pass" 的记录能正常生成
- 确认 forward_verdict="fail" 的记录被正确筛选掉
- 确认统计日志输出正确

### 3. 数据一致性测试
```bash
# 输入记录数 = 输出记录数（全量写出）
wc -l input.jsonl
wc -l output.jsonl

# 筛选统计：pass 的记录 + fail 的记录 = 总记录数
grep '"forward_verdict": "pass"' input.jsonl | wc -l
grep '"forward_verdict": "fail"' input.jsonl | wc -l
```

## 最终结论

✅ **07/01 的代码已经通过校验并完成必要修改**

修改后的代码：
1. 与 06/01、06/02、06/03 的设计模式完全一致
2. 正确处理 06/03 的实际输出数据结构
3. 不依赖不存在的 `changed` 字段
4. 只为 forward_verdict="pass" 的记录生成图片
5. 代码健壮性和可维护性得到增强

下一步可以直接运行 07/01，预期行为：
- 读取 06/03 的 hc_labeled.jsonl
- 筛选 forward_verdict="pass" 的记录
- 用 fix_info.instruction（原始或改写后）生成候选图
- 输出：原记录 + candidate_edited_image_info
