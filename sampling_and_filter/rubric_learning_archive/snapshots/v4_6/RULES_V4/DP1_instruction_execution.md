# DP1: Instruction Execution — 指令执行准确性

**Trigger**: 永远触发
**What to check**: 每个 atomic modify clause 都做到了吗？做对了吗？

---

## 与其他 DP 的分工

- **DP1** 只查 modify_clauses 的**执行**：clause 是否做到？target 是否消失/变错？
- **DP3** 查 modify_clauses 的 **scope 溢出**：改 X 是否连带改了 Y？
- **DP4** 只查 modify_clauses **之外**的变化。**特别注意**：modify target 消失/丢失走 DP1（clause 完全没做），**不重复走 DP4**。
- **DP5-13** 各自专项。若与 DP1/3/4 重叠，subagent 应指明"已在 DPx 计过, 本处不重复"。

---

## 输入

- src, tgt 图路径 (你自己 Read)
- `modify_clauses` list from Phase 0
- `position_anchors` list from Phase 0

## 判分规则

**DP1.1 — 完整性**
逐条检查每个 modify clause 是否在 tgt 图中体现：
- ✓ 全部 clause 做到 + 目标符合 value 描述 → 8-10
- ⚠️ 部分 clause 做到 / 做到但目标偏移语义 (如 "dark green jacket" 但生成绿色偏浅) → 5-7
- ✗ 大部分 clause 没做 / 做错方向 → 1-4

**DP1.2 — 语义偏差**
target 描述里的**核心属性**必须精确匹配：
- 颜色: "dark red" ≠ "bright red"，"green" ≠ "olive"
- 材质: "leather" ≠ "denim"，"wool" ≠ "cotton"
- 数量/尺寸: "slightly reduce" 是 5-15% 幅度，> 30% 不算
- 位置: 见 DP2

如果 clause 说的东西**原图里根本不存在** (指令本身错误):
- Subagent 应明确指出 "instruction references non-existent X"
- 打分 3-5 (border)，让 DP14 uncertainty band 处理
- 不能因为指令错就给高分放过

**DP1.3 — sub-clause 逐条**
指令常含多个并列 clause (用 "and", "also", ";", "，" 连接)：
- 每个 sub-clause 独立打分，取 min
- 遗漏任何一个 sub-clause = 该项 ≤ 4

---

## Anchor examples (from user rationale)

**pico_3b4506cc25133329** (dog swim harness):
- 指令 3 clause: 变棕色 puppy / 保持自然光水纹 / 保持 existing harness
- Tgt: 狗改对 + 水/绳保持 + **harness 看不出来**
- DP1 = 4 (3rd sub-clause 视觉上找不到 harness → 遗漏)

**pico_e777d37dfe789cf6** (Oktoberfest hat):
- 指令: "give the far right man a Bavarian hat with feathers"
- Agent 错误定位到中间人 (Phase 0 拆错)
- 但实际最右边确实有 Bavarian 帽子
- DP1 = 8 (指令执行是对的，Phase 0 位置拆解错是 agent meta-error，见 DP2)

---

## Subagent prompt template

```
读 src=<path> 和 tgt=<path>。指令 = "<instruction>"。
拆解出的 clauses = <modify_clauses>。

对每个 clause 输出：
- clause_id
- executed: true / false / partial
- target_semantic_match: 0-10 (核心属性是否精确匹配)
- evidence: 具体在 tgt 图哪里能看到 (方位描述)

最后 DP1 分 = min(target_semantic_match) 除非有 clause 遗漏，
遗漏则 ≤ 4。
```
