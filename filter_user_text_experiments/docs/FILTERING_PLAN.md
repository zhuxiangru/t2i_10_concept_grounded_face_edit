# Human-Centric 数据筛选流程（FILTERING_PLAN）

> 单一权威文档。所有筛选规则、类目决策、数据集差异、扩展路径都在这里。
> 修改前先读完。规则变更必须在底部 **变更日志** 留痕。
>
> **配套文档**：`docs/JAY_REQUIREMENTS.md`（任务约束/Jay 原话/纪律）。
> **重启对话先读这两份**。

---

## 0. 任务背景

按 Jay 指令：
1. 复用现有图像编辑数据集（pico-banana-400k、gpt-image-edit-1.5m）的 **输入图 + 编辑指令**
2. 只保留 **human-centric** 数据（编辑作用于人 / 人像 / 人的服饰配件）
3. 用 GPT-Image-2 重生成结果图
4. 多样性：面部 / 半身 / 全身 / 单人 / 多人；男女老少；多种族
5. 重点编辑类目：上妆、精修人像、发型、配饰、五官、美颜

第一阶段产出：**200 条 走通流程**。后续按本文档扩展到 2 万 + 条。

---

## 1. 数据规模总览

| Subset | 总条数 | 含人像关键词 | 比例 |
|---|---:|---:|---:|
| omniedit/original | 856,992 | 194,967 | 22.8% |
| pico/multi-turn | 306,607 | 39,967 | 13.0% |
| pico/sft | 257,730 | 64,402 | 25.0% |
| omniedit/complex | 313,393 | 37,723 | 12.0% |
| omniedit/rewrite | 100,000 | 12,074 | 12.1% |
| ultraedit | 100,008 | 1,916 | **1.9%** |
| hqedit/generate | 93,597 | 16,088 | 17.2% |
| hqedit/edit | 89,585 | 15,966 | 17.8% |
| pico/preference | 56,473 | 15,676 | 27.8% |
| **总计** | **2,174,385** | **398,779** | **18.3%** |

> 关键词法是粗筛（只看 person/man/woman/face/hair 等核心词），LLM 二筛后的真实人本身比例可能再降 30-50%。**估算最终 human-centric pool ≈ 15-25 万条**。

---

## 2. 筛选 Pipeline 总览

### 2.1 四条筛选原则（P1→P4，优先级从高到低）

每条记录按以下顺序判断，命中即停止：

| 原则 | 触发条件 | 判断依据 | LLM 成本 | 剔除原因记录 |
|---|---|---|---|---|
| **P1 子集整体跳过** | `source_subset` 在 `SKIP_SUBSETS` | 数据集级别决策 | 零 | `subset_skipped` |
| **P2 edit_type 类别判断** | pico 数据集且有 `edit_type` 字段 | 预定义白名单/黑名单 | 零 | `pico_keep/drop:edit_type` |
| **P3 关键词正则** | pico neutral 类目 / pico multi-turn / 所有非 pico | 指令文本是否含人物相关词 | 零 | `*_no_kw` |
| **P4 LLM 判断** | 通过 P3 的灰色地带（`pending`） | GPT 读指令语义 | ~$0.001/条 | `hc_llm.reject_reason` |

> **论文写作注意**：每个阶段的丢弃量和丢弃原因都有完整记录（`hc_drop_summary.tsv` + `hc_llm.reject_reason`），可直接用于 paper 的 Dataset Construction 节，报告各阶段留存率和典型剔除原因示例。

### 2.2 完整 Pipeline 流程图

