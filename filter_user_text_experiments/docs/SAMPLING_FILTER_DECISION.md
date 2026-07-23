# 采样过滤决策：丢 `omni/original × face_edit` 与 `hqedit/edit` 全集

> 文档目的：给 task #4（合并采样）确定**丢什么、留什么**，并把决策依据、对池子规模的影响、对后续按 `operation_type` 均匀采样的隐忧一次性记录清楚。后续重新审视采样策略时直接看这里。
>
> 上游来源：
> - `data/output/01_rule_filter/hc_keep.jsonl`（25,657 条 rule_keep）
> - `data/output/03_llm_filter/hc_mini_labeled.jsonl`（717,931 条；其中 `is_human_centric=true` 的 393,629 条）
> - 合并 pool = 419,286 条，对应已下载 src jpg 419,286 张（与 `outputs/oi_nonpico/` 全 100% 落盘对齐）。

---

## 1. 过滤规则总表（最终决策）

每一行是 `(source_subset, operation_type)` 这一格在合并 pool 里的处理。除非另注，**默认全留**。

| source_subset | operation_type | 数量 | 处理 | 备注 |
|---|---|---:|---|---|
| **omniedit/original** | **face_edit** | **59,999** | **丢** | 决策一，详见 §3 |
| omniedit/original | 其余 11 类 op | 187,461 | 留 | identity_swap / multi_person_edit / clothing_edit 等高质量大头 |
| **hqedit/edit** | **全部 12 类 op** | **13,225** | **丢** | 决策二，详见 §4 |
| hqedit/generate | 全部 12 类 op | 13,147 | 留 | 与 hqedit/edit instruction 完全重叠，留这一边即可 |
| omniedit/complex | face_edit | 385 | **留** | "侧重 face_edit"≠"必须是纯 face_edit"。详见 §5 |
| omniedit/complex | 其余 11 类 op | 60,863 | 留 | 多任务复合指令，对训练有信息量 |
| omniedit/rewrite | 全部 12 类 op | 14,751 | 留 | rewrite 后的精修指令，166 条 face_edit 是精品 |
| pico/sft | 全部 12 类 op | 32,963 | 留 | PICO 14 类 canonical instruction 已是高置信样本 |
| pico/multi-turn | 全部 12 类 op | 24,989 | 留 | 同上，多轮版本 |
| pico/preference | 全部 12 类 op | 8,534 | 留 | 同上 |
| ultraedit | 全部 12 类 op | 2,969 | 留 | 量小但偏 clothing/accessory/identity_swap，覆盖独特 |

**汇总**：419,286 − 59,999 − 13,225 = **346,062** 条。

**注意**：本表**没有**剔除 `stylize_symbolic`（13,671 条，主要来自 PICO 三件套）。task #4 之前的草稿里写过"按 operation_type 筛掉 symbolic 类"，但当前轮决策**先暂缓**：是否剔 symbolic 由后续采样阶段独立决定，本表只关注"指令 / 子集层面"的去噪。
## 2. 应用规则后的池子规模

### 2.1 总量

- 上一轮（路 X：丢 omni/original 全集 + hq/edit 全集） → 158,601 条
- 本轮（精细化：只丢 omni/original × face_edit + hq/edit 全集） → **346,062 条**
- 跟上一轮比净增 **187,461** 条（omni/original 的 11 个非 face_edit op 全救回）

### 2.2 按 operation_type 重新分布

| operation_type | 旧池 | 新池 | 备注 |
|---|---:|---:|---|
| multi_person_edit | 98,897 | 95,216 | 95% 保留 |
| clothing_edit | 86,396 | 83,447 | 96% |
| accessory_edit | 49,377 | 48,936 | 99% |
| other_human | 27,676 | 26,829 | 97% |
| pose_action | 26,251 | 24,795 | 94% |
| identity_swap | 18,301 | 16,608 | 91% |
| stylize_symbolic | 13,716 | 13,671 | （还没决定剔不剔） |
| hair_edit | 13,472 | 12,815 | 95% |
| stylize_preserve_id | 11,289 | 11,171 | 99% |
| **face_edit** | **64,713** | **4,591** | **7% 保留 ⚠️** |
| body_edit | 4,938 | 4,576 | 93% |
| age_gender | 4,260 | 3,407 | 80% |

11 个 op 都保留 90%+，唯一被严重削掉的是 `face_edit`（保留 7%）—— 这个削减是**主动设计的**，§3 解释为什么。

### 2.3 按 source_subset 重新分布

