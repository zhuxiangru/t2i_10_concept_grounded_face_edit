# 左右方向歧义问题修复

## 问题描述

在编辑指令中，当同时使用**解剖学方向**（anatomical direction，如"her left arm"）和**viewer视角**（frame side，如"the right side of the frame"）时，会造成严重的歧义和混淆。

### 问题示例

**混淆的表达：**
```
"lower the woman's left arm on the right side of the frame"
```

这个表达有两个冲突的方向信息：
- `the woman's left arm` = 她的左臂（解剖学）
- `on the right side of the frame` = 在画面右侧（viewer视角）

当解剖学left和frame right指向同一只手臂时，这种表达会让读者困惑应该follow哪个参考系。

### 更糟糕的情况

在05 (`verify_reverse_instruction`)中，发现有些案例的方向被错误地改变了，导致forward和reverse指令的方向不一致。

## 解决方案

**核心原则：只使用一种参考系，不要混用。**

### 推荐做法（按优先级排序）

**1. 最优先（最明确）- 同时给出两个参考系并明确映射：**
```
✓ BEST: "her left arm (the arm on the right side of the frame)"
✓ BEST: "her right cheek (the cheek on the left side of the frame)"
```

**2. 次选（都可以接受）：**
```
✓ GOOD: "move the arm on the right side of the frame down to her side"
        （只用viewer视角）

✓ GOOD: "lower the woman's left arm"
        （只用anatomical，但有明确的主语"the woman's"或"her"）
```

**3. 禁止的表达：**
```
✗ BAD: "the left arm" 或 "left arm"
       （没有任何参考系：既没有主语指明是谁的anatomical方向，也没有说明是frame方向）

✗ BAD: "move the woman's left arm on the right side of the frame"
       （混用anatomical和viewer，且两者冲突时会造成严重混淆）
```

**关键区别：**
- ✅ `"her left arm"` - 有主语，明确是anatomical参考系
- ❌ `"the left arm"` - 完全没有参考系，彻底歧义

## 修改的文件

**文件路径：**
```
src/taxonomy.py
```

## 具体修改位置

### 1. JUDGE_VALID_INSTRUCTION_PROMPT（03步骤）

**变更：**
- `where` 字段只记录 viewer 视角，不再要求解释解剖学方向

---

### 2. FIX_INVALID_INSTRUCTION_PROMPT — RULE 4b（04步骤）

**变更：**
- 标题改为 "ELIMINATE LEFT/RIGHT AMBIGUITY"
- 明确禁止混用 anatomical 和 viewer 视角
- 添加 BAD 示例

---

### 3. VERIFY_REVERSE_REVIEW_PROMPT — CHECK 2(d)（05审核步骤）

**变更：**
- 增加第三种需要捕获的问题：MIXED reference frames

---

### 4. VERIFY_REVERSE_REWRITE_PROMPT（05改写步骤）

**变更：**
- 删除 "Anatomical wording may stay as extra detail"
- 改为 "Do NOT mix anatomical and viewer perspectives in the same phrase"

---

## 影响范围

### 受影响的步骤

1. **03_judge_valid_instruction.py**
   - 输出的`judge_info.grounding[].where`字段会更简洁
   - 只包含frame side，不再包含解剖学解释

2. **04_fix_invalid_instruction.py**
   - 输出的`fix_info.instruction`（forward指令）会避免混用
   - 输出的`reverse_info.instruction`（reverse指令）会避免混用
   - `side_checks`会标记所有左右冲突的情况

3. **05_verify_reverse_instruction.py**
   - reviewer会识别出混用的表达
   - generator会将混用的表达改为单一参考系
   - 最终的`verify_info.instruction`应该是清晰的

### 需要重新运行的步骤

如果要应用这些修改到现有数据，需要重新运行：
- **03** - 如果需要更简洁的`where`字段
- **04** - 必须重新运行，这是消除混用的关键步骤
- **05** - 必须重新运行，确保reverse指令清晰

**建议：** 从04开始重新运行，因为：
- 03的输出虽然会更简洁，但不影响正确性
- 04和05的改进直接关系到训练数据的质量

## 测试验证

### 验证方法

运行以下命令检查输出中是否还存在混用的表达：

```bash
# 检查04输出中是否还有混用
python3 << 'EOF'
import json
import re

pattern = r'\b(her|his|the \w+\'s) (left|right) (arm|hand|leg|cheek|face)\b.*\bon the (left|right) side of (?:the )?frame'

with open('outputs/04_fix_invalid_instruction/.../hc_labeled.jsonl', 'r') as f:
    for line in f:
        rec = json.loads(line)
        if 'fix_info' in rec:
            if re.search(pattern, rec['fix_info']['instruction'], re.IGNORECASE):
                print(f"Found mixed reference in forward: {rec['uid']}")
        if 'reverse_info' in rec:
            if re.search(pattern, rec['reverse_info']['instruction'], re.IGNORECASE):
                print(f"Found mixed reference in reverse: {rec['uid']}")
EOF
```

### 预期结果

- **修改前：** 会找到多条混用anatomical + frame的表达
- **修改后：** 应该不再有混用的表达，或者数量大幅减少

## 总结

这次修改解决了一个重要的数据质量问题：**方向表达的歧义**。

**核心改进：**
1. 明确禁止混用anatomical和viewer两种参考系
2. 推荐统一使用viewer视角（frame side）
3. 在03/04/05三个步骤中一致地应用这个原则

**预期效果：**
- 编辑指令更清晰、无歧义
- 减少模型在理解和执行指令时的困惑
- 提高训练数据的质量

---

**修改日期：** 2026-09-01
**修改人：** Claude (Opus 5)