```
原始统一 JSONL (217 万)
   │
   ▼  ① 元数据规则筛 (P1 + P2 + P3，零 LLM 成本)
       - P1: 整体跳过低价值子集（SKIP_SUBSETS，当前为空）
       - P2: pico 数据用 edit_type 三段切（keep / drop / neutral）
             pico/multi-turn 无 edit_type → 直接走 P3
       - P3: neutral 类目 + 非 pico 子集用关键词正则过滤
       输出: hc_keep.jsonl（直接保留, ~26k）
             + hc_pending.jsonl（送 LLM, ~184 万）
             + hc_drop_summary.tsv（丢弃聚合，含原因）
   │
   ▼  ② LLM 二次筛 —— 两阶段（详见 §5）
       ②a calibrate: 100 条 ground truth 验证 mini 召回率
       ②b LLM mini  : gpt-5.4-mini 二分类 → hc_mini_labeled.jsonl
       ②c promote   : mini 通过的拼回原字段 → hc_promoted.jsonl
       ②d LLM full  : gpt-5.4 抽 person_scope + demographics
                      → hc_full_labeled.jsonl
   │
   ▼  ③ 类目均衡采样 (合并 hc_keep + hc_full_labeled，按 Jay 类目权重抽 N)
   │
   ▼  ④ 下载源图 (pico 直接 Flickr URL；其他数据集需流式 tar)
   │
   ▼  ⑤ GPT-Image-1/2 重生成结果图
   │
   ▼  ⑥ 人工 review (review_images.html 三联图对比)
```

**今天交付**：跑通 ① + ②a + ②b + ②c + ②d（小批量）+ ③ + ④ + ⑤ + ⑥ smoke。
**后续扩展**：mini 校准通过后扩 ②b ②d 至全量。

---

## 3. ① 元数据规则筛（pico-banana 部分）

Pico-banana **有 35 个 `edit_type`**，可以零成本三段切。

### 3.1 直接保留（强 human-centric, 总 14,943 条）

| edit_type | 总数 | 类目映射 |
|---|---:|---|
| Pose tweak (minor plausible change) | 2,396 | `pose_gesture` |
| Funko-Pop–style toy figure of the person | 2,251 | `identity_persona` |
| Clothing edit (change color/outfit) | 2,209 | `clothing` |
| Add/Remove/Replace Accessories (glasses, hats, jewelry, masks) | 2,049 | `accessories` |
| LEGO-minifigure rendition of the person | 2,046 | `identity_persona` |
| Change age / gender | 1,990 | `age_change` |
| Modify expressions (smile, frown, neutral) | 1,983 | `expression` |
| Sticker-ify the person with bold outline and white border | 1,926 | `identity_persona` |
| Simpsonize the person (yellow-skin cartoon style) | 1,770 | `identity_persona` |
| Line-art ink sketch of the person | 1,763 | `identity_persona` |
| Convert person to Pixar/Disney-like 3D cartoon look | 1,444 | `identity_persona` |
| Convert person to 2D anime/manga style (identity-preserving) | 1,301 | `identity_persona` |
| Convert person to Western comic cel-shaded style | 1,281 | `identity_persona` |
| Caricature with mild feature exaggeration (keep identity) | 1,248 | `identity_persona` |
| **小计** | **25,657** | |

### 3.2 直接剔除（与人无关的强信号, 总 ~14 万条）

| edit_type | 总数 | 剔除理由 |
|---|---:|---|
| Outpainting (extend canvas beyond boundaries) | 17,109 | 全靠看图，几乎不涉及人 |
| Add film grain or vintage filter | 16,739 | 全局滤镜 |
| Modern ↔ historical style/look | 16,326 | 主要是场景风格化 |
| Adjust global lighting (golden hour/fluorescent) | 16,183 | 全局光照 |
| Strong artistic style transfer (e.g., Van Gogh/anime/etc.) | 16,150 | 全局风格化（注意：与 "Convert person to anime" 不同，这条是整图） |
| Apply seasonal transformation (summer ↔ winter) | 15,995 | 季节，作用于场景 |
| Change weather conditions (sunny/rainy/snowy) | 15,185 | 天气 |
| Add new (handwritten/printed/etc) text | 5,278 | 纯文字 |
| Replace text in signs/posters/billboards | 4,594 | 纯文字 |
| Translate written text into other languages | 2,655 | 纯文字 |
| Change font style or color of visible text if there is text | 2,151 | 纯文字 |
| Change overall color tone (warm ↔ cool) | 17,293 | 全局调色 |
| Add new scene context/background | 17,285 | 背景 |
| Change the size/shape/orientation of an object | 14,787 | "object" 通常不指人；偶尔指衣物。**先全剔，后期可二筛回收** |
| Zoom in | 17,392 | 取景，不动人；除非 "zoom in to her face" 这种少数例外 |
| **小计** | **~140,000** | |