| source_subset | 旧池 | 新池 |
|---|---:|---:|
| omniedit/original | 247,460 | 187,461 |
| omniedit/complex | 61,248 | 61,248 |
| pico/sft | 32,963 | 32,963 |
| pico/multi-turn | 24,989 | 24,989 |
| omniedit/rewrite | 14,751 | 14,751 |
| hqedit/edit | 13,225 | **0** |
| hqedit/generate | 13,147 | 13,147 |
| pico/preference | 8,534 | 8,534 |
| ultraedit | 2,969 | 2,969 |
| **合计** | **419,286** | **346,062** |

OmniEdit 三件套占比从 74% 降到 76%（绝对量降但相对占比反而升，因为 hqedit/edit 整个被砍）。如果想压平 OmniEdit 主导地位，需要在采样阶段用 op 均匀采样而不是 subset 均匀采样。

---

## 3. 决策一：丢 `omniedit/original × face_edit`（59,999 条）

### 3.1 抽样证据

随机抽 8 条 omniedit/original × face_edit 指令，全部命中同一模板：

```
make him joyful
make her look surprised
show the girl as frightened
let the overseer be sad
let the girl be shocked
make the man look bored
make the cleric smile
make her look surprised
```

模板：`make/let/show [pronoun/role] [adjective/emotion]`。多次随机抽样结果几乎完全一致。

### 3.2 长度统计佐证

| (subset, op) | n | mean chars | mean words | p50 chars | p90 chars |
|---|---:|---:|---:|---:|---:|
| **omni/original × face_edit** | **59,999** | **24.5** | **4.7** | **23** | **34** |
| omni/original × identity_swap | 8,313 | 106.9 | 19.0 | 108 | 143 |
| omni/original × multi_person_edit | 79,287 | 101.6 | 18.6 | 99 | 142 |
| omni/original × clothing_edit | 41,756 | 77.1 | 13.5 | 76 | 110 |
| omni/original × hair_edit | 7,845 | 66.6 | 11.7 | 67 | 97 |
| omni/rewrite × face_edit | 166 | 133.2 | 22.4 | 110 | 224 |
| omni/complex × face_edit | 385 | 163.8 | 26.8 | 161 | 211 |

omni/original × face_edit 的 mean **24.5 chars / 4.7 words** —— 是同子集所有其他 op 长度的 1/3 到 1/4，是 omni/rewrite × face_edit 的 1/5，是 omni/complex × face_edit 的 1/7。这个长度量级根本撑不起"细粒度面部编辑"语义。

### 3.3 与项目目标的契合度

OmniEdit 的 face_edit 子集在原数据集设计上就是一个 **emotion-swap benchmark**：批量生成的"换表情"任务。如果项目目标是：

- ✅ **Jay-style 上妆精修人像 / 五官调整 / 肤质美颜** —— omni/original × face_edit 这 60k 用不上，丢
- ❌ **emotion-swap benchmark** —— 这 60k 是核心资产，不该丢

依据 BAGEL/OGEF 一系列工作和 Jay 多次明确表达的方向，**项目目标是前者**。FILTERING_PLAN.md §5.3 也写了 "Jay 真正想要的是 '上妆精修人像'，跟 sticker/LEGO 这种产物本身价值低的不重叠"。"emotion swap" 同样不在 Jay 的目标内。

### 3.4 真正的细粒度 face_edit 池子

| 来源 | face_edit 量 | 质量画像 |
|---|---:|---|
| pico/sft | 1,781 | PICO 14 类 + LLM 标的"细粒度面部" |
| pico/multi-turn | 1,584 | 同上，多轮 |
| pico/preference | 498 | 同上 |
| omni/complex | 385 | "改具体五官 + 多任务复合" |
| omni/rewrite | 166 | 精修指令（elf ears / pupils color / blur face） |
| hqedit/generate | 150 | AI 生成长 instruction |
| omni/original | 0（已丢） | — |
| 其余 | 27 | — |
| **保留池合计** | **4,591** | mean ≥ 90 chars |

去掉 omni/original 的 60k 表情题之后，face_edit 池子从 64,713 降到 4,591，**但质量画像反而上去了**（mean 长度从 30c 上升到 90c+）。

### 3.5 风险

face_edit 4,591 这个数字在按 op 均匀采样时能撑到多少 N？详见 §6 的"按 op 均匀采样配额表"。

## 7. PICO + UltraEdit 优先生成 vs HQ-Edit / OmniEdit 后处理

### 7.1 用户原话

