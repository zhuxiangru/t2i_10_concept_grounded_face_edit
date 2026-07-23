# DP3 Scope Boundary — Per-ROI Judge Mini-SOP

**Scope**: 判断**指令 scope 外**的相同类别 instance 是否被意外改动.

**触发场景**: 指令使用**单一 anchor** (显式 "the woman on the left" / "single X" /
"one Y", 或隐式 "the person" / "唱歌的人" / "这个人") 指向单个 instance, 但 src
图里有 **≥ 2 个同类 instance**. 此 ROI 是其中**未被指令指定**的那个.

**Question**: 这个 ROI 里的 instance 在 src → tgt 之间是否**保持原样**?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 未被指定的 instance 保持原样 (仅生成噪声级别的差异) |
| `violation` | 未被指定的 instance 也被显著改动 (形状/颜色/位置/属性变了) |
| `authorized` | **少用** — 若指令隐含 "改所有此类 instance" 则 authorized (罕见) |
| `unverifiable` | 分辨率或遮挡使 instance 状态无法确认 |

**扣分逻辑** (Judge 层参考):
- `no_change` (scope 保持): DP3 = 8-10
- 1 个额外 instance 被改 (`violation` certain): DP3 = 4-6
- 2+ 个额外 instance 被改 (`violation` severe): DP3 = 1-3
- `unverifiable`: DP3 = 6 default

---

## Judging strategy

1. **确认这个 ROI 是"scope 外" instance** (Detector 已标注 dp_category=DP3_scope)
2. **对比 src crop vs tgt crop**:
   - 该 instance 的**形状 / 大小 / 位置 / 颜色 / 属性**是否一致?
   - 若明显不同 → `violation`
   - 若基本一致 (仅小 tone shift 或 regen 噪声) → `no_change`
3. **cv2 stats**:
   - excess_ssim < -0.10 且视觉确认变化 → violation certain
   - excess_ssim > -0.05 且视觉无差异 → no_change certain

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 里 instance 是 X, tgt crop 里是 Y",
  "reasoning": "指令只针对 [target instance], 此 ROI 是 [other instance], 观察到 Z",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱 (v4.10 audit 教训)

- **stylize 类 ops**: 指令说"stylize the singer", 图里 3 个人, 其他 2 个人也被
  stylize → `violation` severe (不是 authorized!)
- **"改这个人"** 类中文指令: 只针对 1 个 instance, 其他人保持原样 → 若变了 = violation
- **不要放过背景中的其他 instance**: 即使远景/模糊, 只要 src 有明确 instance,
  就要判断 tgt 是否 preserve
- **人物变瘦 / 变高**: 是 DP5_body_skin 或 DP6_spatial, 不是 DP3_scope (DP3 只管
  "该改的和不该改的 instance" 区分)

---

## Zoom / close-up 类指令的特例 (v5 P6.12 新增)

若 instruction 显式包含 zoom / close-up / closely / tightly / crop tightly / frame tightly / move in on 关键词，那么 **其他 instance 因 zoom 裁切而不可见，不是 scope violation**：

**判 `no_change`（zoom 副作用）**:
- **画面外的其他 instance 消失**: src 里可见的另一位女人在 tgt 里因被 zoom 裁掉不再可见 → **不是 scope violation**（不是"被改动"，只是被裁掉）
- **其他 instance 只看到局部**: src 里有完整的其他人物，tgt 里 zoom 后只看到手臂/半张脸 → **不是 scope violation**

**依然判 `violation`（真变化）**:
- **保留在画面里的其他 instance 属性变了**: tgt 里依然可见的另一位女人的脸型/发型/服装变了 → **violation**
- **保留的其他 instance 姿势/身份变了**: 保留下来但被主动重绘 → **violation**

**判决心法**:
- 问自己："其他 instance 是被裁掉了，还是被主动改动了？"
  - 被裁掉（画面外或部分裁切）→ `no_change`
  - 依然在画面里但改动 → `violation`