### 3.3 需 LLM 二次筛（中性类目，总 ~85,000 条）

| edit_type | 总数 | 二筛理由 |
|---|---:|---|
| Add a new object to the scene | 17,197 | 偶尔加的"object"是配饰/妆容（lipstick/glasses）|
| Remove an existing object | 17,525 | 同上反向 |
| Change an object's attribute (e.g., color/material) | 16,956 | 可能是衣服颜色、头发颜色 |
| Replace one object category with another | 16,785 | 可能换衣服、换发型 |
| Photo to cartoon/sketch/comic | 15,156 | 看是不是聚焦人 |
| Relocate an object (change its position/spatial relation) | 9,805 | 可能挪动人 |
| **小计** | **~85,000** | |

### 3.4 pico/multi-turn 处理

`metadata_edit_turn_prompts` 是 5 个 turn 的指令列表，**没有 edit_type**。我们已经在 unify 阶段把每 turn 拆成独立行（`is_multi_turn=true`, `turn_index=0..4`）。
**对每个 turn 走和单轮一样的关键词正则 → LLM 二筛流程**。
不同点：LLM 可看 `previous_turns` 解指代。

---

## 4. ① 元数据规则筛（gpt-image-edit / omniedit / ultraedit 部分）

这些数据集 **没有 edit_type 字段**。用关键词正则白名单过滤。

### 4.1 关键词白名单（HUMAN_RGX）

代码中将五类词合并为一个正则：

```python
HUMAN_RGX = re.compile(
    r"\b("
    # 人物身份词
    r"person|people|man|men|woman|women|boy|girl|child|kid|baby|..."
    # 代词
    r"|her|his|him|she|he|hers|himself|herself"
    # 面部 / 肢体部位
    r"|face|eye|nose|mouth|lip|hair|beard|neck|hand|arm|leg|..."
    # 妆容外观
    r"|makeup|lipstick|eyeshadow|blush|hairstyle|tattoo|..."
    # 服饰配件
    r"|shirt|dress|jacket|hat|glasses|earring|jewelry|..."
    r")\b", re.IGNORECASE
)
```

**逻辑**：指令命中任意一词 → 进 LLM 二筛队列；否则丢弃。

> **为什么不需要黑名单？**
> 白名单已经足够：纯风景/纯食物指令命中不了白名单，自然丢弃。
> "the man eating cake" 里有 `man`，白名单命中，不会误杀。
> 代码中**没有也不需要** NON_HUMAN_RGX 黑名单。

### 4.2 各 subset 适用规则

| Subset | 走规则筛？ | 命中率 | 备注 |
|---|---|---:|---|
| gpt-image-edit-1.5m / hqedit/edit | ✅ HUMAN_RGX | 17.8% | |
| gpt-image-edit-1.5m / hqedit/generate | ✅ HUMAN_RGX | 17.2% | |
| omniedit/original | ✅ HUMAN_RGX | 22.8% | 人像比例最高的非 pico 子集 |
| omniedit/complex | ✅ HUMAN_RGX | 12.0% | |
| omniedit/rewrite | ✅ HUMAN_RGX | 12.1% | |
| ultraedit | ✅ HUMAN_RGX | 1.9% | 绝对量 ~1,916 条，仍纳入二筛 |

---

## 5. ② LLM 二筛（HC Filter v3）—— mini 单阶段方案

输入是 ① 通过的 `hc_pending.jsonl`（pool ~184 万）。
**v3 之前**：mini→promote→full 两阶段，~$5k。
**v3 现在**：mini 单阶段直接出全 schema（含新增 `operation_type` 字段），单次调用。

### 5.1 流程

```
hc_pending.jsonl  (~184 万)
   │
   ▼  ②a calibrate (一次性, 100 条 ground truth)
       校准 mini 召回率，确认 ≥0.95 才放全量
   │
   ▼  ②b LLM mini single-stage  (gpt-5.4-mini, prompt v3 ~16k chars / ~4k tokens)
       输出全 schema：
         is_human_centric / operation_type / category / person_scope /
         demographic_hints / edit_target_in_text / reject_reason
       → hc_mini_labeled.jsonl
```

