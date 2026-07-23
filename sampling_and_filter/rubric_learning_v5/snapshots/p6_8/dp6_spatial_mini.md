# DP6 Spatial Ratio — Per-ROI Judge Mini-SOP

**Scope**: 判断主体的**尺寸 / 画幅比例 / 位置 zoom** 是否合理.

**触发场景**: Detector 归类 `DP6_spatial`. ROI 通常覆盖**主体整体**或**画面框架**.

**Question**: 主体在 tgt 里的**相对尺寸和位置**与 src 一致吗? (除非指令明确要求 zoom/crop)

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 主体尺寸/位置基本一致 (< 5% 变化) |
| `violation` | 主体明显 zoom in/out / 缩放 / 位移 (且指令未要求) |
| `authorized` | 指令明确 "zoom in" / "zoom out" / "crop the frame" 等 |
| `unverifiable` | 画面元素太少 (纯背景) 无法参考，**或只看局部 crop 无法确定整图 zoom（见下）** |

**⚠ 局部 crop 限制 (v5 P6.7)**:
Judge 收到的是**局部 crop patch (含 30% padding)**，不是完整图像。
估算"整图 zoom / 主体在整幅画面里的占比变化"时，**只从 local crop 判断是不可靠的** —
crop 的边缘 padding 部分可能因为 diffusion 生成而变化，容易误判为"主体变大/变小 15-25%"。

**判决优先级**（尤其涉及 zoom / composition scale）:
1. 若能明确看到**局部 ROI 内部**存在 zoom / 缩放线索（e.g. 内部物件间的相对比例改了），才判 `violation`
2. 若只感觉"crop 里的物体好像变大/变小"但不能确认整图 → **判 `unverifiable` (speculative)**，不判 violation
3. crop context 提示会给你 bbox_1000 和源图尺寸，帮你判断 crop 的位置，但**不代表你能看到全图**

**扣分逻辑** (Judge 层参考):
- `no_change`: DP6 = 9-10
- `violation` 轻微 (5-15% 缩放): DP6 = 6-7
- `violation` 明显 (15-30% 缩放): DP6 = 3-5
- `violation` 严重 (> 30% 或大幅位移): DP6 = 1-2

---

## Anchor examples

**必须判 `violation`**:
- **pico_3b37** (stylize_preserve_id): 主体人物**变小 30%+** 且指令未要求 → `violation`
- **gie_7be2**: 主体位置从中央偏到左边 → `violation`
- **pico_7dff** (zoom in target): 若指令说 zoom in 但 tgt 没 zoom → violation (under-executed) — 但这属 DP1_execution 而非 DP6

**判 `authorized`**:
- 指令 "zoom in on the face" 且 tgt 确实 zoom → authorized
- 指令 "crop to portrait" 且画面变窄 → authorized

**判 `no_change`**:
- 主体占图比例在 src/tgt 基本一致 (差异 < 5%)

---

## Judging strategy

1. **视觉对比**:
   - 主体在 src crop 里占多大区域 (相对)?
   - 主体在 tgt crop 里占多大区域?
   - 画幅比例 (长宽比) 是否变了?
2. **考虑指令**: 有 zoom / crop / scale 相关关键词吗?
3. **cv2 数字**:
   - ORB match_ratio 高 → 空间对齐好 (no_change 支持)
   - match_ratio 低 → 空间关系变了 (violation 或 authorized)

---

## 输出格式（v5 P6.8 强制 Chain-of-Thought + JSON）

**Step 1**: 先用**自然语言**推理（直接写在正文里，不加代码块），覆盖：

1. **src 里主体尺寸/位置怎样？tgt 里主体尺寸/位置怎样？**
   - 具体描述（在画面里占比、居中程度、边缘留白）
2. **⚠ 你只看到局部 crop，不是完整图像**。若要判"整图 zoom / 主体占比变化"，务必谨慎：
   - crop 有 30% padding，crop 边缘变化不代表主体在原图里变了
   - 若不能明确看到主体本身的尺寸变化，判 `unverifiable` 而不是 `violation`
3. **变化的性质分类**（choose ONE）:
   - `authorized_change`: 指令明确要求缩放/裁剪
   - `target_side_effect`: 编辑目标带来的构图必然结果（e.g. Funko-Pop 风格头大身矮是风格特征）
   - `local_regen_noise`: 局部微差，无实质构图变化
   - `object_modified`: 主体在画面中的相对尺寸/位置有明显变化 (>15%) 且指令未要求
   - `none`: 无变化
4. **最终 verdict**（对应关系见下表）

**Step 2**: 在 ```json ... ``` 代码块里输出：

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "change_type": "object_modified | target_side_effect | authorized_change | local_regen_noise | none",
  "visual_observation": "src crop 主体尺寸/位置为 X, tgt crop 变为 Y. 相对变化 [估计比例]",
  "reasoning": "综合 Step 1: [推理]. 分类 [change_type]. 因此判 [verdict]",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

| change_type | verdict |
|---|---|
| `local_regen_noise` / `none` | no_change |
| `authorized_change` / `target_side_effect` | authorized |
| `object_modified` | violation |
| （无法判断） | unverifiable |

---

## 关键陷阱

- **不要混淆 DP6 vs DP13**: DP13 是**输出图长宽比**跟 src 差异 (画布尺寸), DP6 是**主体在画面里的相对尺寸**. 画布长宽比变了但主体保持中心 = DP13 违反, 不一定 DP6 违反
- **stylize op 有轻微缩放很常见** — 若变化 < 10% 且非指令要求, 判 borderline
- **crop 后视野缩小很常见** — 若指令暗含 zoom (e.g. "focus on face"), 判 authorized

---

## Certainty 校准 (v5 P6.3b 新增)

Judge 对可见空间变化, 用**视觉描述精度**决定 certainty (不是"我不太确定" 就 plausible):

| certainty | 何时用 |
|---|---|
| **certain** | 能**具体描述并大致量化** 变化: "从中央移到偏左"; "尺寸缩小 15%"; "构图更紧于上半身"; "位置略向右且下半身姿态改为交叉伸展" |
| **plausible** | 描述含"略""可能""估计" 且**未量化**具体位置/尺寸 |
| **speculative** | 只有 "似乎" / "感觉" 之类模糊语言, 无法说清楚 |

**关键 anchor** (v5 wrong18 gie_e933 教训):
Judge 曾描述 "主体位置略向右, 构图更紧于上半身, 且下半身姿态改为**明显交叉伸展**. 主体在画面中的**相对占比和身体展开方式都有可见变化**, 估计**超过轻微<5%的范围**." — 描述含"明显""可见""估计超过 5%", 是**具体可描述**变化, 应判 **certain** 而非 plausible.

若能说清"从 X 到 Y", 就是 certain. 只有"感觉不对但说不清哪里不对" 才用 plausible.