> 我认为，PICO 和 ultraedit 的数据是可以全部保留的。但是 HQ-Edit，和 OmniEdit 好像不用全部保留。有一些过时的低质量的就不要了？
>
> 所以要不要先生成 PICO 和 ultraedit 的编辑后数据。
>
> 哦对，有个事情忘了。我们需要根据 operation_type 采样的。哎呀，这么说还是得看 HQ-Edit，和 OmniEdit 保留多少？

这两段话反映了两个互相牵制的需求：
- (a) PICO + UltraEdit **是高置信、可全保留**的子集 —— 量级 ~69k
- (b) **按 operation_type 均匀采样**需要从 HQ + OmniEdit 借量，否则 face_edit / hair_edit / body_edit / age_gender / identity_swap 这些 op 池子在 PICO + UltraEdit 内部不够

### 7.2 仅 PICO + UltraEdit 的 op 池子

（hqedit/edit 已丢，HQ-Edit 端只剩 hqedit/generate；下面按"PICO + UltraEdit"之外不算 hqedit/generate）

| operation_type | PICO+Ultra 合计 | 是否够独立支撑 op 均匀采样 |
|---|---:|---|
| ⚠️ stylize_symbolic | 13,498 | 够（但是否保留另议） |
| stylize_preserve_id | 10,835 | 够 |
| clothing_edit | 9,904 | 够 |
| accessory_edit | 7,625 | 够 |
| pose_action | 7,487 | 够 |
| other_human | 5,704 | 够 |
| multi_person_edit | 4,601 | 取决于配额 |
| face_edit | 3,890 | 取决于配额 |
| age_gender | 2,465 | 偏薄 |
| identity_swap | 2,124 | 偏薄 |
| body_edit | 782 | **不够** |
| hair_edit | 540 | **不够** |

总 PICO + UltraEdit ≈ 69,455 条。

### 7.3 不同 N 下需要从 HQ/Omni 借多少

每 op 配额 q = N/12，从 PICO+Ultra 池子取尽后，差额从 HQ/Omni 借：

| 目标 N | q | 需借 op | 需借总量 | HQ/Omni 角色 |
|---:|---:|---|---:|---|
| 1,200 | 100 | 无 | 0 | 不需要 HQ/Omni |
| 6,000 | 500 | hair_edit / body_edit | ~178 | 几乎不用 |
| 12,000 | 1,000 | 6 个 op 不够 | ~3,500 | 少量补血 |
| 24,000 | 2,000 | 8 个 op 不够 | ~12,000 | 显著占比 |
| 60,000 | 5,000 | 全部 12 op 都要借 | ~32,000 | HQ/Omni 起核心作用，需要质量过滤 |

### 7.4 推荐分档

| 档 | N | 目标 | HQ/Omni 用量 | 估算 GPT-Image 成本 |
|---|---:|---|---|---:|
| **档 1** | 500 | smoke / pilot | 几乎不用 | ~$240 |
| **档 2** | 1,500 | benchmark dev set | 中等（~9k 条） | ~$720 |
| **档 3** | 5,000 | 完整训练/评测 | 大量（~30k 条） | ~$2,400 |

**档 1** 最稳，可以直接用 PICO + UltraEdit 跑通整个 pipeline；之后扩到档 2/3 再处理 HQ/Omni 质量过滤。

### 7.5 单价估算依据

GPT-Image-2 在 vectorengine.cn 实际单价**未实测确认**。上面的成本估算按 OpenAI 官方 ~$0.04/张 的中等档。第一批 smoke run 跑通后应该看实际 billing 校准。

---

## 8. 后续 HQ-Edit / OmniEdit 质量过滤的可选思路

只在档 2 / 档 3 时需要做。两条路（不互斥）：

### 8.1 路 P：基于 instruction 文本的硬阈值

适用范围：HQ/Omni 的 (subset, op) 子集 → 按 op 单独筛。

| op | 阈值参考 | 效果 |
|---|---|---|
| 任一 | `len ≥ 30 chars` | 砍掉模板化指令；omni/original × face_edit 已被 §1 整体丢了 |
| 任一 | `words ≥ 6` | 跟上一条等价的另一种写法 |
| 任一 | category ∉ {兜底类} | 砍 `other_human` |

不需要 LLM、计算便宜。坏处是 PICO 的 canonical instruction 也可能被误丢（PICO 三件套不走这个过滤）。

### 8.2 路 Q：基于 LLM 的质量分

适用范围：HQ/Omni 任一子集中已经按 op 选出来的池子。

