# DP12: Zoom-In Local Detail — 局部细节 zoom 检查

**Trigger**: modify 目标包含具体物件/细节 (不仅仅是"图像整体风格化"或"全图色调") — 大多数 op 都触发
**What to check**: 用 zoom-in 或裁剪的方式让 subagent 看清局部细节。

---

## 为什么单列这个 DP

用户明确指出："**agent 模型在判分的时候, 需要去 zoom in 进行细节观察**"。

Multi_person / accessory / face_edit / clothing_edit / hair_edit 类 op 里，目标物件常在图片中占较小面积或需要细致观察形态，subagent 直接读整图分辨率不够，容易看错手套形状、纽扣数量、logo 细节、面部细节、衣服细节。

V4 显式默认启用局部裁剪流程 — **只有明确不需要的 op 才跳过** (如全图风格化)。

---

## 触发场景

**默认触发** — 除非 op 明确不需要（如 stylize 全图 + 无独特细节），其他都触发：

- **必然触发的 op**:
  - `accessory_edit` (帽子/首饰/徽章局部)
  - `face_edit` (面部特征/表情细节)
  - `hair_edit` (发型形态/纹路)
  - `clothing_edit` (服装形制/纹理/袖口/领口)
  - `multi_person_edit` (逐人物细节)

- **通常触发的 op**:
  - `body_edit` (肢体/纹身/装饰)
  - `pose_action` (动作细节: 手/脚/表情)
  - `identity_swap` (面部特征匹配)
  - `age_gender` (面部/服装/发型细节)

- **有条件触发的 op** (视 modify target 而定):
  - `stylize_*`: 只在目标含**独特局部元素** (logo/pattern/纹身) 时触发；纯整体风格化跳过
  - `other_human` (背景人物/远处细节)

**特殊情况**:
- 前面 DP subagent 报 "detail unclear" 或 evidence 写得含糊 → 强制触发
- Modify 目标是**极小物件** (占图 < 1/16) → 强制触发

---

## 判分规则

**DP12.1 — Zoom 定位**

DP12 subagent 先估算 modify 目标在图像里的**大致坐标**:
- 相对位置: (x, y) 归一化到 [0, 1] × [0, 1]
- 相对尺寸: (w, h) 归一化到 [0, 1] × [0, 1]
- 输出: `{center: [x, y], size: [w, h]}`

**DP12.2 — 局部裁剪 + 复看**

用 Bash 工具 (sips) 或 Python (PIL) 裁剪 src 和 tgt 图的对应区域, 保存到临时路径:
```bash
sips --cropToHeightWidth <h> <w> --offsetY <y> --offsetX <x> <src> --out /tmp/src_crop.jpg
sips --cropToHeightWidth <h> <w> --offsetY <y> --offsetX <x> <tgt> --out /tmp/tgt_crop.jpg
```

然后再次 Read 裁剪图, 做**同区域 diff**:
- 局部对象的形态是否一致 (如手套是拳击套还是分指套)?
- 局部对象的颜色/纹理是否一致?
- 局部对象的位置在裁剪框内是否一致?

**DP12.3 — 打分**

局部细节:
- 形态一致 + 颜色一致 + 位置一致 = 10
- 形态一致但纹理/颜色略变 = 7-8
- 形态改变 (如拳击套 → 分指套) = 3-5
- 完全消失或替换 = 1-3

DP12 分 = 上述判断的 min

**DP12.4 — 反哺前面 DP**

如果 DP12 发现前面 subagent 因整图分辨率不足漏检的问题:
- 在 notes 记录 "detected via DP12 zoom-in"
- 相关 DP 分数调低 (因为原分基于漏检)

---

## Anchor examples

**gie_747c459bcb8a8106** (football gloves):
- 前面 DP1/DP3 subagent 看整图: 只报"手套颜色改了"
- DP12 触发 (手套占图 < 1/8)
- Zoom 到手套区域:
  - 左手: 变分指 + 抱着深棕色球 (原图是拳击套)
  - 右手: 分指 + 覆盖到袖长 (原图无, 露皮肤)
- 形态改变严重 → DP12 = 3
- 反哺: DP1 分应下调 (form 溢出), DP3 分应下调 (溢出到左边)

**pico_e777d37dfe789cf6** (Oktoberfest hat, far right):
- 前面 DP1 已识别帽子添加正确
- DP12 触发 (帽子是小区域)
- Zoom 到最右人头部:
  - 黑绿色 Bavarian 帽 + 羽毛 (与指令一致)
- DP12 = 10
- 无反哺

**pico_469e4ae159151cd7** (facial expression):
- Face_edit op, 触发
- Zoom 到每个人物脸部:
  - 最右人物: 表情改成微笑 (对), 但肤色偏黄
  - 老人: 表情大体保持, 但肤色变暗
  - 中间人物: 表情自然
- 反哺 DP5 skin tone

---

## 与其他 DP 的关系

- **vs DP1**: DP1 判"改对了吗"整图判断; DP12 是"改对了但细节呢"的复查。可以 DP1 = 8 但 DP12 = 3
- **vs DP3**: DP3 判"scope 溢出"; DP12 是"细节层面的溢出" (如手套 form 从拳击套变分指套)
- **vs DP11**: DP11 是幻觉复验; DP12 是分辨率复查。DP12 通常提供更准确证据反哺 DP1/DP3/DP4

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。
Modify 目标 = <modify_clauses>。

Step 1 (估算 modify 目标坐标):
在 src 图里, 每个 modify target 的
- center: 归一化坐标 [x, y]
- size: 归一化尺寸 [w, h]
如果 size 的任一维 > 0.4, 目标太大, DP12 跳过 (= 10)

Step 2 (裁剪局部):
Bash 调用 sips 裁剪:
sips --cropToHeightWidth <h_px> <w_px> --offsetY <y_px> --offsetX <x_px> <src> --out /tmp/src_crop_<uid>.jpg
sips --cropToHeightWidth <h_px> <w_px> --offsetY <y_px> --offsetX <x_px> <tgt> --out /tmp/tgt_crop_<uid>.jpg

Step 3 (Read 裁剪图, 局部 diff):
形态一致?
颜色一致?
纹理一致?
位置在裁剪框内一致?

Step 4 (打分):
形态+颜色+位置都一致 = 10
形态一致但颜色/纹理变 = 7-8
形态改变 = 3-5
完全消失/替换 = 1-3

Step 5 (反哺):
如果 zoom-in 发现前面 subagent 漏检的问题, 在 notes 记录
"detected via DP12 zoom-in", 建议 upstream DP 分数调整。
```
