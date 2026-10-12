# 人物编辑 Taxonomy 定稿 v1 (2026-07-31)

> 自底向上构建: luna-max 抽取 4,762 条跨数据集样本 → 频率地图 → 收敛。
> 两根**正交轴**, 互不干扰:
>   - **轴一 = 本文档: 编辑类型 taxonomy** ("编辑做什么")
>   - **轴二 = 人物多样性审计** (肤色/年龄/性别, 视觉表观; 见 diversity_second_axis) — **不进本 taxonomy**
> 用途: 全量回标 (pico/gpt-image/imgedit) + 指导自造 (SFHQ) 时的位置表。

## 顶层规则

- 只收 **human-centric** 编辑。**非人物**(t-rex/volcano/家具/纯背景等) → `_DROP_ 非人物`, 丢弃不进库。
- `其他人物编辑 other_human`: 是人物编辑但不属下述明确类的兜底 (≠ 非人物丢弃)。
- **五官形态(静态) vs 表情(动态)判据**: 看改的是**永久形态**还是**瞬时状态**, 与部位无关。
    - 丰唇 / 改眼型 / 隆鼻 / 开眼角 → `面部/五官形态` (改永久形态)
    - 微笑 / 眼睛笑成月牙 / 张嘴 / 皱眉 → `姿态表情/表情` (改瞬时状态)
- **makeup 判据**: 化妆品性质的修饰(口红/眼影/腮红/眼线/睫毛/粉底/修容/高光/眉妆/整体妆/红润脸颊/红唇作为彩妆) → `面部/妆容`; 改虹膜色/五官形状等非彩妆 → 不算 makeup。

## 一级 / 二级 / 三级 结构

### 1. 面部 face
- **妆容 makeup** (三级, 完整清单先建全, 现数据仅口红+整妆, 其余靠自造):
  `lipstick 口红` / `eyeshadow 眼影` / `blush 腮红` / `eyeliner 眼线` / `mascara 睫毛` / `foundation 粉底` / `contour 修容` / `highlighter 高光` / `brow 眉妆` / `full_face 整体妆` / `cultural_makeup 文化/知识密集妆(花钿/唐妆/戏曲妆等)` / `other_makeup 其他妆容`
- **五官形态 features** (静态形态, 三级细分 + 兜底):
  `eyes 眼(眼型/双眼皮/开眼角)` / `nose 鼻(隆鼻/鼻型)` / `lips 唇形(丰唇/唇形, 非彩妆)` / `eyebrows 眉形(非眉妆)` / `chin_jaw 下巴/下颚` / `teeth 牙齿` / `other_feature 其他五官(留三级回标)`
- **肤质 skin** (二级 + 预留美颜子类, 现数据无, 靠自造):
  `smooth 磨皮/平滑` / `whiten 美白` / `acne_spot 祛痘祛斑` / `slim_face 瘦脸` / `wrinkle 皱纹/法令纹` / `complexion 肤色美颜(美黑/美白, cosmetic非种族)` / `other_skin 其他肤质`
- **其他面部 face_other**: 面部但难归上述 (留三级回标)

### 2. 毛发 hair
- **头发 head_hair**: 发型 / 发色 / 长度 / 质地 / 刘海
- **胡须 facial_hair**: 蓄须 / 剃须 / 胡型 / 胡色

### 3. 姿态表情 pose_expr
- **表情 expression** (动态瞬时状态): 微笑/大笑/皱眉/惊讶/睁眼闭眼/张嘴等
- **姿势手势 pose_gesture** (动作): 举手/转头/站坐/挥手等

### 4. 服装 clothing
`shirt 上衣` / `dress 连衣裙` / `pants 裤` / `skirt 裙` / `shoes 鞋` / `jacket_coat 外套` / `tie 领带` / `outfit 整套` / `other_clothing 其他服装`

### 5. 配饰 accessory
`hat 帽` / `glasses 眼镜` / `sunglasses 墨镜` / `necklace 项链` / `ring 戒指` / `bracelet 手镯` / `earring 耳环` / `scarf 围巾` / `bag 包` / `mask 口罩/面具` / `other_accessory 其他配饰`

### 6. 身体 body
- **四肢 limbs**: 手/臂/腿/脚/手指/指甲
- **体型 body_shape**: 高矮/胖瘦/肌肉

### 7. 整人 whole_person
- **增删人 add_remove_person**: 加人 / 删人
- **换身份 identity_swap**: 整体换成另一个人
- **风格化 stylize**: `stylize_symbolic 符号化(sticker/LEGO/Funko/线稿)` / `stylize_preserve_id 保ID风格化(anime/Pixar/漫画)`

### 8. 年龄性别 age_gender
`age_change 变老/变年轻` / `gender_change 性别转换`

### 9. 多人 multi_person
多人场景整体编辑 (增删改一组人)

### 10. 其他人物编辑 other_human
是人物编辑但不属以上明确类 (兜底, 保留)

### _DROP_ 非人物
主体非人 (物/景/动物/纯背景) → 丢弃

## 正交标注 (每条都打, 不占 taxonomy 层级)

- **operation**: add / remove / replace / recolor / reshape / restyle / modify_attribute / relocate / other
- **多样性轴 (对源图, 非指令)**: skin_tone(浅/中/深) / age_band / gender —— 采样时按此平衡

## 回标说明

- 全量回标对象: pico + gpt-image-1.5m + imgedit(清洗后). Inter-Edit/SEED 待定不回标(但 SEED 是 makeup 主要来源, 需要 makeup 时再纳入)。
- 引擎: 回标用 gpt-5.4-mini (量大); taxonomy 抽取阶段已用 luna-max。
- 回标输出: 每条打 (l1_大类, l2_二级, l3_三级 or null, operation)。三级为 null 或 other_* 的, 累积后看是否需要新增三级。
