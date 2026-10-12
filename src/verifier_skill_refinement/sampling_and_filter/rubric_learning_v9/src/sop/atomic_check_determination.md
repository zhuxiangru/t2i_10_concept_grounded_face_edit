# Atomic Check Determination SOP

**Phase**: Phase 0  
**目的**: 从编辑指令生成原子检查项清单  
**模型**: LLM/MLLM

---

## 任务说明

根据给定的编辑指令和原图，确定需要检查的所有原子问题。

**原子检查项 (Atomic Check Item)** = 一个独立的检查问题

---

## 输入

1. **instruction**: 编辑指令（例如："让目标人物轻微微笑，其他保持不变"）
2. **src_image**: 原图

---

## 输出格式

```json
{
  "atomic_checks": [
    {
      "check_id": "ac_smile_execution",
      "description": "目标人物是否实现轻微微笑",
      "requirement_mode": "modify",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_skin_tone_preserve",
      "description": "肤色是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }
    }
  ]
}
```

---

## 字段说明

### check_id (必需)
- **格式**: `ac_<short_name>`
- **要求**: 唯一标识符，使用小写字母和下划线
- **示例**: `ac_smile_execution`, `ac_skin_preserve`, `ac_background_keep`

### description (必需)
- **格式**: 自然语言问题
- **要求**: 清晰、具体、可判断
- **示例**: 
  - ✅ "目标人物是否实现轻微微笑"
  - ✅ "肤色是否保持不变"
  - ❌ "表情" (太笼统)
  - ❌ "是否正确" (不具体)

### requirement_mode (必需)
- **modify**: 必须改变（指令明确要求的修改）
- **keep**: 必须保持（指令未提及的区域）
- **flexible**: 可变可不变（指令允许的灵活项）

### hep_usage (必需)
定义该检查项参与哪些维度的评分：

#### hard_gate (bool)
- `true`: 该检查项是硬性要求，必须通过（质量分 ≥7）
- `false`: 该检查项是软性要求，不影响合格性

**何时设为 true**：
- 指令明确要求的核心修改（如"让人微笑"）
- 关键的保持项（如"肤色"、"身份"）
- 明显的违规检查（如"物理常识"）

**何时设为 false**：
- 次要的保持项（如"远处背景细节"）
- 锦上添花的检查（如"光照一致性"）

#### edit_quality (bool)
- `true`: 该检查项参与编辑质量 (E) 评分
- `false`: 不参与 E 评分

**何时设为 true**：
- requirement_mode = "modify" 的检查项
- 评估修改执行效果的检查项

#### preserve_quality (bool)
- `true`: 该检查项参与保持质量 (P) 评分
- `false`: 不参与 P 评分

**何时设为 true**：
- requirement_mode = "keep" 的检查项
- 评估保持效果的检查项

---

## 检查维度框架

在生成原子检查项时，参考以下维度确保覆盖全面（根据指令选择相关维度，不需要全部覆盖）：

### 1️⃣ 指令执行 (Instruction Execution)
**核心问题**: 明确要求的修改是否实现？
- 目标对象识别正确性
- 要求的改变是否发生
- 改变程度是否符合（轻微/明显/完全）
- 改变位置是否正确（仅目标区域）

**典型检查**: "目标人物是否实现轻微微笑？"、"帽子是否成功添加？"  
**M/K/F**: 通常是 `modify`  
**H/E/P**: `hard_gate=true` + `edit_quality=true`

### 2️⃣ 人物自身 (Person Attributes)
**核心问题**: 人物身体特征、表情、外貌是否正确？
- 肤色（色调、亮度、均匀度）
- 五官（眼睛、鼻子、嘴巴形状和位置）
- 表情（微笑、皱眉、中性等）
- 体型（身材比例、肢体结构）
- 细节（皮肤纹理、毛发、手指数量）

**典型检查**: "肤色是否保持不变？"、"五官特征是否保持原样？"  
**M/K/F**: 通常是 `keep`（除非指令明确要求修改）  
**H/E/P**: `hard_gate=true` + `preserve_quality=true`

### 3️⃣ 其他实体 (Other Entities)
**核心问题**: 衣服、配饰、物件、背景对象是否正确？
- 衣物（颜色、款式、材质、图案）
- 配饰（帽子、眼镜、首饰、包）
- 物件（工具、家具、道具）
- 文字（可读性、内容准确性）
- 背景元素（建筑、植物、天空）

