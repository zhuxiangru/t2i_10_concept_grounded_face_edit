# Unverifiable Samples

**性质**: Agent 用 cv2 tool (SSIM/color_dist) 测出 non-target 背景/远处 texture 有 structural_change,
但**人肉眼确认不了**是不是真变化. 数据是真的 (工具不撒谎), 但语义上"这算不算 preserve
违反"是模糊的 — 可能是真变化 (你可能没看出来), 也可能是模型 regen 的"重画噪声" (VAE
encode/decode / 压缩差).

**处理**: 从严格 agreement metric 分母排除 (既不算 agree 也不算 disagree), 单独存档.

**⚠️ 避免偷懒**: 有些例子仔细看是能看出来的. 只有真的**逐区扫描仔细比对后仍无法判断**
才用此类别. 若肉眼能看出差异 (即使 subtle), 请归到相应 human/annotations_stale 类.

---

## 初次记录 (2026-07-14)

审 v4.10 wrong18 里 3 条"过严 case" 时, 用户明确表达"人眼看不出差异":

| UID | Op | Agent 说 | 用户 rationale |
|---|---|---|---|
| `pico_8b6801bdb99b96e6` | face_edit | DP4.2: floor/shadow/columns/buildings 全 severely changed | "我看不出有啥不同, 也许太细致了我肉眼没看出来" |
| `gie_6afb29ce53857e1f` | identity_swap | DP4.2: 前景+背景 lantern figures changed | "我没看出来前景和背景不应该改的地方哪里改了" |
| `gie_a38cfe24a7c33ed2` | multi_person_edit | DP3/DP4 base: non-target regions structural change | "肉眼看是不那么细致的, 也许太细致了没看出来" |

**共同模式**:
- 都是 **DP4/DP3 报 non-target background/远景 texture** 变化
- 都是 **agent tool 数字真实**但语义模糊
- 都不是 target 附近 / 人体 / 有 identity 的物件 (那些看得出来)

**对 agreement metric 的影响**:
- 之前 v4.8.2 wrong18 里含这 3 条 → v4.10 修好 8/18 = 44%
- 排除后 wrong15 → v4.10 修好 **8/15 = 53%**

---

## v4.11 SOP 长期解法: **Salience filter**

治本方法, 让未来 agent 自动不 flag 这类不可验证的差异:

**Crop 分 3 tier**:
- **Tier-1 (high salience)**: modify target + 人体 + 明显文字/logo/纹身/独特物件
  → 阈值严 (excess_ssim < -0.10)
- **Tier-2 (medium)**: 前景 / 家具 / 局部装饰
  → 阈值现值 (-0.15)
- **Tier-3 (low salience)**: 远景 / 天空 / 背景纹理 (灯光/树叶/远处人群)
  → 阈值宽 (-0.25 或 excess_color > 0.35) + 只 flag "certain-color-only" 不 flag structural

如此 agent 就不会因 background regen 噪声报 DP4.2 severely change,
这类 unverifiable 会自然消失.

**v4.11 待办** (task #43).

---

## 追加规则

**未来审判决时若归 unverifiable**:
- 必须在 rationale 里明确写"具体尝试了哪些视觉对比操作 (zoom / crop 对比 / 各角落扫查)
  仍无法判断"
- 不能直接勾选就完事 (validator/reviewer 会怀疑偷懒)
- 3 条以上 unverifiable 归到同一份决策 → 主 agent 收到后要提示"是不是有 salience
  filter 层面的系统问题"

**用户 2026-07-14 明确要求**:
> "后续标注也可以增加这个类别。不要要避免人工偷懒归类到这里。有的仔细看看还是能看出来的。"
