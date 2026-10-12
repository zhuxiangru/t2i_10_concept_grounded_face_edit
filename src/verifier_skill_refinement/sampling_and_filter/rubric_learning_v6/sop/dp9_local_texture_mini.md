# DP9 Local Texture — Per-ROI Judge Mini-SOP

**Scope**: 判断**局部纹理 / 材质 / 光泽 / 反射**是否被意外改动.

**触发场景**: Detector 归类 `DP9_local_texture`. ROI 通常是**物件表面**, 关注纹理级细节.

**Question**: 此 ROI 的**纹理特征** (光泽度, 粗糙度, 反射, 材质感) 是否保持?

---

## Verdict rules

| verdict | 何时用 |
|---|---|
| `no_change` | 纹理基本保持 (轻微 regen 抖动不算) |
| `violation` | 明显纹理变化: 光泽消失 / 材质变糊 / 反射消失 / 细节丢失 |
| `authorized` | 指令要求 (e.g. "make the surface matte") |
| `unverifiable` | 分辨率不足以判断纹理级差异 |

**扣分逻辑** (Judge 层参考):
- `no_change`: DP9 = 9-10
- `violation` 轻微 (细节略糊): DP9 = 6-7
- `violation` 明显 (材质感换): DP9 = 3-5
- `violation` 严重 (完全丢失反射/纹理): DP9 = 1-2

---

## Anchor examples

**必须判 `violation`**:
- **锤子反光丢失**: src 有火炉反光, tgt 没有 → `violation` (但轻微, 可能 borderline)
- **服装光泽变哑光**: 指令未要求, tgt 明显变哑 → `violation`
- **金属反射消失**: 指令未提, tgt 变成塑料感 → `violation`

**判 `authorized`**:
- 指令 "make the fabric matte" 且 tgt 变哑 → authorized
- stylize op 里的纹理简化 → authorized

**判 `no_change`**:
- 纹理级别 src / tgt 基本一致
- 轻微差异可归因于生成噪声

---

## Judging strategy

1. **视觉对比 crop**:
   - 表面**光泽度** (亮点位置和强度)?
   - 材质感 (软 / 硬 / 反光 / 磨砂)?
   - 微细节 (布纹 / 木纹 / 皮肤纹理)?
2. **cv2 数字**:
   - excess_ssim < -0.10 但 excess_color ≈ 0 → 结构变化 (纹理级) 可能存在
   - excess_ssim ≈ 0 但 excess_color > 0.10 → 颜色变但纹理保持

---

## Output schema

```json
{
  "verdict": "no_change | violation | authorized | unverifiable",
  "certainty": "certain | plausible | speculative",
  "visual_observation": "src crop 表面纹理是 X, tgt crop 是 Y. 具体差异 [光泽/材质/细节]",
  "reasoning": "指令 [是否] 允许纹理变化. 观察差异 [程度]. 因此判 [verdict]",
  "severity_hint": "clean | borderline | moderate | severe"
}
```

---

## 关键陷阱

- **不要混淆 DP9 vs DP4**: DP4 是"整体外观改变", DP9 特指**纹理级细节**. 颜色变属 DP4 主导, 光泽/材质属 DP9
- **stylize op 常伴纹理简化**: 若整图 stylize, DP9 violation 可能是 authorized (风格化必然简化纹理)
- **背景 texture 慎判**: 远景纹理即使 excess_ssim 差, 视觉看不出差别的话判 `unverifiable` 而不是 violation