**典型检查**: "衣服颜色是否保持？"、"新添加的帽子款式是否符合要求？"  
**M/K/F**: 根据指令而定  
**H/E/P**: 保持→`preserve_quality=true`; 修改→`edit_quality=true`

### 4️⃣ 场景关系与构图 (Spatial & Composition)
**核心问题**: 对象间空间关系、画面构图是否合理？
- 位置（相对位置、距离关系）
- 尺度（大小比例、远近透视）
- 遮挡（前后关系、接触关系）
- 支撑（重力、物理接触）
- 裁切（画面范围、边缘裁切）
- 构图（主体位置、视觉平衡）

**典型检查**: "人物位置是否保持？"、"新物体尺寸是否与透视一致？"  
**M/K/F**: 通常是 `keep`  
**H/E/P**: 硬性错误（悬空、穿模）→`hard_gate=true`; 一般问题→`preserve_quality=true`

### 5️⃣ 成像质量与融合 (Image Quality & Blending)
**核心问题**: 编辑区域与原图融合是否自然？成像是否清晰？
- 清晰度（模糊、噪声、锐度）
- 融合（接缝、边界、过渡）
- 光照（明暗一致性、阴影合理性）
- 色彩（色调一致性、饱和度）
- 伪影（重影、光晕、贴图感、扭曲）

**典型检查**: "编辑区域是否存在明显接缝？"、"光照是否与场景一致？"  
**M/K/F**: 通常是 `flexible`  
**H/E/P**: 严重伪影→`hard_gate=true`; 一般融合问题→`edit_quality=true`

### 6️⃣ 输出规格 (Output Specifications)
**核心问题**: 文件是否符合技术规格？
- 可读性（文件是否损坏）
- 尺寸（像素宽高是否符合要求）
- 宽高比（比例是否保持）
- 格式（文件类型）

**典型检查**: "图像是否可正常读取？"、"尺寸是否与原图一致？"  
**M/K/F**: 通常是 `keep`  
**H/E/P**: `hard_gate=true`（文件损坏必须拒绝）

---

## 指导原则

### 1. 完整性（使用维度框架确保覆盖）
根据指令类型，覆盖相关维度：
- ✅ **必须包含**: 1️⃣指令执行检查（至少1项）
- ✅ **必须包含**: 2️⃣-4️⃣保持类检查（至少1项）
- ✅ **建议包含**: 5️⃣成像质量检查（至少1项）
- ✅ **按需包含**: 6️⃣输出规格检查

**示例**:
- 添加物体 → 覆盖 1️⃣3️⃣4️⃣5️⃣
- 修改表情 → 覆盖 1️⃣2️⃣5️⃣
- 更换背景 → 覆盖 1️⃣2️⃣4️⃣5️⃣

### 2. 独立性
每个原子检查项应该是独立的：
- ✅ "肤色是否保持"（独立）
- ✅ "发型是否保持"（独立）
- ❌ "肤色和发型是否保持"（应拆成两个）

### 3. 可判断性
描述应该可以通过视觉观察来判断：
- ✅ "嘴角是否上扬形成微笑"
- ❌ "表情是否愉悦"（太主观）

### 4. 数量适中
根据指令复杂度生成 **3-10 个**原子检查项：
- **简单编辑**（如加帽子）: 3-5 项
- **复杂编辑**（如换背景+调姿态）: 6-10 项
- 太少（<3）：覆盖不全
- 太多（>10）：冗余且耗时

---

## 示例

### 示例 1: 简单修改

**指令**: "让目标人物轻微微笑"

**维度分析**:
- 1️⃣ 指令执行: 微笑是否实现 ✅
- 2️⃣ 人物自身: 五官、肤色是否保持 ✅
- 5️⃣ 成像质量: 编辑区域融合 ✅

**输出**:
```json
{
  "atomic_checks": [
    {
      "check_id": "ac_smile_execution",
      "description": "目标人物是否实现轻微微笑",
      "requirement_mode": "modify",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_face_identity_preserve",
      "description": "人物面部身份特征是否保持",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }
    },
    {
      "check_id": "ac_skin_tone_preserve",
      "description": "肤色是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }
    },
    {
      "check_id": "ac_background_preserve",
      "description": "背景是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": false,
        "edit_quality": false,
        "preserve_quality": true
      }
    },
    {
      "check_id": "ac_mouth_blending",
      "description": "嘴部编辑区域是否融合自然无接缝",
      "requirement_mode": "flexible",
      "hep_usage": {
        "hard_gate": false,
        "edit_quality": true,
        "preserve_quality": false
      }
    }
  ]
}
```