`hc_keep.jsonl` (规则保留 ~26k) 仍跑一次 mini 来补 person_scope + demographic_hints + operation_type 字段，与 hc_mini_labeled 同 schema 后合并采样。

### 5.2 输出 schema (v3)

```json
{
  "is_human_centric": true | false,
  "operation_type": one of 12 ENUM | null,    // ←  v3 新增
  "category":       one of 14 ENUM | null,
  "person_scope":   "face" | "half_body" | "full_body" | "multi_person" | null,
  "demographic_hints": {
    "gender":         "m" | "f" | "unknown",
    "age_band":       "child" | "young" | "middle" | "old" | "unknown",
    "ethnicity_hint": "asian" | "african" | "caucasian" | "south_asian" | null
  },
  "edit_target_in_text": "<≤15-word paraphrase>",
  "reject_reason": "<short>" | null
}
```

### 5.3 operation_type 12 类（重点：v3 新增）

`operation_type` 描述"编辑做了什么操作"，与 `category`（"主题类目"）正交。
12 个互斥枚举 + 完整定义见 `src/core/hc_filter_prompt.py`：

| value | 含义 | 例子 |
|---|---|---|
| `face_edit` | 局部改面部（妆/五官/肤质/胡须/表情） | Add red lipstick / Reduce wrinkles |
| `hair_edit` | 头发改动 | Change to a bob / Dye platinum |
| `accessory_edit` | 配饰增删改 | Add round glasses / Remove cap |
| `clothing_edit` | 服装增删改 | Replace dress with hanfu |
| `body_edit` | 身体（不含面部）外观 | Add tattoo on his arm / Slim waist |
| `pose_action` | 姿态/动作/人物互动 | Make her sit / Show him chasing |
| `identity_swap` | 整体身份/职业/历史/虚构形象 | Turn him into a samurai |
| `age_gender` | 年龄/性别变化 | Make her 20 years older |
| `multi_person_edit` | 加/删/换/重排画面里的人 | Add another woman next to her |
| `stylize_preserve_id` | 整体风格化但**仍能认出是同一人** | Convert her to anime style / Pixar 3D |
| `stylize_symbolic` | **拉平细节变图标/贴纸/玩偶** | Sticker / LEGO / Funko / Line-art / Simpsonize |
| `other_human` | 涉及人但不属上述 | 兜底 |

**关键边界 — symbolic vs preserve_id**：

- `stylize_preserve_id`: 主体仍是这个人，画风变了但**身份特征保留**（五官/姿态/服饰还能识别）。anime / Pixar / Caricature(keep identity) / oil painting / Frida Kahlo style 都在这里。
- `stylize_symbolic`: 主体被 **图标化/贴纸化/玩偶化**，**身份特征拉平消失**。Sticker-ify / LEGO / Funko-Pop / Line-art ink / Simpsonize 都是 symbolic。
- 这一区分对应 reviewer 标 verdict=meh 的 7 条 (2026-05-27 review_results)：
  这 7 条全部是 symbolic，verdict=meh 反映的不是 GPT-Image-1 质量问题，
  而是任务产物本身价值低 —— Jay 要的"上妆精修人像"和 symbolic 不重叠。

### 5.4 成本估算（按全量 184 万）

| 阶段 | 输入条数 | 单条成本 | 小计 |
|---|---:|---:|---:|
| ②b mini single-stage (~4k tok in) | 184 万 | ~$0.001 | ~$1,840 |
| **合计** | | | **~$1,840** |

vs. v3 之前两阶段方案 ~$5,045（节省 64%）
vs. 纯 gpt-5.4 全 full ~$13,800（节省 87%）

### 5.5 耗时（按 8 并发）

184 万 × ~3s/条 / 8 并发 ≈ **8 天**

> **实际策略**：先采样 ~10 万走 ②b（够 200 → 2 万 smoke），观察 operation_type
> 分布后再决定是否扩到全量。

### 5.6 校准（②a）

使用现成 ground truth：
- 正例：`hc_keep.jsonl` 抽 50 条（pico 已确认 human-centric 的 14 类）
- 负例：从 PICO_DROP 抽 50 条

