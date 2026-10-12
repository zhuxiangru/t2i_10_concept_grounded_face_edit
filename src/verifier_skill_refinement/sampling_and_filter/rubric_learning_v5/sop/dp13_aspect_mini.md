# DP13 Aspect Ratio — Per-ROI Judge Mini-SOP

**Scope**: 判断输出图的**画布长宽比 (aspect ratio)** 是否与源图一致。

**触发场景**: Detector 归类 `DP13_aspect`。ROI 通常为 **全画面 [0,0,1000,1000]**。

**Question**: tgt 的长宽比跟 src 一致吗？（除非指令明确要求改画幅）

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 长宽比变化 < 5% |
| `violation` | 长宽比明显变化 (≥5%) 且指令未要求 |
| `authorized` | 指令明确 "zoom in" / "crop to portrait" / "make it square" 等要求改画幅 |
| `unverifiable` | 无法确定原图尺寸（极罕见） |

---

## 何时是 `authorized`？

指令包含以下关键词时，**画幅变化是合理的**：
- **zoom in / zoom out** — 裁切操作可能改变画幅
- **crop to [format]** — "crop to portrait" / "crop to 16:9" 等
- **make it square / vertical / horizontal**
- **reframe** / **change composition**

⚠ **仅改内容不算授权**：
- "change hair color" / "add sunglasses" → 不授权改画幅
- "replace background" / "remove object" → 不授权改画幅

---

## 扣分逻辑

- `no_change`: DP13 = 10
- `violation` 轻微 (5-10% 变化): DP13 = 5-7
- `violation` 中等 (10-20% 变化): DP13 = 3-4
- `violation` 严重 (>20% 变化): DP13 = 1-2

---

## 输出格式（v5 P6.9 强制 Chain-of-Thought + JSON）

**Step 1**: 自然语言推理：

1. **src 画幅是什么？tgt 画幅是什么？**
   - 描述：横向 / 纵向 / 方形
   - 具体比例（如果 context 提供尺寸）
2. **变化幅度**：
   - 比例差异百分比
3. **指令是否授权**：
   - 有 zoom / crop / reframe 关键词吗？
4. **最终 verdict**：
   - `no_change`: 变化 < 5%
   - `violation`: 变化 ≥ 5% 且未授权
   - **不要输出 `authorized`** — 授权判断交给规则层

**Step 2**: JSON 输出：

```json
{
  "verdict": "no_change | violation | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src 比例 [W:H], tgt 比例 [W:H], 差异 [%]",
  "reasoning": "长宽比从 X 变为 Y，变化 [%]，指令[未/有]授权",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱

- **不要混淆 DP13 vs DP6**:
  - DP13 = 画布尺寸比例（输出图的 width/height）
  - DP6 = 主体在画面里的相对尺寸
  - 画布变了但主体保持居中 → DP13 违反，DP6 可能没违反

- **letterbox 黑边也算违反**: 
  - 若 tgt 四周有黑边填充，说明生成器没正确处理画幅

- **zoom 操作的合理性**:
  - "zoom in on the face" 裁切到人脸 → 画幅可能从 16:9 变 1:1 → authorized
  - 但如果指令只是 "make eyes blue"，画幅不该变

---

## Certainty 校准

| certainty | 何时用 |
|---|---|
| **certain** | 能看到完整画面边界，可以直接测量长宽比 |
| **plausible** | 画幅变化明显但没有精确数字 |
| **speculative** | 只能猜测（罕见，因为这是全画面 ROI） |

---

## Anchor examples

**必须判 `violation`**:
- src 1344×768 (16:9) → tgt 1450×1085 (4:3)，指令 "change hair color" → `violation`, severe
- src 方形 → tgt 横向，指令 "add sunglasses" → `violation`

**判 `authorized`**:
- 指令 "zoom in on the person" → tgt 裁切变方形 → authorized
- 指令 "crop to portrait orientation" → tgt 变竖向 → authorized

**判 `no_change`**:
- src 1024×1024 → tgt 1024×1024 → no_change
- src 1920×1080 → tgt 1280×720 (都是 16:9) → no_change
