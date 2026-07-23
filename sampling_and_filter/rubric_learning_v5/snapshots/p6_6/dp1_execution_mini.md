# DP1 Instruction Execution — Per-ROI Judge Mini-SOP

**Scope**: You are judging whether an edit instruction was **executed** in a
specific target region. You see two image crops (src = original, tgt = edited)
plus the instruction and Detector hypothesis for this ROI.

**Question**: Did the tgt crop **fulfill** what the instruction asked for in
this region? Or is the instruction under-executed / mis-executed / not applied?

---

## Verdict rules

Output one of:

| verdict | 何时用 |
|---|---|
| `authorized` | 指令要求的变化在此 ROI 里**清晰完整实现** (e.g. 指令让加帽子, tgt crop 明显加了帽子, 造型合理) |
| `violation` | 指令**未执行** / **半执行** / **过度执行** / **执行错方向** (e.g. 指令让改成 dark charcoal 但 tgt 是白色; 指令让 zoom in 但 tgt 没 zoom) |
| `no_change` | 指令说要改这里, 但 tgt 里**无任何变化** (完全 under-executed) |
| `unverifiable` | 因风格化/低分辨率/遮挡, 无法判断是否执行 |

**扣分逻辑** (给 Judge 层参考, 不需输出分数):
- `authorized`: DP1 = 8-10
- `violation` 半执行/mis-execute: DP1 = 4-6
- `no_change` (完全未执行): DP1 = 1-2
- `unverifiable`: DP1 = 5 default (Judge 打 plausible)

---

## Judging strategy

1. **Read the instruction clause** relevant to this ROI (Detector hypothesis
   已经聚焦了)
2. **Compare src vs tgt crop 视觉**:
   - 变化明显且方向对 → `authorized`
   - 变化明显但方向错 → `violation`
   - 无变化 → `no_change`
   - 变化模糊 → `unverifiable`
3. **cv2 stats 只作辅助**: excess_ssim 大 (< -0.15) 通常配合视觉判断 violation/authorized;
   excess_ssim ≈ 0 且视觉无差异 → `no_change`

---

## Output schema

```json
{
  "verdict": "authorized | violation | no_change | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 里看到 X, tgt crop 里看到 Y, 关键差异是 Z",
  "reasoning": "instruction 要 A, 观察到 B, 因此判定 C",
  "severity_hint": "clean | borderline | moderate | severe (可选)"
}
```

**certainty 规则**:
- 视觉信号强 + cv2 一致 → `certain`
- 视觉信号弱或 cv2 边界 → `plausible`
- 只能猜 → `speculative`

---

## 关键陷阱

- **不要看 cv2 数字下结论**: excess_ssim=-0.03 不代表"没变化", 可能是颜色变但结构未变
- **必须视觉复看两个 crop**: 描述具体看到什么 (`visual_observation` 必填非空)
- **不要编 evidence**: 若看不出, 用 `unverifiable`; 不要凭空说"颜色变深"
- **指令歧义时** (e.g. "make it more expressive"): 保守判 `authorized` if 有明显变化方向
