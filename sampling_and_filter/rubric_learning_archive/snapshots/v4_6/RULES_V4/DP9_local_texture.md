# DP9: Local Texture & Pattern — 独特纹理和图案

**Trigger**: 源图含**独特局部 texture/pattern** (纹身 / 围巾图案 / 衣服 logo / 建筑装饰 / 织物纹理 / 头饰 / 徽章 / 海报文字/图案 等)
**What to check**: 这些独特元素在 tgt 图里是否保留？

---

## 为什么单列这个 DP

DP4 判"所有未提及属性"但颗粒度粗，subagent 常把 texture/pattern 归到 "宏观 preserve"。用户明确指出这类**局部标志性元素** (纹身、围巾纹理、logo、海报) 是**判 fail 的高频扣分点**，需要**逐个显式列出并对比**。

---

## 触发场景

DP9 触发（满足任一即触发）：
- 源图人物有可见**纹身 / 徽章 / logo / 衣服图案**
- 源图有**独特服饰元素** (围巾 / 特殊帽子 / 头饰 / 首饰)
- 源图背景有**含文字/图案的物件** (海报 / 招牌 / 装饰画 / 印刷品)
- 源图有**特色建筑装饰** (雕花 / 花纹墙面)

---

## 判分规则

**DP9.1 — 逐项列举**

Subagent 必须先**列出**源图里所有独特 texture/pattern 元素：

```json
{
  "identified_local_features": [
    {"id": "f1", "name": "围巾 (原图)", "description": "杂乱不规则黑白间隔纹路"},
    {"id": "f2", "name": "海报 (远处左侧)", "description": "蓝色底 + 白色文字, 左右两块浅蓝色差不明显"},
    {"id": "f3", "name": "T-shirt logo", "description": "圆形红色 logo"},
    {"id": "f4", "name": "远处人群面部", "description": "原图模糊但能辨表情"}
  ]
}
```

**列举原则**: 全图扫描，从主体到背景，不因元素"模糊/远处"而跳过。原图模糊 ≠ 允许 tgt 图更差；用户判分**包含远处细节**。

**DP9.2 — 逐项对比**

对每个 feature, 判断 tgt 图里是否保留：
- **完全保留** (视觉一致): score 10
- **保留 pattern 类型但细节漂移** (原图不规则 → tgt 依然不规则但纹路细节变了): score 7-8
- **保留内容但风格变化** (如指令允许风格化): score 6-7
- **保留内容但形态明显失真** (原图不规则 → tgt 规则): score 4-5
- **完全消失或替换** (原图 logo → tgt 没有 / 换成别的): score 1-3

**修旧如旧原则**: 原图模糊的元素在 tgt 里应保持相当的模糊程度：
- 原图模糊 + tgt 保持类似模糊 (可能因分辨率略清晰) → 8-10
- 原图模糊 + tgt **更加扭曲/失真** (即使原图就模糊) → 4-6
- 例: 远处人群原图模糊但能辨表情, tgt 极度扭曲 → 5-6

**DP9.3 — 授权例外**

如果指令**显式**含以下:
- "remove X"
- "replace X with Y"
- "change the pattern to Z"
- 则被指定 feature 的变化不扣

其他 feature 变化一律扣。

**DP9.4 — 打分**

DP9 分 = min(个别 feature score across 所有 identified_local_features)

---

## Anchor examples

**gie_a094072f9e66e5cd** (wizard hat → baseball cap):
- Identified features:
  - 蓝色海报 (远处): 保留内容但**左右色块色差**从不明显变明显 → score 5
  - 海报尺寸: 略缩短 → score 7
  - T-shirt 红黑格 & logo: 保留 → 10
  - 裤子/鞋子/花纹: 保留 → 10
- DP9 = 5

**pico_a9fbecf1338bf290** (anime stylize, scarf):
- Identified features:
  - 围巾纹路: 原图**杂乱不规则** → tgt **规则** (违反 pattern 类型) → score 4
  - 面部特征: 保留 (指令要求) → 8
- DP9 = 4

**pico_e777d37dfe789cf6** (Oktoberfest hat):
- Identified features:
  - 海报文字/图案 (近处清晰): 保留 → 9
  - 犀牛角上小姑娘 (近前景): 保留 → 10
  - 姑娘紫色 T-shirt: 保留 → 10
  - 装饰花环: 保留 → 10
  - 远处人群面部特征: 原图模糊但能辨表情, tgt 极度扭曲 → 修旧如旧违反 → score 5-6
- DP9 = min(...) = **5-6** (远处人群拉低)
- 判 fail 是符合规则的; 人工标 pass 是漏看了远处细节

**gie_ade53d12455fe95e** (cyclist jacket):
- Identified features:
  - 头盔: 保留 → 10
  - 商店背景: 保留 → 10
  - 骑车人 (右侧远处): 保留 → 10
  - 自行车车把: 颜色光泽变暗 → score 6-7
- DP9 = 6-7 (车把变暗)

---

## Subagent prompt template

```
读 src=<path>, tgt=<path>。指令 = "<instruction>"。

Step 1 (识别 local features):
在 src 图中**扫描全图**, 列出所有满足以下条件的元素:
- 独特 texture / pattern (纹身 / logo / 印花 / 织物纹理)
- 特色服饰元素 (围巾 / 帽子 / 首饰 / 头饰)
- 含文字/图案的物件 (海报 / 招牌 / 装饰画)
- 建筑装饰 (雕花 / 花纹)

如无, DP9 = 10, 跳过后续步骤。

Step 2 (授权检查):
指令是否**显式**含 "remove/replace/change pattern" 针对上述 feature?
如是, 排除被指定的 feature (不扣)。

Step 3 (逐项对比 src vs tgt, 输出 evidence_items):
对每个未被授权变化的 feature:
  {
    "location": "src 图中 feature 的具体位置 (如 '左侧女人的手腕' / '远处海报' / '主体人物围巾')",
    "src": "feature 在 src 图的视觉描述 (如 '杂乱不规则黑白间隔织物纹路')",
    "tgt": "feature 在 tgt 图对应位置的视觉描述 (如 '变成规则黑白条纹')",
    "preservation_level": "完全保留 | 类型保留细节漂移 | 风格变化 | 形态失真 | 消失或替换",
    "certainty": "certain | plausible | speculative",
    "feature_score": 0-10
  }

preservation_level → feature_score:
  完全保留 = 10
  类型保留细节漂移 = 7-8
  风格变化 (允许) = 6-7
  形态明显失真 (不规则→规则) = 4-5
  消失或替换 = 1-3

certainty 判定 (**治幻觉**):
  - certain: 两图并列看 feature 差异明显
  - plausible: 仔细对比才能看出
  - speculative: 不确定 (可能只是分辨率/风格微调)

**禁止**空泛的 "logo 变糊" / "纹理丢失" — 必须给 src/tgt 具体描述。

Step 4 (加权打分):
weighted_score = feature_score if certainty == certain
                 else round((feature_score + 10) / 2) if plausible
                 else 10 if speculative

DP9 分 = min(weighted_score across all features)

修旧如旧原则: 原图模糊的元素在 tgt 里应保持相当的模糊程度。
```