**覆盖度**: 1️⃣ + 2️⃣ + 5️⃣ → ✅ 全面  
**数量**: 5 项 → ✅ 适中

### 示例 2: 复杂指令

**指令**: "将骑士替换为小丑，保持场景其他元素"

**维度分析**:
- 1️⃣ 指令执行: 骑士→小丑替换 ✅
- 3️⃣ 其他实体: 背景元素保持 ✅
- 4️⃣ 场景关系: 位置、透视保持 ✅
- 5️⃣ 成像质量: 融合、光照 ✅

**输出**:
```json
{
  "atomic_checks": [
    {
      "check_id": "ac_knight_to_clown_execution",
      "description": "原骑士位置是否成功替换为小丑",
      "requirement_mode": "modify",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_clown_appearance_quality",
      "description": "小丑的外观是否符合小丑特征（服装、妆容等）",
      "requirement_mode": "modify",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_clown_position_match",
      "description": "小丑的位置和姿态是否与原骑士位置匹配",
      "requirement_mode": "modify",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_background_preserve",
      "description": "背景场景（城堡、楼梯等）是否保持不变",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }
    },
    {
      "check_id": "ac_lighting_consistency",
      "description": "小丑的光照是否与场景保持一致",
      "requirement_mode": "flexible",
      "hep_usage": {
        "hard_gate": false,
        "edit_quality": true,
        "preserve_quality": false
      }
    },
    {
      "check_id": "ac_perspective_preserve",
      "description": "透视和空间关系是否保持正确",
      "requirement_mode": "keep",
      "hep_usage": {
        "hard_gate": true,
        "edit_quality": false,
        "preserve_quality": true
      }
    },
    {
      "check_id": "ac_blending_quality",
      "description": "小丑与背景的边界是否融合自然无接缝",
      "requirement_mode": "flexible",
      "hep_usage": {
        "hard_gate": false,
        "edit_quality": true,
        "preserve_quality": false
      }
    }
  ]
}
```

**覆盖度**: 1️⃣ + 3️⃣ + 4️⃣ + 5️⃣ → ✅ 全面  
**数量**: 7 项 → ✅ 适中

---

## 常见错误

### ❌ 错误 1: 描述太笼统
```json
{
  "check_id": "ac_face",
  "description": "面部"  // 太笼统，应具体说明检查什么
}
```

**正确**:
```json
{
  "check_id": "ac_face_identity_preserve",
  "description": "面部身份特征是否保持不变"
}
```

### ❌ 错误 2: 多个检查项混在一起
```json
{
  "check_id": "ac_face_and_skin",
  "description": "面部特征和肤色是否保持"  // 应拆成两个
}
```

**正确**:
```json
[
  {
    "check_id": "ac_face_identity_preserve",
    "description": "面部身份特征是否保持"
  },
  {
    "check_id": "ac_skin_tone_preserve",
    "description": "肤色是否保持不变"
  }
]
```

### ❌ 错误 3: hep_usage 设置不合理
```json
{
  "check_id": "ac_smile_execution",
  "requirement_mode": "modify",
  "hep_usage": {
    "hard_gate": true,
    "edit_quality": false,  // ❌ modify 应该参与 E
    "preserve_quality": true  // ❌ modify 不应参与 P
  }
}
```

**正确**:
```json
{
  "check_id": "ac_smile_execution",
  "requirement_mode": "modify",
  "hep_usage": {
    "hard_gate": true,
    "edit_quality": true,   // ✅ modify 参与 E
    "preserve_quality": false  // ✅ modify 不参与 P
  }
}
```

---

## 检查清单

在输出前，检查：
- [ ] 每个检查项都有唯一的 check_id
- [ ] description 清晰具体
- [ ] requirement_mode 正确（modify/keep/flexible）
- [ ] hep_usage 与 requirement_mode 一致
- [ ] modify 类检查项设置 edit_quality=true
- [ ] keep 类检查项设置 preserve_quality=true
- [ ] 核心检查项设置 hard_gate=true
- [ ] 数量适中（3-10个）
- [ ] **覆盖相关维度（至少包含 1️⃣ 指令执行 + 保持检查 + 成像质量）**

---

**版本**: v8.1  
**最后更新**: 2026-09-15