跑 mini 看混淆矩阵：
- recall ≥ 0.95：mini 安全可用
- recall ∈ [0.90, 0.95)：可用但预期丢 ~10%
- recall < 0.90：放弃 mini，走 ②* 直接 full

**当前 calibrate 结果（2026-05-27, prompt v2）**：recall=0.940（边界值）。
Prompt v3 加入 operation_type 区分后预期更稳，需重跑 calibrate 验证。

## 6. ③ 类目均衡采样

### 6.1 采样原则

按 Jay 要求，采样目标是**多样性**，不是偏向某几个类目：

- **类目**：所有出现在 pool 里的类目**均匀分配**配额（`n / 类目数`），pool 不足的类目取实际数量
- **person_scope**：face / half_body / full_body 各约 30%，multi_person 约 10%（**目标，不强制**）
- **gender**：避免 >70% 单性别
- **age_band**：child / young / middle / old / unknown 尽量均衡
- **ethnicity_hint**：asian / african / caucasian / south_asian / unknown 尽量均衡

> 注意：smoke 阶段 200 条只做**类目均匀**（demographic 分层在扩量阶段再加）。
> 类目权重（makeup 15%、body_shape 2%……）是废弃的旧设计，Jay 从未要求，已删除。

### 6.2 200 条 smoke 策略

所有有效类目均匀分配，每类 `floor(200 / 类目数)` 条，余量补给 pool 最大的类目。

---

## 7. ④ 源图下载

