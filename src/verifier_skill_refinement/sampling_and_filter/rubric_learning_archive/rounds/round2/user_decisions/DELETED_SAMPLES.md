# Deleted Samples — 待改造清单

**用户明确要求 (2026-07-13)**: 所有标 `delete` 的样本不是永久扔掉, 而是**集中改造后可再用**.
先记录, 最后一起改造 (换 src / 修 instruction / 修 annotations).

**Dataset QA 计划 (2026-07-13, 用户新增)**:
> "后面可能我也要单独筛选一遍所有原图本身或者指令本身质量差的 case,
> 避免最后结果混入这种质量差的样本."

**当前 delete 只从 disagreement audit 里被动发现** (5/40). 需要一次**主动扫描**
全部 360 条 (train 96 + test 264 + round1 120), 找出:
- pair_reversed (src/tgt 顺序反了)
- poor_src_quality (原图本身畸形/低质/歧义)
- instruction_wrong (指令与图不符 / 已包含目标)
- annotations_wrong (manual_verdict 明显错但没标)

**扫描工具**:
- `scripts/18_detect_reversed_pair.py` — 治 pair_reversed (LLM-based, 单条已验证)
- 后续 `scripts/19_detect_src_quality.py` — 治 poor_src_quality (待开发)
- 后续 `scripts/20_detect_instruction_mismatch.py` — 治 instruction_wrong (待开发)

**执行时机**: v4.9 SOP 稳定后, 上 test set 之前, 先做一遍 full dataset QA scan.

---

## 改造思路

按 delete 原因分类:

### 1. `pair_reversed` — src/tgt 顺序反了
**改造方案**: 交换 src 和 tgt 位置, 保留 instruction, 重新标 manual_verdict
(通常 verdict 也翻转, 因为方向变了).

### 2. `poor_src_quality` — 原图畸形/低质
**改造方案**: (a) 找同 UID 的更好原图替换, (b) 或从数据集直接丢, 无法改造.

### 3. `instruction_wrong` — 指令描述与图不符
**改造方案**: 重写 instruction 使其匹配 src 内容; 或用 GPT 从 tgt-src diff
反推正确 instruction.

### 4. `already_satisfies` — 原图已满足指令
**改造方案**: 换 src (要求 src 不含 target attribute), 或换 instruction.

---

## 索引 (2026-07-13 v4.8.2 train96 audit 阶段)

**总 5 条 delete**, 来自 40 条 disagreement audit.

### stylize_symbolic (1)

- **`pico_9916483a3c4066eb`** — `pair_reversed`
  - Instruction: "Transform their Simpsonized environment and clothing to a 1980s retro style."
  - 用户 rationale: "原图就是 1980 年的, 生成图反而是辛普森风格. 编辑的原图更像是现在的生成图 + 编辑指令 → 原图. 这种是错误的 case."
  - Scanner 独立验证 (18_detect_reversed_pair.py): confidence=0.92, reason: "src 是真实照片, tgt 是 Simpsons; 指令 Simpsonized→1980s, pre-edit 应该是 Simpsons"
  - **改造**: 交换 src/tgt (即用现有 tgt 作为 src, 现有 src 作为 tgt), 保留 instruction, manual_verdict 保持 fail 或重审

### clothing_edit (1)

- **`gie_7abcb1fdbbeee408`** — `poor_src_quality`
  - 用户 rationale: "原图太差了。而且原图和生成图一点也不像, 都看不出是原图的编辑图."
  - **改造**: 无法内部改造, 可能直接丢. 或找同批次替代 src.

### face_edit (1)

- **`gie_571529a99165467b`** — `poor_src_quality`
  - 用户 rationale: "中心区域被来就个机器人的脸."
  - **改造**: src 已经含机器人脸, 无法作为 face_edit 起点. 换 src 或换 op.

### hair_edit (1)

- **`gie_9d3d1eae5cac8482`** — `already_satisfies` + `instruction_wrong`
  - Instruction: "high ponytail style"
  - 用户 rationale: "原图本来就有个高马尾辫... 原图本来应该只有 bright blue mohawk with blonde hair. 编辑后的图应该只有 a similar tousled high ponytail style. 而不是把这两个发型混合在一起."
  - **改造**: 换 src 使其不含 high ponytail (只 mohawk); 或改 instruction 精确描述从 mohawk 到 ponytail.

### identity_swap (1)

- **`gie_3543d7eac5adfa97`** — `instruction_wrong`
  - Instruction: "The astronaut has been reimagined in a steampunk style for the right side of the diptych."
  - 用户 rationale: "图里明明就没有双联画 (diptych)"
  - **改造**: 重写 instruction 去掉 diptych 假设; 或换 src 为真实 diptych 图.

---

## 未来 append 规则

以后每轮 audit 出现新 delete 追加到本文件, 保持时间戳 + 原因分类 + 改造方案.
最后集中改造由项目结束前的 dataset cleanup 阶段处理.

## 处理优先级

1. `pair_reversed`: **最高**, 简单交换即可, 修正后立即可用
2. `instruction_wrong`: 中, 需 LLM 辅助重写 instruction
3. `already_satisfies`: 中, 需换 src
4. `poor_src_quality`: 低, 通常直接丢