- 每条 instruction 跑 GPT-5.4-mini 打一个 quality score
- 按分排序，取 top-K
- 成本：~$0.001/条；如果只过 30k 条 ~$30

### 8.3 路 R：dedup + diversity sampling

适用范围：clothing_edit / multi_person_edit 这种本身池子大、容易出重复模板的 op。

- 用 instruction embedding（例如 SBERT）做聚类
- 每簇取 1 条代表，避免"add another woman"被采样 50 次
- 计算成本中等

### 8.4 当前不做

档 1（N=500）下 9 个 op 配额都能从 PICO + UltraEdit 满足；剩下 hair_edit / body_edit 的 ~178 条差额可以**直接从 HQ/Omni 不过滤地取**（量太小，质量过滤 ROI 不高）。

---

## 9. 下一步动作清单

按当前决策，剩下要做的：

### 9.1 task #4（合并采样的"合并"部分）

- **输入**：hc_keep.jsonl + hc_mini_labeled.jsonl（is_human_centric=true）
- **过滤**：应用 §1 总表
- **输出**：`merged_pool.jsonl`（346,062 行），每行字段：
  ```
  uid, source_subset, instruction,
  _category, _operation_type,
  src_path,                  # 指向 outputs/oi_nonpico/<subset>/<uid>.jpg
                             # 或 pico_image_download/outputs/<...> 的本地路径
  hc_pre_reason / hc_llm,    # 调试信息
  ```

### 9.2 task #4（合并采样的"采样"部分）

- 改 `sample_for_smoke.py`：
  - 取消 `_has_url` 强制（src 已经全在本地 jpg），改为校验 `src_path` 真实存在
  - 增加 `--by operation_type` 选项（替代默认的 `_category`）
  - 增加 `--exclude_op` 选项（用于剔 stylize_symbolic 等）

### 9.3 task #6（GPT-Image 生成）

- **smoke**：先跑 N=2~5 验证 vectorengine.cn endpoint + 单价
- **档 1 全量**：N=500，PICO + UltraEdit 几乎全用
- 后续：根据 smoke 单价决定是否扩到档 2 / 档 3

### 9.4 决策待定

- [ ] 是否剔 `stylize_symbolic`（13,671 条）—— 默认**先保留**
- [ ] 是否剔 `stylize_preserve_id`（11,171 条）—— 这是 anime/Pixar 化保 ID 的样本，原则上 Jay-style 项目可以保留
- [ ] face_edit 是否要从 omni/original 反向捞回长度 ≥ 60c 的"非模板"样本（§3.5）
- [ ] HQ-Edit / OmniEdit 在档 2 / 档 3 阶段如何质量过滤（§8）

## 10. 抽样证据附录：跨 op 跨 subset 指令风格对照

为后续重新审视决策保留原始证据。所有抽样种子 seed=42。

### 10.1 omniedit/original × face_edit（已丢，作为反面教材）

mean 24.5 chars / 4.7 words；池子 59,999 条。

```
make him joyful
make her look surprised
show the girl as frightened
let the overseer be sad
let the girl be shocked
make the man look bored
make the cleric smile
make her look surprised
```

### 10.2 omniedit/rewrite × face_edit（已留，166 条精修指令）

mean 133 chars / 22 words；池子 166 条。

```
[facial_feature, 102c] Add elf-style pointed ears to the individual,
                       making them proportional and aligned with the hairstyle.

[facial_feature, 307c] Modify the subject's ears to make them pointed and more
                       prominent. Adjust the clothing slightly, removing the
                       additional satchels, particularly the one with the metal
                       flask, and simplify the design of the straps for a cleaner
                       appearance...

[facial_feature,  83c] Change the two central eyes from red with orange pupils
                       to green with black pupils.

[facial_feature, 105c] Remove the central image of the person's face with a
                       starburst around the head, leaving the region blank.

[expression,      92c] Change the character's facial expression from one showing
                       determination to a sad expression.

[skin_beauty,     32c] Blur the face area in the image.

[other_human,    161c] Overlay the blurred face of a person with dark hair and
                       a saree on the right side of the image. Do not mention
                       any alterations to the blurred face as instructed.

[expression,     183c] Remove the blur covering the character's face and ensure
                       the facial expression is cheerful and smiling with eyes
                       open. Adjust the skin tones to match the rest of the image
                       seamlessly.
```

### 10.3 omniedit/complex × face_edit（已留，385 条多任务复合）

mean 164 chars / 27 words；池子 385 条。