| 数据集 | 源图位置 | 可下载 | 备注 |
|---|---|---|---|
| pico/sft | Flickr URL (`raw.open_image_input_url`) | ✅ 直接 wget | 多数 `c\d.staticflickr.com` 或 `farmN.staticflickr.com` |
| pico/preference | 同上 | ✅ | |
| pico/multi-turn | 多个 url，其中 `id == "original_input_image"` 是 Flickr | ✅ | turn_index>0 时源图是上一轮输出，需要先生成完上一轮 |
| gpt-image-edit-1.5m | webdataset tar.gz 内部相对路径 | ⚠️ 需流式拉取 tar | 暂不处理 |
| omniedit/* | 同上 | ⚠️ | 暂不处理 |
| ultraedit | 同上 | ⚠️ | 暂不处理 |

**今天 200 条 smoke 全部从 pico/sft 取**——保证图能下。

---

## 8. ⑤ GPT-Image-2 重生成

- **未确认 GPT-Image-2 是否已有公开 API**。当前能用的是 `gpt-image-1`。
- 如果 GPT-Image-2 没 API，先用 `gpt-image-1` 走通流程，发出后再切。
- 输入：源图 + 编辑指令（用 unify 里的 `instruction` 字段，pico 的 `summarized_text` 也可作备份）。
- 失败重试 3 次，记 metadata。

---

## 9. ⑥ 人工 review

复用 `review/review.html`，扩展为 **三联图视图**：
- 左：源图（input）
- 中：原数据集 target（旧 SOTA 模型生成）
- 右：GPT-Image-2 新 target

每条标注：
- 整体可用性（✅ / 🟡 / 🔴）
- 是否优于原 target
- 失败模式（如有）

---

## 10. 当前已完成

| 模块 | 状态 |
|---|---|
| `src/core/unify.py` | ✅ 217 万条统一完成 |
| `src/core/prompts.py` (旧的知识密度 v2) | ⚠️ 与本任务无关，**保留备查不再使用** |
| `src/core/score.py` (基于上面 prompt) | ⚠️ 同上 |
| `src/core/hc_filter_prompt.py` | ✅ 已写（含 Rule 1 (e) 兜底条款） |
| `src/core/hc_rule_filter.py` | ✅ 已写（P1+P2+P3，三段切 + 关键词正则） |
| `src/core/hc_filter.py` | ✅ 已写（P4，支持 `--mode mini\|full`） |
| `src/core/promote_mini_to_full.py` | ✅ 已写（②c 桥接：mini→full） |
| `src/core/calibrate_mini.py` | ✅ 已写（②a 校准 mini 召回率） |
| `src/sample/sample_for_smoke.py` | ✅ 已写（类目均衡采样） |
| `src/io/download_src_images.py` | ✅ 已写（并发下载 + 断点续传） |
| `src/client/image_edit_client.py` | ✅ 已写（GPT-Image multipart 客户端） |
| `src/core/generate_targets.py` | ✅ 已写（批量生图调度） |
| `review/review_images.html` | ✅ 已写（三联图 review 网页） |
| `scripts/run_hc_pipeline.sh` | ✅ 已写（一键 / 分步入口） |

---

## 11. 变更日志

- **2026-05-27**: 初版。规则与数字基于 217 万条 unified JSONL 实测。
- **2026-05-27**: `hc_filter_prompt.py` Rule 1 新增条目 (e)——"与人有关的其他一切"，覆盖姿态/动作、人物空间关系、肢体补全、身体改造、生理状态、手持物品等规则 (a)-(d) 未显式列出的边缘情况。同时新增兜底判断原则："去掉人后编辑无意义 → human-centric"。
- **2026-05-27**: ultraedit 从 SKIP_SUBSETS 移除。原方案因 1.9% 命中率判定低 ROI 整体跳过；纠正：1.9% × 100,008 ≈ 1,916 条绝对量仍可观，纳入 HUMAN_RGX 关键词筛 + LLM 二筛流程。`hc_rule_filter.py` `SKIP_SUBSETS` 现为空集合。
- **2026-05-27**: 删除文档原 §4.2 NON_HUMAN_RGX 黑名单设计——代码从未实现，事实上也不需要：白名单已足够（"the man eating cake" 含 `man` 会命中；纯风景/食物指令命中不了白名单自然丢弃）。原 §4.3"各 subset 适用规则"晋升为新 §4.2。
- **2026-05-27**: §2 重写为"四条筛选原则（P1→P4）"表格 + 详细流程图，明确每道关卡的触发条件、判断依据、成本和剔除原因字段；注明论文 Dataset Construction 节可直接引用各阶段留存率和 reject_reason。
- **2026-05-27**: §6 采样策略重写——删除自创的类目权重表（Jay 从未要求），改为按类目均匀分配配额；`sample_for_smoke.py` `stratified_sample` 替换为 `uniform_sample`，同时删除 `CATEGORY_WEIGHTS` 常量；§10 模块状态全部更新为 ✅。
- **2026-05-27**: ② LLM 二筛改为两阶段方案。引入 `HC_FILTER_PROMPT_MINI`（精简至 60% token，仅输出 is_human_centric + 粗类目 + reject_reason）+ `HC_FILTER_PROMPT`（full schema）。`hc_filter.py` 加 `--mode mini|full` 开关。新增 `promote_mini_to_full.py`（②c 桥接）和 `calibrate_mini.py`（②a 校准）。理由：184 万全量 full 需 ~$13.8k；mini→full 两阶段降至 ~$5k（节省 63%），同时保留 person_scope/demographics 抽取。pipeline shell 拆分为 9 个 stage：rule / calibrate / llm_mini / llm_promote / llm_full / llm_full_direct / sample / download / generate。
- **2026-05-27**: ② LLM 二筛改为 mini **单阶段** 方案 (v3)。Prompt 重写为 ~16k chars/4k tokens（之前 mini 仅 ~3k chars），让 mini 一次输出全 schema 含新增 `operation_type` 字段。**operation_type** 是 12 类互斥枚举，描述"编辑做了什么操作"，与 `category`（"主题"）正交。关键边界：`stylize_preserve_id` (anime/Pixar 等保 ID 风格化) vs `stylize_symbolic` (Sticker/LEGO/Funko/Line-art 等符号化抠图)。每个枚举值在 prompt 中带 6+ 例子 + 优先级规则 + 边界判定表（24 行）。废弃 `promote_mini_to_full.py`+`hc_filter --mode full`流程（保留代码备查）。成本由 v2 两阶段 ~$5,045 降至 ~$1,840（节省 64%），仍保留 person_scope/demographics 抽取能力。`verify_hc_schema_mini` 强化：检查 operation_type 枚举有效性 + cross-field consistency (HC=true 时 op/cat 不可空)。pipeline shell 删去 `llm_promote/llm_full` 默认 stage（仍保留作 legacy）。