```
[expression, 158c] Replace the background with a dense forest. Change the
                   wizard's robe to vibrant blue shades. Make the wizard's
                   facial expression joyous by adding a big smile.

[facial_feature, 163c] Replace the background with a plain white color, resize
                   the ears proportionally to slightly reduce their size, and
                   apply a smooth texture to the surrounding areas.

[expression, 166c] Render the character's expression solemn and reflective. Add
                   glowing ancient inscriptions to the scroll they hold. Replace
                   the background with an eerie library scene.

[makeup, 118c]     Change the lipstick color to deep red and the nail polish
                   color to teal. Replace the background with a marble texture.

[expression, 193c] Replace the dark background with a cosmic cloud scene,
                   introduce a subtle glowing aura encircling the figure, and
                   adjust the facial expression to convey a contemplative and
                   mysterious demeanor.

[expression, 119c] Resize the character slightly, change its facial expression
                   to a smile, and replace the background with a sunny garden.

[facial_feature, 126c] Place a visible face onto the person, alter the background
                   to display a beach scenery, and recolor the jacket to vibrant
                   blue.

[facial_feature, 160c] Replace the glowing eyes with a neutral appearance, change
                   the gray hood color to dark red, and replace the futuristic
                   cityscape background with a dense forest.
```

### 10.4 omniedit/original × identity_swap（已留对照组）

mean 107 chars / 19 words；池子 8,313 条。

```
Swap the chef in a green uniform with a man wearing a gray and orange racing suit
and gray and orange racing shoes.

Swap the white mythical creature with golden horns and long fur with a dark,
armored knight with a horned helmet.

Swap the cyborg with a female pilot with shoulder-length dark hair, wearing a
black uniform with a First Order patch on the left shoulder.

Swap the NASA astronaut suit with an olive green military flight uniform with
a Royal Canadian Air Force patch.

Add an anime character wearing a black and red robe with long, dark hair,
standing on the path in the foreground.

Swap the samurai armor with a weathered, kneeling stone statue of a grieving
woman in a long dress.
```

### 10.5 omniedit/original × multi_person_edit（已留对照组）

mean 102 chars / 19 words；池子 79,287 条。

```
Swap the female astronaut with a woman wearing a purple and white dress, white
gloves, and boots, and having long, wavy purple hair.

Remove a senior couple doing plank exercise in the foreground.

Swap the medieval knight with an older black man wearing a black hat, grey
scarf, and dark coat.

Add a small group of people standing in the foreground near the bamboo structure.

Add a woman in a long white dress and a yellow hat sitting in a chair on the patio.

Add three soldiers, one male and two female, and a child laying on a blanket
in the foreground.
```

### 10.6 解读

omniedit/original 的非 face_edit op 都是**写得很扎实**的指令（视觉描述充分、人物属性具体）；face_edit 这个 op 是模板化"换表情"的批量任务。这个差异是子集内部的 op-by-op 分布异质性，不是 omniedit/original 整体质量差。所以：

- 丢 omni/original × face_edit ≠ 丢整个 omni/original
- 是按 (subset, op) 二维定位"模板化"那一格

---

## 11. 当前文档版本与下次复盘条件

| 字段 | 值 |
|---|---|
| 文档版本 | v1 |
| 写作日期 | 2026-06-09 |
| 上游 hc_keep.jsonl | 25,657 行 |
| 上游 hc_mini_labeled.jsonl | 717,931 行 |
| 合并 pool（应用 §1 之前） | 419,286 |
| 合并 pool（应用 §1 之后） | 346,062 |

### 11.1 触发复盘的事件

下面任一发生时，重看本文档：

1. **smoke run 单价跟 §7.5 估算相差超过 2x**（影响档 1 / 2 / 3 的成本结论）
2. **face_edit 池子在 N=500 / 1500 配额下出现质量不达标**（可能要走 §3.5 反向捞 omni/original × face_edit）
3. **HQ-Edit / OmniEdit 训练时观察到 distribution shift**（合成 src 的副作用大于预期）
4. **决定剔 stylize_symbolic 或 stylize_preserve_id**（§9.4 的两个待决项）
5. **task #4 改完之后真实跑出来的 op 分布跟 §2.2 偏差超过 5%**（说明 hc_pre_* / hc_llm 字段在数据里有边角问题）

### 11.2 不触发复盘的事件

- 合并 pool 数量出现 ±100 级别的波动（hc_mini_labeled 重跑或补漏）
- 各 op 配额随机种子换了之后得到的样本不同
- HQ-Edit 单条 instruction 措辞不一样（GPT-4 生成本身有方差）

