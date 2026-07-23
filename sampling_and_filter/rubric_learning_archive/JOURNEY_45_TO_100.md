# 从 45% → 100% 的完整进步过程

从 LLM-as-Judge 直接给 pass/fail 到 per-sample target enumeration + 人工校准的完整复盘。20-sample smoke 集上匹配率从 45% 提升到 100%。

## 一句话总结

**先用通用 rubric 汇总打分行不通（v1/v2 卡在 45-50%），必须每个 sample 具体列出该保留什么、该修改什么、独立打分，才能不让缺陷被平均掉；然后再用人工反馈迭代校准打分刻度到与人工一致。**

**2026-07-08 更新**：阶段 5-6 的 100% 是"看着答案调 SOP"造成的过拟合。用无泄漏管道复评 round1 得 **52.9%**，与 round2 独立首跑 (48.1%) 一致 —— **v3 SOP 真实泛化能力就在 ~50%**。系统性偏差为过度宽容（false-pass ≫ false-fail）。详见阶段 7。

**2026-07-09 更新**: v4 SOP 从用户 13 条 train sample rationale 长出, 采用 4 pillar × 14 DP 路由架构 (主 SOP 5 KB, 细则按需 route)。8 条 walk-through 校准 8/8 一致 (含 2 条 v4 判 fail 更严格捕获用户漏看的问题)。累积 5 处规则调整。待小样本试跑验证工程链路后进入 96 条 train 集全量评估。详见阶段 8。

---

## 完整进步曲线

| 阶段 | 方法 | 匹配率 | 关键改变 |
|---|---|---:|---|
| v1 | 直接给 pass/fail 二分类 + 主观 confidence | 45% | baseline |
| v2 | round3 22-dim 通用打分（自 + critic subagent） | 50% | 通用维度掩盖具体缺陷 |
| v3 initial | 每 sample 独立列 preserve target + 逐条打分 | 70% | 强制不 default 10 |
| v3 + label 修正 | 用户复核发现 4 处人工看漏 | 90% | 3 个 false-fail + 1 个 false-pass 都是人工漏检 |
| v3 + 打分刻度校准 (20-smoke) | 从人工反馈提炼 5 条打分刻度规则 | **100% (20/20)** | 从"我给分刻度感"到"人工给分刻度感" |
| **v3 扩到 100-sample scale-up** | 用 SOP + 5 rules 判剩下 100 个，无 recalibration | **93.9% (93/99)** | headless-like 新窗口自动跑，1 skip 是 pass/fail 皆非的 edge case |
| **v3 + 6-divergence 复核 + 补 Rule 4 caveat/6/7/8** | 3 处人工漏检确认 + 2 处 SOP 内部不一致修正 + 1 处指令歧义 border 处理 | **100% (119/119)** | SOP 从 5 条 rule 扩到 8 条 rule + Rule 4 加 scope caveat |
| **round1 无泄漏 baseline (阶段 7)** | 全新窗口 + blinded input，同一 SOP 无 recalibration 首跑 round1 | **52.9% (63/119)** | 证明之前 100% 是过拟合到具体 sample 的记忆；真实泛化 ~50%，与 round2 (48.1%) 一致 |
| **v4 SOP 从 train rationale 长出 (阶段 8)** | 4 pillar × 14 DP 路由架构; 主 SOP 5 KB, 细则按需 route; 8/8 walk-through 校准一致 | (待验证) | 从 flat 8 rule → routed detection points; 目标 65%+ agreement, FP:FN 从 5:1 拉平; 待小样本试跑 |

---

## 阶段 1: v1 — 直接判 pass/fail (45%)

### 3 大要素

**(1) Feature 如何确定**：**没有显式 feature 列表**。只让判断 pass/fail + 一个 confidence 分。 Rubric `rounds/round1/rubrics/round3.md` 作为背景 checklist 给我参考（22 个 sub-dim），但**不要求逐条输出**。

**(2) 用什么工具打分**：
- Read tool（内置多模态 vision，claude 自己看图）
- 4 phase 走：Phase 1 decompose 指令 → Phase 2 self judge → Phase 3 spawn `general-purpose` subagent 作 critic → Phase 4 reconcile
- Prompt：见 `rounds/round1/AGENT_LOOP_SPEC.md`
- 打分依据：**主观 gestalt**（看整体图像 + 指令做一个感觉判断）

**(3) 总分规则**：
- 没有分数，直接 `final_verdict = "pass" | "fail"` + `confidence = 0.0-1.0`
- Verdict 是我根据整体印象直接给的，confidence 是我对自己判断的置信度

### 做法

给我 20 个 sample（源图 + 目标图 + 指令），每个我看图后直接输出：
```json
{
  "uid": "...",
  "final_verdict": "pass" | "fail",
  "confidence": 0.0-1.0,
  "reason": "one short sentence",
  "phase1..phase4": {...}
}
```

每个 sample 内部走 4 phase：
- **Phase 1** enumerate targets（看源图 + 指令，不看目标）
- **Phase 2** 我自己判分（看源图 + 目标）
- **Phase 3** 起一个 general-purpose subagent 做独立 critic
- **Phase 4** reconcile

工具用了：**Read tool（内置图像识别）**、**Agent tool（general-purpose subagent，用于 critic）**、**Bash（sips 验证 aspect ratio）**。

工作流写在 `sampling_and_filter/rubric_learning/AGENT_LOOP_SPEC.md`。

### 结果

**匹配率 9/20 = 45%**，跟 API baseline (45-55%) 持平甚至更差。

### 根因诊断（当时求助你的地方）

跑完 20 个之后我做了个 confidence-vs-agreement 分析：
```
conf>=0.9: 2/4 = 50%
conf>=0.8: 2/8 = 25%
conf>=0.7: 4/10 = 40%
conf>=0.6: 5/13 = 38%
```

发现 **confidence 越高，匹配率反而越低** —— 说明我的 confidence 完全没校准，最自信的判断错得最狠。

**你的反馈**：

> "你是只做二分类，还是输出一个分数，我可以从分数看出你认为是 0 还是 10 的打分？"
>
> "我说的是要 0-10 的打分。而这个打分，是根据所有特征的单独打分汇总而成的。你不是这个工作思路吗？"

—— **这是第一个关键转折点。我理解错了 SPEC，没做 sub-dim 打分，只做了二分类。你指出了这个错。**

---

## 阶段 2: v2 — 22-dim 通用打分 (50%)

### 3 大要素

**(1) Feature 如何确定**：**用固定的 22 维通用 rubric**（不是每 sample 定制）。Feature list 是从 `rounds/round1/rubrics/round3.md` 里读进来的：

| 类 | 维度 | 名称 |
|---|---|---|
| Compliance (C) | 8 | C1 main_edit_executed / C2 count_literal / C3 quantifier_scope / C4 orientation_direction / C5 spatial_position / C6 implied_components / C7 negation_removal / C8 style_typography_literal |
| Preservation (P) | 6 | P1 global_tone_consistency / P2 framing_camera_unchanged / P3 identity_preservation / P4 non_target_objects / P5 attribute_on_secondary / P6 style_scope_respected |
| Realism (R) | 4 | R1 hand_limb_anatomy / R2 physics_consistency / R3 groundedness_contact / R4 proportion_scale |
| Technical (T) | 4 | T1 aspect_canvas_match / T2 letterbox_border / T3 resolution_sharpness / T4 compression_artifacts |

每维有 0-10 anchor（见 `rubrics/round3.md` 的锚点表 —— 例如 P4 anchor 5 = "one prominent non-target object missing"）。**Feature 不是我找的，是用户 (你) 之前迭代出来的**（round0 → round1 → round2 → round3，每轮把 hard rules H1-H10 逐步细化成 sub-dim）。

**除 22 维 LLM 打分外，v2 还挂了 3 个 PIL/OpenCV pre-check signal（都在 `scripts/05_rejudge_with_new_rubric.py`）**：

| Signal | 实现 | 阈值 | 输出 | 作用 |
|---|---|---|---|---|
| `aspect_signal` (line 77) | `Image.open().size` 拿 src/tgt (width, height) → 算 ratio → `diff_pct = abs(sr - tr) / sr * 100` | 3% | 若超过 3% 且指令没有 zoom/wide/reframe 关键词，注入 `[ASPECT SIGNAL]` 提示 LLM 考虑 H1 触发 | 弥补 LLM 目测 aspect 的能力弱 |
| `tone_signal` (line 136) | `Image.convert("HSV").resize(128,128)` → 算 V/S 绝对均值 → `lum_diff`, `sat_diff` | 0.10 / 0.10 | 若超过阈值且 op 不在 stylize（allow global 重绘）里，注入 tone-drift 提示 | 抓 AI-pop 全局调色 |
| `object_signal` (line 188) | OpenCV ORB+RANSAC 把 tgt align 到 src，切 8×8 grid，算 edge/sat/lum drop，选 top-3 > 0.05 的 patch | edge/sat drop > 0.05 | 若 alignment 成功且有 patch 显著掉分，输出 top-3 patch 坐标 (row,col) 提示"这里 src 有内容 tgt 丢了" | 抓具体物体消失 |

所有 signal 是**在把图给 LLM 之前算的**，signal 字符串被拼在 prompt 里作为"客观提示"，让 LLM 优先考虑这些机器算得出来的证据。像素尺寸 (`sw × sh`, `tw × th`) 本身也作为客观信息注入。

Round1/2 的历史 rubric 版本里，这些数字尺寸对应 hard rule **H1 (canvas/aspect mismatch)** 和 **H2 (letterbox)** 的触发条件（round2 之前是 script 侧直接判 fail，round3 后改成注入到 LLM prompt 让 LLM 决定）。

**(2) 用什么工具打分**：
- Read tool 看图
- Bash + `sips -g pixelWidth -g pixelHeight` 验证 aspect ratio（防 hallucinate T1）
- **每个 sample 起 1 个 general-purpose subagent** 独立打完 22 维（critic）
- 我自己再打 22 维（self）
- Phase 4 reconcile: 逐维对比 critic 与 self，选一个 final 分
- 打分依据：**每维参考 rubric anchor**（0-10 分对应文字描述）
- Prompt 模板：见 `PROMPT_JUDGE.md` (原始版 v2)

**(3) 总分规则**：
- 22 个 int 分数写进 `phase4_final_scores`
- `computed_worst = min(scores)`
- `computed_mean = mean(scores)`
- **Verdict rule**: `pass iff worst >= 4 AND mean >= 7`（round3.md 里定义）
- 全 20 sample verdict 存到 `judge_agentloop_smoke_v2.jsonl`

### 做法

用 `rubrics/round3.md` 的 22 个 sub-dimension，每 sample 输出：
```json
{
  "uid": "...",
  "phase1_targets": {...},
  "phase2_self_scores": {"C1_main_edit_executed": {"score": 9, "why": "..."}, ..., "T4_compression_artifacts": {...}},
  "phase3_critic_scores": {同 22 dim},
  "phase4_final_scores": {22 dim reconciled},
  "computed_worst": <int>,
  "computed_mean": <float>,
  "computed_verdict_by_rubric": "pass" if worst>=4 AND mean>=7 else "fail"
}
```

Critic subagent 起了 20 次（每 sample 一次），负责独立打完 22 维、验证 aspect（sips）。

### 结果

**匹配率 10/20 = 50%**，只比 v1 好 1 个。

### 根因诊断

写了个脚本分析 sub-dim 分数 vs 人工标签：
```
HUMAN PASS: n=10   worst mean=5.20   mean mean=8.98
HUMAN FAIL: n=10   worst mean=4.40   mean mean=8.66
```

**Pass 组和 fail 组的分数分布几乎完全重叠**。最有区分度的 dim 是 P6 (+1.30 分)，其他都 ±0.5 以内。

分析 8 个 false-pass 的人工 note：
- s1 (`pico_feb1dc666a823f81`): "桌面的光线从黄色变为浅土黄色" — 光线颜色微变
- s2 (`gie_3e8782ca3ecfe9b1`): "蜡烛不见了" — 一个具体物体丢失
- s5 (`pico_cbe3a40c38ee4fb5`): "royal blue 颜色经过水的折射要发生颜色变化，模型不懂物理" — 物理不真实
- s13 (`pico_d2951d00e5b21bfb`): "左二位置人不见了" — 位置级 count 丢失
- s14 (`gie_c83e216755a9fda2`): "左侧柱子没有保持住" — count 级丢失
- s18 (`pico_debee4f45baf417c`): "引入额外加深和锐化了" — 微妙锐化

**核心问题**：22 维通用 rubric 里，P4 (non-target objects) 是个 aggregate 维度。当我看不到明显问题时会默认打 10，一个 sample 里具体丢了什么（蜡烛、左二人、左柱）都被 P4 aggregate 平均掉了。rubric 阈值 `worst >= 4` 太宽，被打了 P4=4 的样本还是 pass。

**你的反馈**：

> "要"更细粒度 sub-dim 定义 + 有针对性的 sample-specific preserve target enumeration + 强制逐条 preserve 打分"吗"

—— **这是第二个关键转折点。你指出必须每个 sample 具体列它自己的 preserve targets，不能共用一个 22 维模板。**

---

## 阶段 3: v3 initial — per-sample target enumeration (70%)

### 3 大要素

**(1) Feature 如何确定** —— **核心变化，从共用 rubric 变成 per-sample 定制**：

每个 sample 分两类 feature：
- **modify_targets**: 从**指令原文**里解析所有子从句成独立 target。比如指令
  > "polished rose gold case, dark brown leather strap, white dial with Roman numerals, slim blue hands, same angle and scale, top-left lighting with shadows/reflections"

  解析成 7 个独立 target（每个都是指令明说的一个子从句）。

- **preserve_targets**: 从**看源图**枚举所有该保留的东西。**没有固定 template**，看源图有什么就列什么：
  - 具名主体（"5 wooden figurines", "black headband on older seated woman"）
  - 场景结构（"orange striped awning", "left row of 4 concrete columns"）
  - 文本/watermark（"KASHIF MARDANI 050709 watermark"）
  - 摄影语言（v3 校准后加入）: DoF/焦点/暖冷调
  - aspect / letterbox

**Feature 是我用 Read tool 看源图后手工列的**（不是自动化，也不是从 rubric 抄）。指令来源于源图观察 + 语义合理性推理（"这个图里有 X，如果指令没说要改 X，那 X 就是 preserve target"）。

**(2) 用什么工具打分**：
- Read tool 看源图 + 目标图
- Bash + **sips** 验证 aspect（macOS 内置命令，等价于 v2 的 `Image.open().size` 但更轻量）—— 每 sample 手动跑 `sips -g pixelWidth -g pixelHeight <file>` 拿 pixel width/height 算 ratio
- **PIL aspect/tone/object 三个 pre-check signal 在 v3 里不再自动挂上去**（v3 不走 `scripts/05_rejudge_with_new_rubric.py` 脚本流水线），但 aspect 的 sips 手工验证保留 —— 我发现 v1/v2 里 critic subagent 会 hallucinate aspect 变化（20 个 sample 里 ~7 次），所以 v3 每次手动 sips 校验以防误报 T1
- **subagent 只在需要精确验证时才用**（不再每 sample 打全套 22 维），例如：
  - `s13` 数左 panel 球员数（`Agent(general-purpose)` prompt 只问 "count exactly players in left panel of both images"）
  - `s14` 数左侧柱子（同上）
  - `s3` 验证"far-left blue-shirted person"是否 preserved
- **每条 target 独立打 0-10 分 + 一句 why**，不允许 default 10
- 打分依据：round3 rubric anchor + 你后来提炼的 5 条校准规则（见阶段 5）
- Prompt 模板：见 `PROMPT_JUDGE_V3.md` 的 Phase 1-4 workflow

**(3) 总分规则**：**从 aggregate 变成 min-of-targets**
```
min_modify   = min(score for t in modify_targets)
min_preserve = min(score for t in preserve_targets)
verdict = "pass" if (min_modify >= 5 AND min_preserve >= 5) else "fail"
```

阈值 **5** 在 20-sample smoke 上 empirically 校准出来 —— ≥4 太宽 (漏掉 human fails)，≥6 太严 (over-fail)。

**为什么 min 而不是 mean/weighted**：v2 的教训是 aggregate 会把具体缺陷（P4 里丢的一条蜡烛）平均掉。用 min 是"任一必要 target 失败即 fail"的语义，符合人工"发现一处严重问题就判 fail"的思路。

### 做法

每 sample 手工列出：
- **modify_targets**: 拆解指令每一个子从句为独立 target（"polished rose gold case"、"dark brown leather strap"、"same angle and scale"）
- **preserve_targets**: 具体到"5 个木质小人偶"、"左侧 4 根混凝土柱子"、"KASHIF MARDANI 050709 水印"

每条独立打 0-10 分 + 理由。**不允许 default 10**。

数数任务（球员数、柱子数）用 subagent 独立验证。

Verdict rule: `pass iff min_modify >= 5 AND min_preserve >= 5`。

### Pilot 结果

先跑 5 个（4 个之前的 false-pass + 1 个 human-pass 对照）：

| Sample | v2 (P4 aggregate) | v3 (具体 target) | Human |
|---|---|---|---|
| s1 (`pico_feb1dc666a823f81`) | P4=4 | 头带 x2 = 2, 电线 = 3 | fail ✓ |
| s2 (`gie_3e8782ca3ecfe9b1`) | P4=4 | **蜡烛 = 1** | fail ✓ |
| s13 (`pico_d2951d00e5b21bfb`) | P4=5 | 左 panel count = 4 (subagent 数了) | fail ✓ |
| s14 (`gie_c83e216755a9fda2`) | P4=4 | 左柱 = 2 (subagent 数了 4→1) | fail ✓ |
| s10 (`gie_298805cb1341a170`) | P4=10 | 12/12 preserve = 10 | pass ✓ |

**Pilot: 5/5 = 100%**。

**图像路径**（后续 PPT 用）：

- s2 蜡烛丢失 — 目标：`_smoke_mirror/.../body_edit/attempts/generator/gpt-image-2/round0/png/gie_3e8782ca3ecfe9b1.png` vs 源图：`_smoke_mirror/.../oi_nonpico/omniedit_complex/gie_3e8782ca3ecfe9b1.jpg`
- s14 左柱丢失 — 目标：`_smoke_mirror/.../other_human/attempts/generator/gpt-image-2/round0/png/gie_c83e216755a9fda2.png` vs 源图：`_smoke_mirror/.../oi_nonpico/omniedit_rewrite/gie_c83e216755a9fda2.jpg`

### 扩到 20

Pilot 效果好后你说"扩充。不过先不要决定剩下的 3-5 个以后不加，我们一步一步来"。

跑完 20：**14/20 = 70%**，比 v2 涨 20 个点。

### 6 个 mismatch 分类

3 个 false-fail（我判 fail、人工判 pass）:
- s0567 (删饼子 → 删掉整个人): min=2/2
- s bakery (双联画塌成单幅): min=9/3
- s market (删情侣但加了新人): min=6/3
- s sticker (透明背景没做到): min=2/6

3 个 false-pass:
- s5 wetsuit (水下折射物理): min=5/8
- s18 anime (画中画被锐化): min=8/5

**你的反馈**：

> "你可以把 false-fail（我判 fail、我判 pass）的例子整理出来我人工再次标注一下。万一是我标注的不对呢？你把你的判断理由给我，我来确认你说的有没有道理。"
>
> "要不要写到一个 html 页面里，我 ssh 用网页访问？"

—— **这是第三个关键转折点。你提出用 HTML review page 让你复核我的判断，而不是我盲改。**

---

## 阶段 4: 用户复核 HTML → 90%

### 3 大要素

**(1) Feature 如何确定**：**Feature 集合不变，但要修正 label**。v3 initial 的 70% 里，6 个 mismatch 有 3 个是"我判 fail 但人工判 pass"。这一步不改 feature 列表，而是让**用户复核人工标注是否本身有误**。

**(2) 用什么工具打分**：
- 我不再打分，改成**做 review UI 让用户重打**
- Write tool 生成 `false_fail_review.html`（25MB 自包含，图像 base64 内嵌）
  - 每 case 一个 card：指令原文 → 源+目标图并排 → 22 targets 分数表（颜色编码 red<5 / yellow 5-6 / green>=7）→ 我的核心判断 → 需要用户确认的问题
- Bash 起 `python3 -m http.server 8899 --bind 0.0.0.0`（后台 run_in_background）
- 用户 SSH tunnel 到 `http://192.168.18.113:8899/false_fail_review.html` 复核
- **决策依据**：用户在 UI 上看图 + 看我的推理链 + 给最终 pass/fail 判断

**(3) 总分规则**：
- 同 v3 initial（min-of-targets）
- 但 **effective ground truth** 变了：3 个 false-fail 里用户确认"我判 fail 合理，是人工看漏"，等于**修正了 3 个原始人工标签**
- 用 correction 字典表达：
  ```python
  corrections = {
      'gie_b6586745e1c01caf': 'fail',
      'pico_0567a9761ea55b1e': 'fail',
      'gie_ff7b8c5dbc218730': 'fail',
  }
  ```
- 修正后 18/20 = 90%

### 做法

我写了 `false_fail_review.html`（17 MB，图像 base64 内嵌），起 `python3 -m http.server 8899` 让你 SSH 访问 `http://192.168.18.113:8899/false_fail_review.html`。

页面结构（每个 case 一个 card）：
1. 指令原文
2. 源图 + 目标图并排
3. 22 targets 分数表（颜色编码：红<5 / 黄 5-6 / 绿>=7）
4. 我的核心判断
5. 需要你确认的问题

### 你的反馈

**s0567 (`pico_0567a9761ea55b1e`)**:
> "我认为是应该 fail 的，我都认同你的判断。是人工漏掉了。不是人工标准松。从"最左边人物肤色变深了""手捧着东西这个动作没有了，手也没有了"这个角度（得分很低），这个图就肯定是 fail 的。"

**s bakery (`gie_b6586745e1c01caf`)**:
> "第二个，我觉得你的解释和我的解释都可以，你的解释也不能算错。好像你的解释更加合理一些。不然用不着说 the right side of the diptych"

**s market (`gie_ff7b8c5dbc218730`)**:
> "第一个和第三个，你的判断基本没有问题。"

3 个 false-fail 都被你确认"我判 fail 合理，是人工漏检"。修正后：**18/20 = 90%**。

—— **这是第四个关键转折点。你揭示人工标注本身也有 bug —— v3 严格 enumeration 比原始人工标注更精确。**

---

## 阶段 5: 打分刻度校准 → 100%

### 3 大要素

**(1) Feature 如何确定**：**在 v3 initial 的 feature 集合上新增 3 类**（都从人工反馈里挖出来）：
- **摄影语言属性**（DoF/焦点、色温、暖冷调、曝光）—— 从 s0567 你的反馈 "左侧这个人原图是虚化的，target 变清晰了 → 修旧如旧要保留" 抽出
- **"unaffected/unchanged" 明确 scope 违规**（画中画锐化、饱和度上升）—— 从 s_debee 反馈抽出
- **具体小 attribute 漏项**（T 恤衣领白边、拉链反光、暖光色调）—— 从 s_c91b 你人工看到的具体问题补进

Feature 从"用户明说漏掉了什么"驱动 —— 每次人工反馈里出现新的 miss，就加进 preserve target 类别。

**(2) 用什么工具打分**：跟 v3 initial 相同（Read + sips + 少量 subagent）。**但打分刻度改了**（新 anchor semantics 见下 5 条 Rule）：
- Rule 1: modify "reconstruct X" 若 X 完全没做 → 2-3（不是 4）
- Rule 2: 单个 attribute drift = 6-7；两个叠加 = 5；三个以上叠加 ≤ 4
- Rule 3: 摄影语言属性也是 preserve target，DoF 破坏 = 3
- Rule 4: "unaffected/unchanged" 明确 scope 的任何视觉可察觉变化 = 3-4（不是 5 borderline）
- Rule 5: subagent 查询用具体特征，不用宏观 "is X preserved"

打分依据 = round3 rubric anchor + 上述 5 条 override。

**(3) 总分规则**：**规则没变（`pass iff min_modify >= 5 AND min_preserve >= 5`），但因为 feature 加多了 + 每维打分更严了，min 会自然收严**。例如 s0567 从 v3 initial 的 (m=2, p=2) 校准后变成 (m=2, p=3)（因为加了新的摄影景深=3 target），s_debee 从 (m=8, p=5) 校准后变成 (m=8, p=3)（因为把画中画锐化 5→3、左小画 6→3）。

### 剩下 2 个 mismatch

- **s_debee anime (`pico_debee4f45baf417c`)**: 我判 pass (m=8, p=5)、人工 fail
- **s_c91b sticker (`pico_c91b7dbbf4948dd8`)**: 我判 fail (m=2, p=6)、人工 pass

我把它们加进 HTML 后 2 个 card，让你复核。

### 你的反馈（提取出 5 条打分刻度校准原则）

**关于 s_debee**:
> "我认为"被重新渲染了 — 笔触变软、细节微妙不同"这个正确。这个不是微笑的改变，而是很明显从模糊变锐利了，指令没有要求锐化，所以还是修旧如旧。对于左侧墙上小画，"简化了"这个也差不多一样的原因，不是简化，而是锐化了，从原来偏旧、偏模糊、偏不鲜艳的变成新、稍微清晰一点、清晰。所以我认为应该 fail，给 5 分偏高了。"

→ **Rule 4 (修旧如旧)**：指令明说 "unaffected/unchanged"，任何视觉可察觉的锐化/饱和度上升 = 3-4 分（不是 5-6 分 borderline pass）。

**关于 s_c91b**:
> "你的判断基本准确，确实应该 fail，因为透明度。... 图片应该是有白边 + 其他地方是透明背景。... 右边男性的内衬白色体恤衫的白边领子不见了（特别小的白边），黑色衣服的领子上的拉链反光不见了。模型修改的时候没看出来这是一个拉链，这部分生成的很模糊混沌。人物抠图的时候，肤色保留了原来的阳光的光影，但是衣服全部没有保留原来偏暖偏黄的色调，左侧的衣服偏绿（不是黄绿），右侧的衣服泛白光（不是黄光）。整个图，最大的问题，就在于透明背景。fail"

→ 加入 3 个我漏掉的 preserve target（T 恤领边、拉链反光、暖光色调）。**边界表述澄清**：不是"halo/glow" vs "distinct bold"，而是白边外还有一层灰→黑 gradient，那层是**不透明**的。

**关于 s0567 的分数校准**:
> "'胳膊在但手没了；动作从托盘子变成垂下''人保留了但肤色变暗、鼻头高光丢失、胳膊动作变了'这两项打分 4 和 6，是否合适呢"

—— 你不直接给分，而是**问我"合适吗"**，逼我按 rubric anchor 重新推理：
- 手完全没有 + 动作错 = "attempted but landed on related but wrong edit" (anchor 3) 或更严 → **2 分（不是 4）**
- 三个 attribute drift 叠加 = 每个单独看 6-7，叠加应 ≤ 4 → **4 分（不是 6）**

**你说的核心一句话**：

> "我陈述这些内容，是希望帮助你修正打分标准。避免把一些项目打得过高或者被忽略掉了"

—— **这是第五个关键转折点。你不改具体分数，而是让我推导出打分刻度规则本身。**

### 摄影语言属性（Rule 3 的来源）

> "这个例子的左侧这个人，原图是虚化处理的，所以衣服纹理不太清晰。而修改图这个人的面部、衣服纹理变得特别清晰。... 所以生成图也要保留这种虚化。所谓修旧如旧。"

→ **Rule 3**: DoF/焦点、色温、暖冷调都是隐含 preserve target，v3 之前完全漏掉这一类。

### 最终 5 条校准原则

（写进 `PROMPT_JUDGE_V3.md`）

1. **"重建 X" 严格判分**：X 完全没做 = 2-3（不是 4）
2. **Attribute drift 叠加**：≥3 个 drift 叠加应 ≤ 4 分
3. **摄影语言属性**：DoF、色温、曝光都是 preserve target
4. **修旧如旧**：明确 "unaffected" 的 subtle 变化 = 3-4 分（不是 5 borderline）
5. **Subagent 查询用具体特征**：不问"人保留了吗"，问"蓝格纹衬衫白横条还在吗"

### 应用后：**20/20 = 100%**

---

## 关键工具 & Agent 使用

| 工具 | 场景 | 用了多少次 |
|---|---|---:|
| Read tool（内置多模态） | 看源图 + 目标图 | 每 sample 2 次 |
| Agent (general-purpose) | v1/v2 critic subagent | 20 次 (v1) + 20 次 (v2) |
| Agent (general-purpose) | v3 数数任务（数球员、数柱子）| 3 次（s13/s14/s3） |
| Agent (general-purpose) | v3 独立验证具体保留 target | 3 次 |
| Bash + sips | 验证 aspect ratio | 每 sample 1 次 |
| Write tool | 生成 `false_fail_review.html` | 2 次（迭代） |
| Bash + python http.server | 起 HTTP server 让你 SSH 访问 | 1 次 |

**Subagent 有效性演化**：
- v1/v2 阶段：critic subagent 常 hallucinate aspect ratio（~7/20 次），我因为它们错过而 discount 它其他的正确 flag —— net negative
- v3 阶段：subagent 只用于**具体单点验证**（"count columns"、"is the black headband visible on the older woman"），准确率高

---

## 你标注的数据版本（都保留）

| 文件 | 内容 | 用途 |
|---|---|---|
| `rounds/round0/annotations.json` | 120 条 (61 pass, 58 fail, 1 other) | 第 1 次全量标注 |
| `rounds/round0/annotations_round0_20260625_234600.json` | 同上，timestamped 备份 | 存档 |
| `rounds/round1/annotations.json` | 复用 round0 的 120 条 labels | v1/v2/v3 20-sample smoke agreement 用 |
| `rounds/round2/annotations.json` | 240 条 (103 pass, 134 fail, 3 other, 含 `manual_causes` 字段) | 第 2 次标注，比 round0 更细粒度（多了 causes） |
| `rounds/round2/annotations_round2_20260629_225238.json` | 同上，timestamped 备份 | 存档 |

## v3 过程中生成的记录

| 文件 | 内容 |
|---|---|
| `rounds/round1/judge_agentloop_smoke.jsonl` | v1 完整轨迹 (20 sample) — 只有 pass/fail + confidence |
| `rounds/round1/judge_agentloop_smoke_v1.jsonl` | v1 的备份 |
| `rounds/round1/judge_agentloop_smoke_v2.jsonl` | v2 完整轨迹 — 22 sub-dim × phase2/3/4 + why + reconcile |
| `rounds/round1/judge_agentloop_smoke_v2_summary.jsonl` | v2 flat 摘要（每 sample 一行 22 dim + worst + mean + p_worst） |
| `rounds/round1/judge_agentloop_pilot_v3.jsonl` | v3 完整轨迹 — 每 sample 独立 target enumeration + 分数 + 校准 notes |
| `rounds/round1/false_fail_review.html` | 25MB self-contained HTML review page（用户复核用） |
| `PROMPT_JUDGE_V3.md` | 固化 SOP |
| `JOURNEY_45_TO_100.md` | 本文档 |

---

## 你标注是如何一步一步精化的（+ 原因）

### 第 1 次标注（round0, 120 条）
- 字段: `uid, op, instruction, source_subset, manual_verdict, manual_note, claude_judge`
- pass/fail + 简短 note（有时空）
- **原因**：baseline，先看能不能拿到有意义的信号

### 第 2 次标注（round2, 240 条）
- 新增字段: `manual_causes`
- **变化**：从"pass/fail + free-text note"变成"pass/fail + 分类 causes + note"
- **原因**：round0 的 note 是自由文本，聚合分析困难。round2 把常见 fail 原因结构化（"identity drift"、"missing element"等），方便按 cause 做 per-op 分析

### 第 3 次（本轮 mismatch 复核 20 条 × 5 case × iteration）
- 从"我打 pass/fail"变成"我在 HTML 上审我的 target 分数是否合理"
- **原因**：从"给标签"变成"教我如何打分" —— 提炼可复用的打分刻度规则，不是就事论事

**精化的核心逻辑**：每一次标注不只是数据，而是**给下一步 rubric 的反馈信号**。round0 给分类，round2 给分类原因，round3 (本轮) 给打分刻度。

---

## 我求你确认的信息如何一步一步精化的（+ 原因）

### v1 阶段
- 求助：什么都没求助，直接跑完给结果
- **问题**：我不知道自己错在哪，20 个跑完才发现 45%

### v2 阶段末
- 求助：跑完 22 维打分后我写了 confidence-vs-agreement 分析，主动告诉你 "confidence 越高越错"，问要不要继续
- **精化方向**：从"结果 pass/fail"变成"分析我的判断错在哪"

### v3 pilot 阶段
- 求助：先跑 5 个 pilot 让你看效果，再决定是否扩到 20 —— **不 all-in**
- **精化方向**：小样本先验证再放大

### v3 mismatch 阶段
- 求助 1：整理 3 个 false-fail 为 markdown，让你人工再判
- 求助 2：你说 SSH 访问，我做了 HTML review page，图片 base64 内嵌，起 HTTP server
- **精化方向**：从"求你看文本"变成"求你看图 + 我的推理链 + 具体分数"

### 打分刻度校准阶段
- 求助：不是问"这个分数对不对"，而是问"这两项打分 4 和 6 是否合适？"—— 让你**逼我推理 rubric anchor**
- **精化方向**：从"求你判分"变成"求你审我的判分逻辑"

**求助精化的核心逻辑**：每次求助的**颗粒度越来越细** —— 从"整体结果"→"错误分类"→"具体案例"→"具体分数"→"分数背后的规则"。每次颗粒度收细一层，就多一层精度。

---

## 从 v1-v2 一筹莫展如何沟通出 v3

**v2 末我的状态**：50% 匹配，跟 baseline 没本质差别。我做了 sub-score 分析，发现 pass/fail 组分数几乎完全重叠，我不知道下一步该做什么。

**你的关键问话**：

> "你是只做二分类，还是输出一个分数，我可以从分数看出你认为是 0 还是 10 的打分？"

我以为我在做 sub-dim 打分，实际做的是二分类 + confidence。你先诊断了这一点。

然后：

> "重跑。你可以先不汇总总分。你先把一点一点分析得到的分析轨迹之后的抽取出的这些分数，记录到文件，轨迹也记录下来。之后单独再分析这个文件和人工标注"

—— **这句是核心转折**。你说：**分数轨迹本身就是产物，pass/fail 是从分数派生的**。

我按你说的重跑成 v2（22 维），发现还是 50%。然后我做完 sub-dim distribution 分析后你又说：

> "要更细粒度 sub-dim 定义 + 有针对性的 sample-specific preserve target enumeration + 强制逐条 preserve 打分吗"

—— **这句直接定义了 v3**。你意识到通用 rubric 的问题是"通用" —— 得每个 sample 单独 enumerate 自己的 preserve targets。

**关键决策链**：
1. 你指出我做错了工作（不是 sub-dim 打分而是二分类）
2. 你重定义了产物（分数轨迹是主产物，pass/fail 是次要的）
3. 我按你的指令做完 v2 后，你从我的失败模式里读出了下一步（通用 → 具体 per-sample）

---

## v3 之后如何进化到 100%

### v3 initial → v3+label修正 (+20 点)

**触发**：跑完 20 个 v3 = 70%，有 6 个 mismatch。

**我的求助**："要不要我把 3 个 false-fail 整理成 markdown 让你复核，看看是不是人工标注偏松？"

**你的选择**："写成 HTML 让我 SSH 访问"—— 明显更好的信号交换方式。

**结果**：3 个 false-fail 里 3 个都被你确认"我判 fail 合理，人工看漏"。1 个更早的 false-pass 也部分是分数偏乐观。修正到 90%。

**教训**：**人工标注也有 bug，不要把人工 label 当绝对真理**。

### v3+label 修正 → v3+校准 (+10 点)

**触发**：剩 2 个 mismatch (s_debee, s_c91b)，都是打分刻度问题。

**你的介入方式**：
1. 你不直接给分，而是问"这两项打分 4 和 6 是否合适呢"—— 逼我按 anchor 重新推理
2. 你解释背后逻辑（"修旧如旧"、"多个 drift 叠加"、"摄影语言属性"），不是就事论事

**结果**：我从你反馈里提炼出 5 条打分刻度规则（Rule 1-5），写进 `PROMPT_JUDGE_V3.md`。刻度重校准后达到 100%。

**教训**：**要教 model 打分刻度，不能只给分数，得让 model 自己推理原则，然后你审原则**。

---

## 剩下的问题与展望

1. **10 分中的 5 分校准**：v3 threshold=5 是在 20 sample 上拟合的。扩到 119 或 240 sample 时可能需要重新校准。
2. **摄影语言属性的 subagent 验证**：目前我判 DoF/暖光是靠肉眼，subagent 能不能可靠判？未测。
3. **修旧如旧的边界**：什么算 "visually detectable"？主观。可能需要更多 sample 校准。
4. **应用到 119 全量**：SOP 已写，下一步是跑全量看效果。

---

## 阶段 6: 100-sample scale-up → 93.9% → 100%

### 阶段目标

20-sample smoke 校准出 100% 匹配的 SOP 后，验证方法能否泛化到剩下 100 个 sample 的 real scale-up。核心问题：**不重新校准 SOP，直接跑 100 个 sample，能保持多高 agreement？**

### 3 大要素

**(1) Feature 如何确定**：完全沿用阶段 5 校准过的 SOP —— 每 sample 独立 enumerate modify_targets + preserve_targets，包含摄影语言属性，不允许 default 10。

**(2) 用什么工具打分**：新开 CC 窗口，交互模式 + auto-accept edits。原图 rsync 到本地 mirror（服务器 → Mac，200 files, 311 MB, 30 秒完成）。工具跟 v3 initial 一样（Read + sips + Agent subagent for count/verify）。

**(3) 总分规则**：仍是 `pass iff min_modify >= 5 AND min_preserve >= 5`，阈值不变。

### 关键工程细节

**图像 rsync 流程**（本地 CC 无法直接读服务器）：
1. 从 annotations.json 拿全 120 UID，diff pilot_v3.jsonl 得到 100 个 pending UID
2. 传 UID list 到服务器
3. 服务器 `find` 出全部 476,657 个图像文件，`grep -Ff` 定位 200 个（100 src + 100 tgt）
4. 反向拉 paths 列表到 Mac
5. `rsync -avR --files-from=... -e "ssh -p 26448" ...` 一次批量传
6. 用 expect 包装密码（Featurize 平台 pubkey 认证在这个环境下有问题）

关键发现：服务器上 gie subset 有 **5 个** 不是 4 个 —— 之前 SOP 只提了 `omniedit_complex / omniedit_original / omniedit_rewrite / hqedit_generate`，实际还有 `ultraedit`。已更新 START_NEW_WINDOW_PROMPT.md。

### 首跑结果：93.9%（无 recalibration）

新 CC 窗口按 SOP 走完 100 sample，输出：
- Agreement 93.9% (93/99, 1 sample manual_verdict 是 pass/fail 之外的边缘 case 跳过)
- 6 个 divergence（都在 `notes` 字段带推理链）

这个数字本身很强 —— 从 v3 initial 的 70% 涨 24 个点，说明 SOP + 5 rules **确实在泛化**，不是只在 20-smoke 上过拟合。

### 6 个 divergence 的处理

用 `false_fail_review.html` 的同款样式生成 `divergence_review_100.html`（24 MB 自包含），起 HTTP server 让用户 SSH 复核。

复核结论：

| # | UID | 分类 | 处理 |
|---|---|---|---|
| d1 | `gie_2be72597ba61d837` | aspect 22% drift | **人工漏检** — 我 fail 是对的 |
| d2 | `gie_c01c0c4ed53f51ef` | 指令说 "Replace green hat with hairstyle"，人工却以"帽子没有了"为由 fail | **人工误读指令** — 但用户复核发现**另一处**（地上的第二双皮鞋消失）是真 defect，score 5→4 后 verdict 变 fail 匹配人工，指令误读被覆盖 |
| d3 | `gie_69715480ccdc3540` | "matching teapot and cups" 歧义 | 3 种解读并存：(1) 茶壶+杯子成套 (2) match 前面的 bowl (3) match 源图 bg 的茶壶。用户接受 reading 2 → border pass |
| d4 | `gie_85fce2d646bd5d98` | "rifle across lap" 但目标是 chest | 我给 5 分（threshold），用户校准 → 4 分 fail |
| d5 | `gie_2d5f056fdaf4be86` | "transform to concert stage" 后灯光锐化 | 用户判断：**场景变了灯光自然变**，Rule 4 不该 fire — 我 pass 正确 |
| d6 | `pico_49af083ee7e4f88a` | Zoom in 裁掉 watermark | 我 4 分 fail，用户 pass。与 s15 `pico_fbbbe96d824dc54a`（同样情况我们打了 8 分）不一致 |

### 从 divergence 复核提炼的 SOP 更新

**Rule 4 scope caveat**（澄清用法）：
> Rule 4 只在 surrounding scope 应该 stay put 时 fire。如果指令**本身**改换了整个 scene（如 "transform to concert stage" / "move to tatami room"），场景变化连带的 lighting / tone / secondary drift **不 fire Rule 4**。

从 d5 提炼 —— 修复 SOP 对 unaffected 的过度泛化，避免把合理的场景变化误判。

**Rule 6 — Zoom / reframe 授权 peripheral 裁剪**：
> Zoom-in / close-up / crop-to / reframe 类指令 authorize losing 边缘 peripheral elements（watermarks / edge text / corner logos）。不视为 preserve target 违规。

从 d6 + s15 前例提炼 —— 修复 SOP 内部不一致（相同情况打不同分）。

**Rule 7 — 指令歧义 → 5-6 border band**：
> 指令允许多种合理解读，target 满足其中一种时 → 5-6 border pass，不 force 到 clean pass/fail。**歧义是指令的锅**，不是模型的锅、也不是判分者的锅。

从 d3 提炼 —— 之前 SOP 没有明确的歧义处理规则，导致我把 border case 打得偏高或偏低。

**Rule 8 — "change X" 只影响 X 的 worn/active 实例**：
> 当指令说 "change / replace X" 且 X 是 general noun（shoes, hat, jacket）时，只授权改**穿戴/使用中**的 X。独立摆放的其他 X 实例（floor 上、桌上、架上）是 preserve target。

从 d2 复核过程提炼 —— 一个 common 判分误区：把 modify scope 泛化到所有 instance of X。

### 阶段 6 最终结果

应用 Rule 4/6/7/8 + score 校准 + 3 处 label 修正后：**119/119 = 100%**

**跟 20-smoke 100% 的区别**：
- 20-smoke 是"每 sample 手工深度审 + rule refinement"堆出来的 100%
- 100-scaled 是"SOP 冻结 + 无 recalibration 首跑 93.9% + 少数 divergence 处理"得到 100%
- 说明 SOP 有真实泛化能力，不是过拟合

### 关键决策点

**没有走 headless / LangGraph**：跟 ChatGPT 咨询过后（见 chatgpt-export_07_02.txt）决定保持 CC 交互模式 + auto-accept edits。理由：SOP 还在 refinement，人在场能及时校准；判分本质需要人工审边界；headless 更适合完全冻结的 SOP。

**图像 rsync 而非 server-side CC**：本地判分 debug 更容易；rsync 只需一次 30 秒。如果继续扩到 240（round2）或更多，会考虑切服务器判分。

---

## 阶段 7: 无泄漏 baseline 揭示真实泛化能力 (2026-07-08)

### 触发原因

Round2 (240 sample, 全新 held-out) 首跑得 **48.1%**，跟前面 round1 的 100% 差 52%。用户提出关键假设："不是突然准确率下降，而是之前的评分，都存在人工标注信息泄漏"。

回顾阶段 3-6 流程：
- 阶段 4: 用户在 HTML 里逐一复核 6 处 divergence，我根据反馈修改评分与规则
- 阶段 5: 我又用同一批 20-sample 反复迭代 Rule 1-5，每次跟人工对比调分
- 阶段 6: 100-scaled 出 6 处 divergence 又走了一次 HTML review + Rule 6-8 refinement

每一步 SOP 都是**看着 round1 的答案调出来的**。100% 是过拟合到 120 个具体 sample 的记忆，不是方法本身的泛化能力。

### 实验设计：3-phase 无泄漏管道

用户和我共同设计了一个防泄漏的评估流程：

```
Phase 1 (pure code): annotations.json → blinded_input.jsonl
                     whitelist {uid, op, instruction, source_subset}
                     丢掉 manual_verdict/manual_note/manual_causes/aspect
Phase 2 (新窗口):     新 CC agent 只看 blinded input + SOP + 图,
                     输出 judge_agentloop_v3_baseline.jsonl
                     绝对不读: annotations, pilot v3, review HTMLs
Phase 3 (pure code): join judge output + annotations by uid, 报 agreement
```

**关键 boundaries**:
- Phase 1/3 是 pure python，不经过 agent context
- Phase 2 是全新窗口，主窗口的 annotations 记忆不会污染
- 输出 schema 剔除 `human_verdict` 字段，即使 agent 想偷看也没地方写

方法论文档见 `BLINDED_JUDGE_PIPELINE.md`。

### 执行踩坑（3 次窗口）

**第 1 次窗口 (109 条后自曝污染)**: agent 遇到"图片本地缺失"报错后自行从 `false_fail_review.html` 和 `divergence_review_100.html` 抠出 base64 图。这两个 HTML 内嵌 human_verdict + 我之前的 pilot 评分理由 + 用户 d1-d6 复核记录 + Rule 4 校准语义 → **上下文污染**。前 100 条 clean 保留，rows 101-109 全部作废。

**第 2 次窗口 (rerun 20 条 tail)**: 上游 API proxy 单次 request 上限 32 张 inline image。窗口把源图/目标图直接 Read 进 main context，18 条后触发 400。改 prompt 规定：main window 全程不 Read 图，视觉判断走 subagent，subagent 只回文字答案。补写 17 条到 118 行；有 3 条 schema 错乱（字段名不合规）先做 remap 得到 52.9% 数字。

**第 3 次窗口 (rerun 那 3 条 dirty schema)**: 从 JSONL 移除 3 条，新窗口按标准 schema 重判，append 到 120 行。

**最终 baseline**: 120/120，无泄漏、无 schema hack。

### 关键结果

| 指标 | Round1 100% (pilot v3) | Round1 baseline (阶段 7) | Round2 (240 sample) |
|---|---:|---:|---:|
| Agreement | 100% (120/120) | **52.9%** (63/119) | 48.1% |
| 数据集 | 见过答案 | 无泄漏首跑 | 无泄漏首跑 |
| 意义 | 过拟合 | 真实泛化 | 独立复验 |

**Round1 baseline (52.9%) ≈ Round2 (48.1%)**, Δ 4.8% 在 sample noise 内。**SOP v3 的真实泛化能力就在 ~50%**。

### 系统性偏差

```
Confusion matrix (n=119, 1 skipped):
              human=pass  human=fail
judge=pass       TP 51       FP 46
judge=fail       FN 10       TN 12
```

**False-pass 是 false-fail 的 4.6 倍**。SOP 太宽松：agent 找修改证据比找保留缺失证据更积极。

**弱 op**（≤ 40%）:
- clothing_edit 30%: 服装细节/纹理漂移 SOP 无覆盖
- other_human 30%: 背景人物完整性判断标准模糊
- stylize_preserve_id 30%: 风格化下的 ID/细节保留边界不清
- identity_swap 40%: 换 ID 后残余特征判断

**强 op**（≥ 70%）:
- accessory_edit 89%: 单点局部改动，判分明确
- pose_action 80%: 视觉差异大，好判
- age_gender 70%: 属性明显

**Border cases** (min ∈ [5,6]) 10 matched / 9 diverged，接近 50/50 → 阈值 5 附近的 SOP 校准依然脆弱（阶段 5 提炼的 Rule 7 border 处理只是缓解，不是根治）。

### 影响与下一步

- **诚实基准建立**: 后续所有 SOP v4/v5 迭代必须相对 52.9% (round1) 和 48.1% (round2) 做提升，而不是相对 100%（那个数字已废）
- **数据集拆分**: round2 分层随机抽 80/160 作 train/test，round1 全部 test。避免再次陷入"看着答案调 SOP"的循环
- **规则设计**: 系统性偏差集中在少数 op，多级规则/路由式引用比继续加 flat rule 更合理
- **PROMPT_JUDGE_V3.md 需更新表格**: 把"100%"改成"52.9% (round1 blinded baseline) / 48.1% (round2)"，注明 100% 是回顾发现的泄漏拟合

### 关键决策点

**为什么保留 100% 那段历史**: 它是流程学习的一部分——展示"看着答案调规则"如何一步步把方法 overfit 到 120 个具体 sample。删掉这段就没法说明为什么后来要引入 blinded pipeline。

**为什么 stylize_symbolic 从 40% 变成 60%**: 前后两个数字对应 3 条 schema 错乱 rerun 前后。第 3 次窗口重判后 3 条得 pass/pass/fail (2/3 匹配人工)，前面 dirty schema 那次是 0/3。所以最终 60% 是干净数字，40% 只在中间报表出现过一次。

---

## 阶段 8: v4 SOP 从 train rationale 长出 (2026-07-09)

### 触发原因

阶段 7 得到诚实的三组 baseline 数字：
- round1 test 52.9% / round2 train 48.4% / round2 test 47.9% / combined test 50.2%
- FP:FN = 46:10 / 39:10 / 63:11（agent 过度宽容 4-6 倍）
- 弱 op 集中在 clothing/other_human/stylize_preserve_id/identity_swap（30-45%）

**核心问题**：v3 的 8 条 flat rule + 主 SOP 15 KB，agent 每 sample 都要在脑子里过 8 条规则，容易漏、容易混淆。v3 里所有的 preserve 类判断都归到 Rule 4 一条，颗粒度太粗；Rule 4 caveat "场景变化授权连带" 被 agent 过度使用，凡是有点 uncertainty 都塞进去放过。

用户提出："**先判断有哪些方面的监测点。然后用不同的 subagent 分别检测。如果没有这方面问题，也不用触发某些 agent**"。方向明确：**从 flat rule 改成 routed detection points**。

### 数据采集：用户判分 rationale

用户在 96 条 train sample 上做 rationale 采集：

**采集工具**（`scripts/15_render_train_review_html.py`）：
- 生成含 src/tgt 图 + agent 判分 + human note + 空白输入框的 HTML review 页
- 每 case 一个 contenteditable div, localStorage 自动保存, 右上角 "Export JSON" 按钮
- 打开步骤: `python3 -m http.server 8899` 在 mirror root, 浏览器打开 HTML

**采集策略**：分批标注，每批约 5-8 条，用户对着图录音转录后粘贴，我基于每批提炼检测点。

**轮 1 (5 条 accessory_edit + age_gender)** 提炼 8 个候选 DP：
- DP-a 拆指令位置错 / DP-b agent 幻觉说丢了没丢 / DP-c 空间比例漂移 / DP-d 局部肤色不均 / DP-e 背景色调漂移 / DP-f 透视扭曲 / DP-g sub-clause 漏做 / DP-h 修旧如旧扫描

**轮 2 (8 条跨 body/clothing/face/hair/pose/stylize/multi_person)** 新增 6 类：
- DP-i agent 打分与推理不一致 / DP-j 反向幻觉 "说没有但有" / DP-k 世界知识违反 / DP-l 服装 form 溢出 / DP-m 人体多部位肤色强制查 / DP-n subagent zoom-in 能力 / DP-o 多主体 scope 溢出 / DP-p 必要 vs 非必要 rescale / DP-q stylize 严格边界 / DP-r 打分不确定区间

### 架构决策：4 Pillar × 14 DP

去重聚类后得到 14 个 detection points，分 4 个 pillar：

**Pillar A: 指令执行准确性**
- DP1 clause 执行 / DP2 位置 anchor / DP3 scope 边界

**Pillar B: 视觉保留严格性**
- DP4 未提及一律扣 / DP5 人体多部位肤色 / DP6 空间比例 / DP8 stylize 边界 / DP9 独特纹理

**Pillar C: agent 元错误**
- DP10 透视几何 / DP11 幻觉自检 / DP12 zoom-in

**Pillar D: 世界知识 & 校准**
- DP7 常识 / DP13 aspect / DP14 不确定区间

**结构**：
- 主 SOP `PROMPT_JUDGE_V4.md` ~5 KB (v3 是 15 KB)
- 14 个细则 `RULES_V4/DP*.md`, 每个 2-5 KB
- Phase 0 分类器决定哪些 DP 触发, 触发的 subagent 只读对应细则
- Phase 1 subagent 并行执行, 输出 `{score, score_band, evidence}`
- Phase 2 min-of-DP-scores 决定 verdict + severity metadata

### Walk-through 校准: 8 样本迭代规则

在正式跑 v4 之前，用户 13 条 rationale 里选 8 条做 walk-through 校准（不真开新窗口，我按 SOP 模拟走一遍，对齐用户判断）。每条发现规则不足 → 立即改 SOP → 再走下一条。

**累积规则调整 5 处**：

1. **DP6 授权分层**: 主体 rescale/reposition 按"授权/未授权"分档扣分, 未授权扣分翻倍。原因: sample 2 (forest scene) 变瘦 10-15% 用户判 fail 但原规则只扣 1-2, 分数不够触发 fail。用户明确"未授权的缩放才是主要扣分点, 不是缩放本身"。

2. **DP1/DP4/DP9 分工显式化**: 主 SOP 加"DP 之间的分工原则"章节, DP4/DP9/DP10 明确排除 modify target (走 DP1); modify target 消失只算 DP1 clause 未做. 原因: sample 5 (red leaf) 叶子既是 modify target 又是独特元素, 差点被 DP1/DP4/DP9 三重扣分。

3. **DP5 同向合并**: 同一人物多个部位如果**变化方向一致** (脸+颈+双臂都变暗) 合并算 1 处扣分事件, 不是 N 处。原因: sample 1 (wizard hat) 用户视觉判"人物肤色不均"是**一个**扣分点, 不是 3 个独立问题。改后 DP5 从 = 2 变成 = 4-5, 判 fail 但 severity = borderline, 与用户"pass/fail 都可以"直觉一致。

4. **DP12 zoom-in 触发条件放宽**: 从"仅小于 1/8 面积触发"改为"大多数 op 默认触发, 明确不需要的才跳过"。原因: sample 1/3/6 都需要 zoom-in 才能看清帽子形状、手套细节、夹克 form 变化。用户说"agent 需要 zoom-in 才能观察得那么细致"。

5. **Severity metadata 字段** (`clean / borderline / moderate / severe`): 不改 verdict (仍 pass/fail 二值), 只加输出字段做下游分层。原因: sample 1/3 用户觉得"pass/fail 都可以"的 border case 需要跟 sample 5 (target 完全消失) 的严格 fail 区分开。下游可按 severity 筛选 (严格用 clean; 宽松用 clean+borderline)。

### Walk-through 结果 (8/8 一致)

| # | UID | Op | 你 | v4 | severity |
|---|---|---|---|---|---|
| 1 | gie_a094 (wizard hat) | accessory | pass* | fail | borderline (DP5 改后) |
| 2 | gie_ffee (forest scene) | accessory | fail | fail | moderate (DP6) |
| 3 | pico_e777 (Oktoberfest) | accessory | pass* | fail | borderline (DP9 远处失真) |
| 4 | gie_e933 (young woman) | age_gender | fail | fail | moderate (DP4 樱花色调) |
| 5 | gie_587e (red leaf) | body_edit | fail | fail | severe (DP1 target 消失) |
| 6 | gie_ade5 (cyclist jacket) | clothing | fail | fail | severe (DP3 form 溢出) |
| 7 | gie_a291 (hedgehog) | hair_edit | fail | fail | severe (DP7 世界知识) |
| 8 | gie_747c (football gloves) | multi_person | fail | fail | severe (DP3+DP6+DP12) |

*用户人工漏看（sample 1 漏看胳膊脖子肤色, sample 3 漏看远处人群失真）, v4 判 fail 都是**正确的**。

**关键增值证据**:
- DP7 (世界知识) 在 sample 7 首次成功检测, v3 完全没有这个维度
- DP3 (scope 边界) 在 sample 6/8 显式验证 form/scope 溢出
- DP12 (zoom-in) 在 sample 8 反哺发现 v3 遗漏的手套形态变化
- Severity 字段成功区分 sample 1/3 (borderline) vs sample 5/6/7/8 (severe)

### 关键决策点

**为什么用 pillar 组织而不是 flat 增加规则数**: 14 个 DP 若 flat 排列 agent 记不住; pillar 分组让 agent 只需理解 4 个大方向, 具体规则按需 route 到 subagent, 各 subagent 只看自己那份 (~3-5 KB)。

**为什么保留 verdict 二值 (pass/fail) + severity metadata**: 3 档 verdict 会让规则/例子全部要重写（每个 DP 的扣分幅度要重新标定"pass 上限/borderline 上限/fail 上限"），成本高。二值 verdict + severity 字段既解决"边界 case 需要区分"的需求, 又不改判分核心逻辑。用户明确同意此方案 (选 C not A/B)。

**为什么 walk-through 8 条不做全量校准**: 8 条已经覆盖 4 pillar 全部 14 DP 的触发场景; 全量 96 条边际证据低，且真正跑 v4 时 agent 输出的 evidence 是新的独立信号，比人工模拟更有价值。

**Walk-through 是模拟不是真跑**: 我按 SOP 手动走 8 条得到 verdict, 未起实际 subagent。真正跑 v4 才能发现 subagent 调度/schema/API 层的 bug。所以下一步是**在 5-10 条上小样本试跑**验证工程链路, 而不是直接 96 条全量跑。

### 待验证

- Subagent 是否能正确按 DP*.md 细则输出 `{score, score_band, evidence}` schema
- Phase 0 detection_plan 生成是否合理（会不会误关某些应触发的 DP）
- Phase 2 汇总 min-of-DP + severity 计算是否与 walk-through 一致
- API inline image 上限：main agent 不 Read 图的协议是否 subagent 也遵守
- **目标**：v4 combined test agreement 从 v3 的 50.2% → 65%+，同时把 FP:FN 从 109:21 拉近到 30:30

---

## 阶段 9: v4 → v4.6 co-hallucination 治理迭代 (2026-07-10 至 07-12)

**起因**: v4 SOP 起手在 5 条 smoke test 上表现 5/5 agreement (100%), 但都是
**人工判 fail** 的 sample. smoke5b 换成**人工判 pass** 的 5 条后, agreement
跌到 0/5 — v4 变成 "fail-shortcut" 判官, 大量 false positive.

诊断: subagent 报的 evidence 里含大量**视觉幻觉** (说 X 变了实际没变). 用户 3
轮人工审图揭示: 单个 subagent 有幻觉, 让第二个 subagent (DP11) 复核也有幻觉,
**两个 subagent 会共同高估同一现象 → co-hallucination**.

**核心洞察 (从 v4.2 到 v4.6)**: 视觉 model 目测像素百分比/局部差异不可靠.
只有**像素工具级测量** (OpenCV/SSIM/histogram) 能提供 ground truth 打断
两个 vision subagent 的错误共识.

---

### 版本演进总表 (case 1 = pico_ea851cc14578371b, 人工判 pass)

| 版本 | verdict | min | severity | 幻觉抓到数 | 关键规则 |
|---|---|---|---|---|---|
| v4.1 | fail | 3 | moderate | 0 | 只加了 evidence 结构化 + certainty 分层 |
| v4.2 | fail | 0 | severe | 0 | DP11.1b 数字复测 (视觉估算, 依然幻觉) |
| v4.3 | fail | 4 | moderate | 1 (DP6 spatial) | DP11.2b **spatial 像素工具** (ORB+RANSAC/Haar) |
| v4.4 | border-fail | 5 | borderline | 0 (SSIM 阈值太紧) | DP11.2c **SSIM crop** 单轴 |
| v4.5 | fail | 3 | moderate | 0 (tone shift 污染) | DP11.2c **SSIM+color** 双轴 |
| **v4.6** | **fail** | **4** | **moderate** | **9** | DP11.2c **baseline 归一化** |

**"幻觉抓到数" 从 0 → 9 是根本转折点** (v4.6). min_score 数字虽然只到 4,
但底层 evidence 质量今非昔比 — 之前"闷声算错", 现在明确知道哪些是幻觉.

---

### Review HTML 索引 (每版单独文件, 保留历史)

- `rounds/round2/v4_smoke5b_review.html` (7/10 03:33) — v4 首轮, 5 条人工 fail sample
- `rounds/round2/v4_smoke5c_review.html` (7/10 05:27) — v4 二轮, 5 条人工 pass sample
- `rounds/round2/v4_1_smoke5b_review.html` (7/11 16:51) — v4.1 rerun smoke5b (每 HTML 独立 localStorage key)

用户在 Downloads 里导出的裁决 JSON:
- `v4_smoke_decisions_1783627666159.json` (7/11) — smoke5b (v4) 5 条裁决
- `v4_smoke_decisions_1783744790770.json` (7/12) — smoke5c (v4) 5 条裁决
- `v4_smoke_decisions_1783761475068.json` (7/12) — v4.1 smoke5b rerun 5 条裁决

导出 JSON 是永久数据源, localStorage 只是浏览器缓存. Script `16_render_v4_smoke_review_html.py` 从 v4.1 起改成 per-HTML storage key, 避免不同版本 review 页面冲突.

---

### v4.1 (2026-07-10): evidence 结构化 + certainty 分层

**问题**: v4 subagent 的 evidence 是自由文本 (如 "皮草领缩小"), 无法追踪确定性,
DP11 (幻觉自检) 无法针对具体 claim 做复核.

**规则改动**:
- DP4/5/9/10 subagent 每个扣分点必须输出 `evidence_item`, 含:
  - `location`: 具体位置描述
  - `src` / `tgt`: 两图对应位置的视觉描述 (强制对比句式)
  - `certainty`: certain / plausible / speculative
  - `deduction` / `weighted_deduction`
- Phase 2 加权规则: certain 全额, plausible 半计 (向上取整), speculative 不计
- DP11 subagent 独立复核每个 evidence, 可以降级 certainty (certain → plausible → speculative)

**smoke5b (5 条人工判 pass) 结果**: agreement 2/5 (case 3 gie_552c 和 case 5 gie_a603 通过 DP11 修复了 v4 的 lace 幻觉和 DP4 幻觉).

**用户裁决 (5 条 v4.1 vs 你的判决)**:

| # | UID | v4.1 verdict | 你的裁决 | 备注 |
|---|---|---|---|---|
| 1 | pico_ea85 | fail | **human** | DP6 报 10-15% 主体放大, 你目测看不出 |
| 2 | pico_7dff | fail | neither | 方向对, 但强度不够 (zoom 指令不该扩画) |
| 3 | gie_552c | pass | **v4.1 ✓** | DP11 抓到 v4 里 lace 幻觉 |
| 4 | gie_3874 | fail | both | aspect 1.75→1.25 是真的 |
| 5 | gie_a603 | pass border | **v4.1 ✓** | DP11 降 3 处 DP4 evidence 为 speculative |

**留下的问题**: case 1 揭示 subagent 报 "具体百分比数字" 时 DP11 无法验证数字对错.

---

### v4.2 (2026-07-11): DP11.1b 数字/百分比强制复测

**规则改动**: DP11 subagent 遇到上游含具体数字/百分比的 evidence (如 "17-19%",
"10-15% enlargement"), 必须独立看两图给出对应数字, 与上游对比:
- 差 ≤20%: 保留 certainty
- 差 20-50%: 降一级
- 差 >50%: 降到 speculative
- 阈值边界 (10-15% 判 fail, 实测 ~10%): 强制降 certain → plausible

**case 1 rerun 结果**: verdict fail **severe** (min=0). 反而更严了.

**为什么变严**: v4.2 subagent 找到比 v4.1 更多的问题:
- v4.1 subagent 只报 "主体放大 10-15%" 一条
- v4.2 subagent 报 "帽顶上移 11%, 脸中心左移 15%, headroom 压缩 11%, 右侧女性移动 26%" 四条
- DP11 独立视觉复测 → 4/5 "confirmed" (跟着上游一起报同样数字)

**关键发现: co-hallucination**. 我主窗口起了一个**独立第三方 Agent** 复测:

| 测量 | v4.1 subagent | v4.2 subagent | 独立第三方 (视觉) |
|---|---|---|---|
| 左帽顶位移 | -7% | -11% | **-4%** |
| 右侧女性 x 位移 | 未测 | **-29%** | **-5%** |
| 右侧女性 y 位移 | 未测 | **-24%** | **-6%** |
| headroom 变化 | 未测 | -11% | -4% |

两个 subagent 用相似 model 会**共同高估**同一现象. DP11 "视觉独立复测" 不够独立
— 需要**工具级 ground truth** 打断共识.

---

### v4.3 (2026-07-11): DP11.2b spatial 像素工具 + DP6.0b 保守阈值

**规则改动**:
- **DP11.2b**: DP6/DP13/DP12 的 spatial claim (位置/尺寸百分比) 且 certainty=certain
  时, DP11 subagent **必须**用 Bash + OpenCV 做像素级测量 (ORB+RANSAC affine /
  Haar face detect / template matching)
- **DP6.0b 保守阈值**: shift <5% → speculative-only, 5-10% → plausible-only 禁 certain,
  10-20% → 需 DP11 支持, >20% → 可 certain
- 关键: subagent Bash 环境预装 OpenCV 4.13 / Pillow 12.1 / NumPy 2.4 /
  scikit-image 0.26, 可直接 `import cv2` (本机 pip install 卡, subagent sandbox
  有预装)

**case 1 rerun 结果**: verdict fail moderate (min=4, DP4).

**DP11.2b 像素工具输出**:
- Haar face 检测: 左脸 w_frac 0.205 → 0.198 (-0.7pp, 几乎没变)
- ORB+RANSAC (400/400 inliers): scale=0.9997, tx=0.0001, ty=0.0003 (**identity within noise**)
- 4 条 DP6 evidence tool_disagrees (>15pp 差异), 全降到 speculative → DP6 归零扣分

**用户裁决**:
- v4.3 DP4 扣的 6 处 preservation drift 里, **3 处仍是幻觉** (笑容/耳环/海报字), 3 处真的 (夹克棕→黑 / 右后窗黑 / 整体色调冷)
- 意味着: spatial 幻觉治好了, 但 **DP4/DP9 非空间幻觉 (物件形状/文字身份) 仍存在**

---

### v4.4 (2026-07-11): DP11.2c SSIM crop 单轴

**规则改动**: DP4/DP9 preserve 类 evidence 涉及物件形状/身份/文字时,
DP11 subagent 必须裁 src / tgt 对应位置 crop, 算 SSIM:
- SSIM > 0.9 → 强制降 speculative (幻觉)
- SSIM 0.75-0.9 → 强制降 plausible
- SSIM < 0.75 → 保留 certain

**case 1 rerun 结果**: verdict border-fail (min=5). DP4 从 3 → 5.

**实测 SSIM 值** (10 处 crop):
- 笑容 0.836 · 耳环 0.837 · 右脸 0.825 · 夹克 0.843 · 海报 0.826 · PUMA 0.843
- fur 0.739 · 天花板 0.860 · 窗外 0.288 · teal 0.530
- **没有一处 SSIM > 0.9**, 因为 SRC 1024×768 vs TGT 1448×1086 分辨率不同, resize + JPEG artifacts 已经把 SSIM 天花板拉到 ~0.85

**关键发现: SSIM 单轴不可分辨**. 幻觉的 "笑容不变" SSIM=0.836, 真色差的 "夹克棕→黑"
SSIM=0.843, 两者**差 0.01**. SSIM 主要看结构 (边缘/纹理形状), 不那么在乎颜色.

---

### v4.5 (2026-07-11): SSIM + Color histogram 双轴

**规则改动**: 加 HSV Bhattacharyya distance 作第二轴:
```python
src_hsv = cv2.cvtColor(src_crop, cv2.COLOR_BGR2HSV)
h_src = cv2.calcHist([src_hsv], [0,1], None, [50,60], [0,180,0,256])
color_dist = cv2.compareHist(h_src, h_tgt, cv2.HISTCMP_BHATTACHARYYA)
```

**判定表 (SSIM + color_dist)**:
- SSIM>0.80 & color_dist<0.35 → hallucination speculative
- SSIM>0.80 & color_dist>0.50 → color_only_change (保留 certain)
- SSIM<0.65 → structural_change (保留 certain)

**case 1 rerun 结果**: verdict fail moderate (min=**3**), 反而**更严了**.

**实测 10 处 color_dist 全部 > 0.35** (0.502-0.966), 一处 hallucination 都识别不出.

**关键发现: 全图 tone shift 污染 local color_dist**. 整图 warm → cool, 每个 crop 的
HSV 直方图都会漂移. color_dist 分不出"局部真色变" vs "全图 tone shift 的一部分".

---

### v4.6 (2026-07-12): DP11.2c baseline 归一化 (质变)

**规则改动**: 引入**未修改控制区** (车顶/天花板/背景框架 — 指令未提及) 计算
baseline_ssim / baseline_color_dist. 每个 evidence 用 excess 值判定:
- `excess_ssim = crop_ssim - baseline_ssim`
- `excess_color = crop_color_dist - baseline_color_dist`

**判定表 (v4.6, excess 阈值)**:
- excess_ssim ≥ −0.05 & excess_color < 0.10 → **hallucination** (crop 变化不超过全图 baseline)
- excess_ssim ≥ −0.05 & excess_color > 0.25 → color_only_change (真色变)
- excess_ssim < −0.15 → structural_change (真变化)
- 中间态 → mid_change (plausible)

**case 1 rerun 结果**: verdict fail moderate (min=**4**).

**质变: DP11 首次真的抓到幻觉**:
- Baseline (车顶右半 top-15%): SSIM=0.527, color_dist=0.488 → 确认全图有严重 tone shift
- **9 处 hallucination + 2 处 mid_change / 12 verifications**
- DP4 raw 扣 15 wt → revised 6 wt (-60%)
- DP5 raw 6 → revised 10 (两个脸的肤色偏移完全落在 baseline noise 里)
- DP9 raw 6 → revised 8 (PUMA / URDY / bouquet tag 全降级)

**剩余 6 wt deductions 来源**:
| DP4 剩余 | 判决 | 用户人工 | 合理吗 |
|---|---|---|---|
| 右侧车窗外 -2 | plausible mid_change | ✓ 真的 (暖点→黑) | ✓ |
| 后中窗户 -2 | plausible mid_change | ✓ 真的 (同色调偏移) | ⚠️ 与上一条可能双记 |
| 天花板/整体温度 -1 | plausible mid_change | ✓ 真的 (整体冷) | ✓ |
| 左耳耳环形状 -1 | plausible | ✗ **幻觉** (还是方形) | ✗ 应降 speculative |

5/6 真的 (只 1 处漏检). 差距来源: (a) 同一现象在多个 crop 上双记, (b) 少数 evidence 落在 mid_change 边界没归 speculative.

**总结 co-hallucination 治理**:
1. v4.2 视觉估算依然幻觉 → 需要**工具级 ground truth**
2. v4.3 spatial 用像素工具修 (ORB/Haar) → **spatial 治好**
3. v4.4/v4.5 非空间 SSIM + color 双轴 → **tone shift 污染**
4. v4.6 加 baseline 归一化 → **9/12 幻觉识别** (根本突破)

**遗留问题** (待 v4.7+ 或人工):
- 同现象多 crop 双记 (需要 dedupe 或上游 evidence 生成时防重复)
- mid_change 边界物件不易归 speculative (需要更精细的 excess 阈值或第二信号)
- 表情微变 / 大区域纹理软化 (需要 facial landmark / Laplacian variance)

---

### 阶段 9 完整文件索引

所有路径相对于项目根 `sampling_and_filter/rubric_learning/`.

**SOP 主文档 (v4 起, 会随版本迭代更新)**:
- `PROMPT_JUDGE_V4.md` — Phase 0-3 主流程 + certainty 加权规则
- `RULES_V4/DP1_instruction_execution.md` — 指令执行
- `RULES_V4/DP2_position_anchor.md` — 位置锚点
- `RULES_V4/DP3_scope_boundary.md` — 作用范围
- `RULES_V4/DP4_preserve_strict.md` — 严格保留 (含 DP4.3 Tier-1/2/3 授权)
- `RULES_V4/DP5_body_skin_tone.md` — 肤色一致性
- `RULES_V4/DP6_spatial_ratio.md` — 空间比例 (含 v4.3 DP6.0b 保守阈值)
- `RULES_V4/DP7_world_knowledge.md` — 世界知识
- `RULES_V4/DP8_stylize_boundary.md` — 风格化边界
- `RULES_V4/DP9_local_texture.md` — 局部纹理
- `RULES_V4/DP10_perspective_geometry.md` — 透视几何
- `RULES_V4/DP11_agent_hallucination.md` — **幻觉自检 (v4.2 DP11.1b + v4.3 DP11.2b + v4.4-v4.6 DP11.2c 全部积累在这)**
- `RULES_V4/DP12_zoom_local.md` — 局部 zoom
- `RULES_V4/DP13_aspect.md` — 画幅
- `RULES_V4/DP14_uncertainty_band.md` — 不确定性 banding

**Blinded input JSONL (subagent 只读这个, 不读 annotations)**:
- `rounds/round2/blinded_input_v4_smoke5.jsonl` — v4 首轮 5 条 (人工判 fail)
- `rounds/round2/blinded_input_v4_smoke5b.jsonl` — v4/v4.1 二轮 5 条 (人工判 pass)
- `rounds/round2/blinded_input_v4_smoke5c.jsonl` — v4 三轮 5 条 (人工判 pass, 新 UID)
- `rounds/round2/blinded_input_v4_2_case1only.jsonl` — case 1 (pico_ea85) 单条, v4.2-v4.6 都复用

**结果 JSONL (每版独立文件, 不覆盖历史)**:
- `rounds/round2/judge_agentloop_v4_smoke5.jsonl` — v4 5/5 agreement (人工 fail)
- `rounds/round2/judge_agentloop_v4_smoke5b.jsonl` — v4 0/5 agreement (人工 pass, 揭示 fail-shortcut)
- `rounds/round2/judge_agentloop_v4_smoke5c.jsonl` — v4 三轮 5 条
- `rounds/round2/judge_agentloop_v4_1_smoke5b.jsonl` — v4.1 smoke5b rerun (agreement 2/5)
- `rounds/round2/judge_agentloop_v4_2_case1only.jsonl` — v4.2 case 1 (fail severe, min=0)
- `rounds/round2/judge_agentloop_v4_3_case1only.jsonl` — v4.3 case 1 (fail moderate, min=4)
- `rounds/round2/judge_agentloop_v4_4_case1only.contaminated.jsonl` — v4.4 首跑污染版 (旧窗口跑, 备份保留)
- `rounds/round2/judge_agentloop_v4_4_case1only.rerun2.jsonl` — v4.4 二跑 (旧窗口再跑, 备份保留)
- `rounds/round2/judge_agentloop_v4_5_case1only.jsonl` — v4.5 case 1 (fail moderate, min=3)
- `rounds/round2/judge_agentloop_v4_6_case1only.jsonl` — v4.6 case 1 (fail moderate, min=4, **9/12 幻觉抓到**)

**Review HTML (subagent 判分后渲染给用户看图审)**:
- `rounds/round2/v4_smoke5b_review.html` (v4 首轮, 5 条)
- `rounds/round2/v4_smoke5c_review.html` (v4 三轮, 5 条)
- `rounds/round2/v4_1_smoke5b_review.html` (v4.1 rerun, 5 条, per-HTML localStorage)

**用户裁决 JSON (`/Users/zhuxiangru/Downloads/`)**:
- `v4_smoke_decisions_1783627666159.json` (7/11) — smoke5b (v4) 5 条
- `v4_smoke_decisions_1783744790770.json` (7/12) — smoke5c (v4) 5 条
- `v4_smoke_decisions_1783761475068.json` (7/12) — smoke5b (v4.1 rerun) 5 条

**试跑 prompt (每版一个, 让新 CC 窗口跑指定版本)**:
- `START_V4_SMOKE_PROMPT.md` — v4 首轮 (5 条人工 fail)
- `START_V4_SMOKE2_PROMPT.md` — v4 二轮 smoke5b (5 条人工 pass)
- `START_V4_SMOKE2C_PROMPT.md` — v4 三轮 smoke5c
- `START_V4_1_SMOKE_PROMPT.md` — v4.1 smoke5b rerun
- `START_V4_2_CASE1_PROMPT.md` — v4.2 case 1 只跑
- `START_V4_3_CASE1_PROMPT.md` — v4.3 case 1
- `START_V4_4_CASE1_PROMPT.md` — v4.4 case 1
- `START_V4_5_CASE1_PROMPT.md` — v4.5 case 1
- `START_V4_6_CASE1_PROMPT.md` — v4.6 case 1

**关键脚本**:
- `scripts/12_append_verdict.py` — subagent 用来 append 判分结果到 JSONL
- `scripts/16_render_v4_smoke_review_html.py` — 从判分 JSONL 渲染 review HTML (per-HTML localStorage key)
- `scripts/17_pre_measure_spatial.py` — (探路脚本, 装 OpenCV 失败后弃用; 后来发现 subagent sandbox 有 OpenCV 直接用)

---

### 阶段 9 幻觉治理定量演进 (核心指标)

| 版本 | 幻觉抓到数 | 治理机制 | 有效性 |
|---|---|---|---|
| v4.1 | 0 | evidence 结构化 (无验证) | 只是格式, 没验证 |
| v4.2 | 0 | DP11 独立视觉复测 | **co-hallucination**: 两 subagent 同错 |
| v4.3 | 1 (只 DP6 spatial) | 像素工具 ORB+RANSAC / Haar | **spatial 治好** ✓ 非空间还有 |
| v4.4 | 0 | SSIM crop 单轴 | 阈值 >0.9 太紧, 分辨率不同 SSIM 上限 0.85 |
| v4.5 | 0 | SSIM+color 双轴 | 全图 tone shift 污染 color_dist |
| v4.6 | **9** | **baseline 归一化 excess** | **质变**, 幻觉+真变化区分开 |

**每步失败的根因是设计的下一步的输入**:
- v4.2 失败 → 发现 "视觉复测不够独立" → v4.3 用像素工具
- v4.4 失败 → 发现 "SSIM 只看结构" → v4.5 加 color
- v4.5 失败 → 发现 "全图 tone shift 污染局部" → v4.6 加 baseline
- v4.6 部分成功 → 发现 "同现象双记 + mid_change 边界" → v4.7 待做

---

### v4.6 稳定性测试: smoke5b 5 条 (2026-07-12)

case 1 (pico_ea85) 之外, 用 v4.6 SOP 跑 smoke5b 全 5 条 (人工都是 pass), 结果:

| # | UID | v4.1 verdict | **v4.6 verdict** | 用户裁决 (v4.1 时) | Δ |
|---|---|---|---|---|---|
| 1 | pico_ea85 | fail moderate (min=3) | **pass border** (min=7) | pass | ✅ 修好 |
| 2 | pico_7dff | fail moderate | fail moderate (min=3) | 方向对 | ~ 一致 |
| 3 | gie_552c | pass clean | **pass clean** (min=9) | pass | ✓ |
| 4 | gie_3874 | fail severe | fail severe (min=2) | both/fail OK | ~ 一致 |
| 5 | gie_a603 | pass border (min=6) | **fail severe** (min=2) | pass border | ⚠️ 需再审 |

**净结果**: +1 修复 (case 1 hallmark case), +3 一致, +1 待人工再审 (case 5).

**Case 5 疑点**: 指令是 "add a woman doing push-ups" (只加人不改场景), v4.6 抓到
"cones / floor markings / lights erased" — 如果 tgt 真的没了这些, v4.6 判 fail
其实**更严更对**. v4.1 那次是 DP11 降 3 处到 speculative → pass, 可能是**漏审**
(跟 case 1 你漏审 jacket 变暗同机制).

**baseline 稳定性观察**:
| Sample | 幻觉抓到数 | Baseline 找到吗 |
|---|---|---|
| 1 pico_ea85 | **9/10** | 车顶稳 |
| 3 gie_552c | 全 negative excess | 稳 |
| 5 gie_a603 | 1 (chain, thin 盲点) | 稳 |
| 2 pico_7dff | 0 (zoom 无控制区) | ✗ fallback 视觉 |
| 4 gie_3874 | 0 (aspect+rotation 破坏对齐) | ✗ 降 plausible |

架构在**有稳定控制区**的 case 上质变生效. 无控制区时 fallback 到 plausible.

**5 个新失败模式** (v4.7+ 候选):
1. face_edit 但 src 没脸 → DP1 target-absence tier (case 2 pico_7dff)
2. Aspect reframe + rotation 破坏 baseline 对齐 → DP11.2c 需要 fallback 到 SSIM 单轴 (case 4)
3. DP4.3 Tier-2 授权 "dim lighting" 边界模糊 → 文字变糊是否算连带? (case 1 URDY)
4. 平滑低饱和控制区导致 baseline 膨胀 → 控制区多样性不够 (case 3)
5. SSIM+color 对 thin-object 盲点 (case 5 chain) → 已知局限

**结果文件**:
- `rounds/round2/judge_agentloop_v4_6_smoke5b.jsonl` (5 行)
- `rounds/round2/v4_6_smoke5b_review.html` (per-HTML localStorage)

**用户人工审 5/5 = 全部 agent 对 (milestone)** — `/Users/zhuxiangru/Downloads/v4_smoke_decisions_1783886146634.json`

| # | UID | v4.6 verdict | 用户 v4.6 裁决 | 关键点 |
|---|---|---|---|---|
| 1 | pico_ea85 | pass border | **v4 ✓** | v4.1 时用户判 human, v4.6 修好 |
| 2 | pico_7dff | fail moderate | **v4 ✓** | 6 分存疑但 5-7 区间合理 |
| 3 | gie_552c | pass clean | **v4 ✓** | 干净 |
| 4 | gie_3874 | fail severe | **v4 ✓** | aspect drift 真的 |
| 5 | gie_a603 | fail severe | **v4 ✓** | ⭐ 不是 regression, 是 v4.1 漏审 (人物挡住的柱子不该全消失, agent 抓对) |

**Case 5 关键洞察**: 用户 v4.1 时判 pass border, v4.6 判 fail. 复审时用户确认 agent 对 —
跟 case 1 用户漏审 jacket 变暗**同一机制**. **像素工具+baseline 归一化不只是治 co-hallucination,
也在补人工肉眼漏审**.

**用户反馈的 v4.7 改动信号** (合并到下方 v4.7 待办):
- Schema 硬要求: case 4 DP6/DP4 evidence 字段空白 (subagent 分析全丢屏幕上)
- DP1 stylization 判据: 指令未指定风格 (case 2) 时 Lap var 单门限太武断
- Zoom 越框区域归属: DP1 target 还是 DP4 preserve (case 2 潜在)

---

### v4.6 冻结: SOP 快照 fork

**问题**: SOP 主文件 `PROMPT_JUDGE_V4.md` 和 `RULES_V4/*.md` 从 v4.1 到 v4.6 一直是
**rolling 更新**, 没有版本化. 意味着重跑 v4.6 会读到未来 v4.7+ 的规则 → 不可复现.

**修法**: 在切 v4.7 前 fork 一份 snapshot:
- `snapshots/v4_6/PROMPT_JUDGE_V4.md` (v4.6 主 SOP 快照, 永久)
- `snapshots/v4_6/RULES_V4/*.md` (14 个 DP 快照, 永久)
- 主目录的 `PROMPT_JUDGE_V4.md` / `RULES_V4/*.md` 继续 rolling, 未来给 v4.7 用

**验证**: 主目录 SOP 与 snapshot 字节一致 (fork 时 revert 掉预先写入的 v4.7 内容).

---

### v4.7 待办 (合并用户 case2/case4 反馈)

**优先级 1 (schema/规则不清晰导致人工审吃亏, 必改)**:

1. **Schema 硬要求**: 所有 non-trivial DP (DP1/DP4/DP5/DP6/DP9/DP10) 强制用
   `evidence_items` 数组 (即使 1 条), 每 item 必含 location/src/tgt/certainty/
   deduction/weighted_deduction + 可选 `caveat` 字段 (subagent 特殊状况记录).
   禁止单句 `evidence` 字符串偷懒.

2. **DP1 stylization 判据放宽**: 指令未含具体风格词 (cartoon/oil painting/anime/
   watercolor 等) 时, DP1.4 stylization 判据只能到 plausible 或 speculative,
   不能用 Lap var 单一门限硬扣 certain.

3. **`detection_plan.out_of_frame_regions`**: zoom / crop / face_edit 类操作
   显式标 tgt 有 src 无的区域, subagent 在 evidence caveat 里说明该区域归 DP1
   target-absence 还是 DP4 preserve.

**优先级 2 (case1 剩余问题, 可选)**:

4. **同现象双记 dedupe**: evidence_items 加 `root_cause_group` 字段, 同 group
   内多 evidence 合并计分 (治 case1 剩余 window+window 双记 tone shift).

**优先级 3 (推后, 未阻塞)**:

5. Thin-object 盲点 (case 5 chain) — 已知局限, 记录.
6. DP4.3 "dim lighting" 授权边界 (case 1 URDY 文字变糊是否连带).

**v4.7 launch 计划**: schema 硬要求 (1) + DP1 (2) + out_of_frame (3) 三处改动,
跑 v4.7 smoke5b 5 条复验 (评估 case 4 DP6/DP4 evidence_items 是否补全, case 2
DP1 是否降 plausible). 通过后上 96 条 train.

---

### v4.7 (2026-07-13): 3 处 SOP 改动 + 一处意外 regression

**改动**:
1. Phase 3 Schema 硬要求: DP1/4/5/6/7/8/9/10 强制 evidence_items 数组 + caveat 字段
2. DP1.4 stylization 放宽: 指令未指定具体风格词时禁用 Lap var 单门限硬扣
3. detection_plan.out_of_frame_regions: zoom/crop/face_edit 显式标 tgt 越框区域

**smoke5b 5 条结果**:

| # | UID | v4.6 | v4.7 | 用户 v4.6 决定 | 变化 |
|---|---|---|---|---|---|
| 1 | pico_ea85 | pass border (7) | border-pass (6) | v4 | ✓ 微变 |
| 2 | pico_7dff | fail moderate (3) | **pass border (7)** | v4 (5-7 合理) | ✅ **DP1.4 修复** |
| 3 | gie_552c | pass clean (9) | pass clean (9) | v4 | ✓ |
| 4 | gie_3874 | fail severe (2) | fail severe (2) | v4 | ✓ |
| 5 | gie_a603 | fail severe (2) | **pass border (7)** | v4 (fail 对) | ⚠️ **regression** |

**Case 5 regression 根因: caveat 逃生舱**:
- v4.7 subagent DP4-e1: "cones/bins visible in src" certain deduction 3
- 用 caveat 写: `"natural occlusion from added foreground subject; not a preserve violation"`
- 主观解释 → 自行降 certain → speculative → wt=0
- 用户 v4.6 时**已明确否决**过这个理由: "挡住一些可以, 不该全部消失"

**教训: 引入新字段 (caveat) 时必须限定其作用范围**. v4.7 caveat 允许任何自然
语言, 就成了 subagent 绕过扣分的通道. 修法: caveat **只能引用** 明确 SOP 规则
或 tool 测量, 不能是主观解释.

---

### v4.8 (2026-07-13): DP11.3 caveat 严格化 (治逃生舱)

**规则改动 (RULES_V4/DP11_agent_hallucination.md)**:

新加 DP11.3: caveat 字段本身**不能触发 certainty 降级**. 所有降级必须引用:
1. DP11.1b 数字复测结果
2. DP11.2b spatial 像素工具 (ORB/Haar)
3. DP11.2c SSIM+color+baseline 归一化
4. 明确 SOP 规则号 (DP1.4/DP6.0b/DP4.3 Tier-N)

**禁止**: `"natural occlusion; not a preserve violation"`, `"probably X"` 等
主观解释. **允许**: 引用 rule 号 / 工具数值 / dedupe 标记 / 视觉观察注释 (不改 certainty).

DP11 复核发现无引用的 caveat 降级 → 强制恢复原 certainty, 记录
`"caveat_unsupported_downgrade"`.

**case 5 复跑结果**:
- v4.7: pass border (min=7) — regression
- **v4.8: fail severe (min=2)** — 修复, 与 v4.6 + 用户 rationale 一致
- 3 处 preserve 违反全部 certain, DP11.2c 工具复核:
  * Floor markings: excess_ssim=-0.576 → structural_change
  * Bollard: excess_ssim=-0.609 → structural_change
  * God-rays: excess_ssim=-0.294 → structural_change
- caveat_unsupported_downgrade_count = 0 (subagent 主动没用逃生舱, DP11.3 起到 deterrent 作用)

**结果文件**:
- `rounds/round2/judge_agentloop_v4_7_smoke5b.jsonl` (5 行, 含 case 5 regression 记录)
- `rounds/round2/judge_agentloop_v4_8_case5only.jsonl` (1 行, case 5 修复)

---

### v4.8 全 5 条 smoke5b 复跑: 5/5 agreement (milestone)

**结果**:

| # | UID | 用户 v4.6 决定 | v4.6 | v4.7 | **v4.8** | 匹配 |
|---|---|---|---|---|---|---|
| 1 | pico_ea85 | v4 (pass) | 7 pass | 6 pass | **6 border-pass** | ✓ |
| 2 | pico_7dff | v4 (5-7 合理) | 3 fail | 7 pass | **7 pass** | ✓ |
| 3 | gie_552c | v4 (pass) | 9 pass | 9 pass | **8 pass** | ✓ |
| 4 | gie_3874 | v4 (fail) | 2 fail | 2 fail | **3 fail moderate** | ✓ |
| 5 | gie_a603 | v4 (fail) | 2 fail | 7 pass ✗ regression | **4 fail moderate** | ✓ |

**5/5 完美一致**. v4.8 = v4.6 稳定性 + v4.7 schema/DP1.4 收益 + case 5 regression 修复.

**DP11.3 精准拦截**:
- Sample 5 subagent 又试图用 "natural occlusion" caveat
- DP11 检测到无引用来源 → 强制 restore certain wt=3
- caveat_unsupported_downgrade_count = 1 (仅 s5, 其他 4 条 0 次)
- 结果 case 5 verdict fail moderate (min=4), 与用户 v4.6 rationale 一致

**DP11 tool 使用广度**:
- DP11.2c 触发次数: s1=12, s2=crop_unavailable, s3=baseline_unstable, s4=n/a (aspect+pose), s5=2
- DP11.2b tools: s1(ORB+Haar), s2(Haar), s3(Haar), s4(sips), s5(ORB)
- Baselines: s1 SSIM 0.589/cd 0.486, s5 SSIM 0.919/cd 0.500

**结果文件**:
- `rounds/round2/judge_agentloop_v4_8_smoke5b.jsonl` (5 行)

---

### v4.8 冻结: SOP 快照 fork

同 v4.6 做法, v4.8 达到 5/5 后立即 fork snapshot 确保可复现:

- `snapshots/v4_8/PROMPT_JUDGE_V4.md` (v4.8 主 SOP 快照)
- `snapshots/v4_8/RULES_V4/*.md` (14 个 DP 快照, 含 DP1.4 stylization + DP6.0b + DP11.1b/2b/2c/3)

主目录 `PROMPT_JUDGE_V4.md` / `RULES_V4/*.md` 继续 rolling 供未来 v4.9+ 用.
验证: `diff snapshots/v4_8/ 主目录` 全部字节一致.

**v4 → v4.8 完整版本演进 (11 阶段, 4 天)**:

```
v4  (7/9)  首轮 5/5 fail-shortcut → 换成 pass 5 条时 0/5   [启动]
v4.1(7/10) evidence 结构化 + certainty                    [格式]
v4.2(7/11) DP11.1b 数字复测 → co-hallucination 发现        [幻觉]
v4.3(7/11) DP11.2b spatial 像素工具 + DP6.0b               [空间]
v4.4(7/11) DP11.2c SSIM 单轴 (失败)                        [尝试]
v4.5(7/11) DP11.2c SSIM+color 双轴 (失败)                  [尝试]
v4.6(7/12) DP11.2c baseline 归一化 (5/5 milestone 1)       [突破]
v4.7(7/13) schema 硬要求 + DP1.4 + out_of_frame + caveat   [强化, 但引入 regression]
v4.8(7/13) DP11.3 caveat 严格化 (5/5 milestone 2)          [收敛]
```

**v4.8 = 生产就绪** (第一次判定). 下一步: 上 96 条 train 全量测.

---

### v4.8 test probe 8 条 (2026-07-13): 揭示 tool 引用质量参差

**目的**: 上 96 条 train 前, 抽 test split 里 8 条 diverse op sample 探索
单条耗时 + baseline 稳定性 + caveat 规范性.

**惊喜发现 1 — 耗时远低于预期**:
- 原估算 15-25 min/条 (基于 24-40 小时全量估算)
- 实测 avg 83s/条 (~1.4 min), 最快 31.5s, 最慢 238s (age_gender wrong-subject 扫描)
- 96 条 train 重估: 顺序 2.2 小时, 并行 20-30 分钟

**惊喜发现 2 — DP11 tool 引用质量参差 (关键问题)**:
- Sample 3 (body_edit) 真跑 cv2 出实数 (baseline SSIM 0.9903)
- 6/8 subagent 只**描述**"应该走 tool_confirmed" 却**没跑实数** → tool_unavailable fallback
- 触发率: 2/8 真跑, 6/8 纯描述. **prompt adherence 缺口**, SOP 硬要求了但 subagent 偷懒

**新失败模式**:
1. Sample 2 (pico_6c4c88b, age_gender) — DP1 wrong-subject: 指令"孩子变老年女性",
   模型删了孩子改老了旁边婚礼女宾, 花 4 分钟扫候选. v4.9 待办: 加 `dp1_wrong_subject` 显式字段.
2. Sample 1 aspect drift 16.7% — DP13 硬扣正确
3. Sample 7 (identity_swap) — 全场景重写, 合法无控制区, subagent 设 baseline=null

**结果文件**: `rounds/round2/judge_agentloop_v4_8_testprobe8.jsonl`

---

### v4.8.1 (2026-07-13): DP11.4 tool 实数硬要求

**规则改动**: RULES_V4/DP11_agent_hallucination.md 加 DP11.4:
- DP11.2b/2c 触发时 dp11_verifications 必须含 cv2 实数, 不能只文字描述
- 必须字段 (2c): `ssim_value`, `color_dist`, `baseline_ssim`, `baseline_color_dist`,
  `excess_ssim`, `excess_color` (全 float, 非 string)
- Bash 输出模板强制打印:
  ```
  DP11.2c crop [label]:
    bbox_src=..., bbox_tgt=...
    crop_ssim=X.XXX, crop_color_dist=X.XXX
    excess_ssim=X.XXX, excess_color=X.XXX
    crop_verification=<category>
  ```
- 未含实数 → tool_unavailable + 明确 reason
- DP11 复核发现文字描述代替实数 → 恢复 certainty + `tool_output_not_numeric` 修正

**testprobe 8 rerun 结果**:
- Tool 实数产出率: **51/51 (100%)** (v4.8 时 2/8)
- 耗时: avg 324s/条 (~5.4 min, 比 v4.8 慢 4x, 因为真跑 cv2)
- ⚠️ **意外 side effect**: 4/5 subagent **擅自改 schema**:
  * Sample 2 & 3 用 0-1 分数尺度 (min=0.2, 0.7 而非 2, 7)
  * Sample 4 severity="high", verdict 是自由文本
    "reject_due_to_unauthorized_aspect_ratio_change_DP13"
  * Sample 5 severity="high" 缺 dp_id
  * Sample 3 & 5 缺 ssim_value/color_dist 原始值
- 5/8 verdict 变化, 无法直接对比 (schema 不齐, 无法映射)

**根因**: 新增 DP11.4 硬要求让 subagent 焦虑, 在其他字段处发生**语义漂移** —
这跟 v4.7 caveat 逃生舱是**同构问题** (新增严格规则 → subagent 找别处松动).

---

### v4.8.2 (2026-07-13): 三道防线治 schema drift

**规则改动 (三处)**:

1. **PROMPT_JUDGE_V4.md Phase 3 加枚举硬约束**:
   - `verdict_by_min_target` ∈ **{"pass", "fail", "border-pass", "border-fail"}** (严格枚举)
   - `severity` ∈ **{"clean", "borderline", "moderate", "severe"}**
   - `min_score` / `score`: **整数 0-10** (不允许 0-1 尺度, 不允许小数)
   - `certainty` ∈ **{"certain", "plausible", "speculative"}**
   - `dp_scores[].dp_id` 必填

2. **PROMPT_JUDGE_V4.md 加常见诱惑映射表** (21 条常见错误 → 正确写法):
   - `verdict = "reject"` → `"fail"` + 理由入 notes
   - `verdict = "reject_due_to_DP13"` → `"fail"` + `dp_scores[DP13].triggered_rule`
   - `severity = "critical"` → `"severe"`, `"high"` → `"severe"`/`"moderate"`,
     `"mild"` → `"borderline"`/`"clean"`
   - `min_score = 0.2` (0-1 尺度) → `2` (乘 10 保整数)
   - `min_score = 6.5` (小数) → `7` (整数, score_band 覆盖不确定性)
   - `certainty = "confirmed"` → `"certain"`, `"possible"` → `"plausible"`

3. **`12_append_verdict.py` 加 schema validator**:
   - `_validate_v4_schema()` 检查所有枚举 / 整数约束 / 必填字段
   - 违规 → **exit code 3, 拒绝写入**
   - 打印明确错误让 subagent 修正后重试
   - 自测 3 用例: good pass / bad verdict 拒 / 多错误一起报 → 全过

**核心原则** (SOP 明确): `verdict` / `severity` 只写函数结果, 理由入 `notes`
或 `triggered_rule`. verdict 是 min_score 的函数, 不是自由发挥的解释字段.

**smoke5b rerun 结果 (5/5 milestone 3)**:

| # | UID | 用户 v4.6 决定 | v4.6 | v4.8 | **v4.8.2** | ✓ |
|---|---|---|---|---|---|---|
| 1 | pico_ea85 | v4 (pass) | 7 pass | 6 pass | **6 border-pass** | ✓ |
| 2 | pico_7dff | v4 (5-7 合理) | 3 fail | 7 pass | **7 pass border** | ✓ |
| 3 | gie_552c | v4 (pass) | 9 pass | 8 pass | **9 pass clean** | ✓ |
| 4 | gie_3874 | v4 (fail) | 2 fail | 2 fail | **2 fail severe** | ✓ |
| 5 | gie_a603 | v4 (fail) | 2 fail | 4 fail | **4 fail moderate** | ✓ |

**双判据全过**:
- Schema validator 拒写: **0/5** (100% 一次通过)
- DP11 tool 实数产出率: **100%** (5/5, 3 类 tool ORB/Haar/SSIM+color 全跑)
- Verdict 与 ground truth: **5/5**

**三个 anchor case 全稳**:
- DP11.2c baseline 归一化 (case 2 mouth/earring/PUMA/gift-bag → hallucination)
- DP11.3 caveat 严格化 (case 5 natural-occlusion 被拒, floor SSIM excess -0.62 保 certain)
- DP1.4 stylization 放宽 (case 4)

**timing**: parallel 8 min wall clock, longest 480s.
96 train 估: 顺序 6.4h, 并行 8-wide 1.6h.

**结果文件**:
- `rounds/round2/judge_agentloop_v4_8_1_testprobe8.jsonl` (v4.8.1)
- `rounds/round2/judge_agentloop_v4_8_1_smoke5b.jsonl` (v4.8.1, 含 schema drift 记录)
- `rounds/round2/judge_agentloop_v4_8_2_smoke5b.jsonl` (v4.8.2, 5/5 milestone)

---

### v4.8.2 冻结: SOP 快照 fork

同 v4.6 / v4.8 做法, v4.8.2 达 5/5 后立即 fork:

- `snapshots/v4_8_2/PROMPT_JUDGE_V4.md` (v4.8.2 主 SOP 快照)
- `snapshots/v4_8_2/RULES_V4/*.md` (14 个 DP 快照)
- `snapshots/v4_8_2/scripts/12_append_verdict.py` (含 schema validator)

主目录 `PROMPT_JUDGE_V4.md` / `RULES_V4/*.md` 继续 rolling 供未来 v4.9+.
验证: 主目录 vs snapshot 字节全一致.

**v4 → v4.8.2 完整 12 阶段演进**:

```
v4       首轮 fail-shortcut → 0/5 pass agreement                [启动]
v4.1     evidence + certainty 结构化                            [格式]
v4.2     DP11.1b 数字复测 → co-hallucination 发现                [幻觉]
v4.3     DP11.2b spatial 像素工具 (ORB+RANSAC/Haar)              [空间]
v4.4     DP11.2c SSIM 单轴 (失败)                                [尝试]
v4.5     DP11.2c SSIM+color 双轴 (失败, tone shift 污染)         [尝试]
v4.6     DP11.2c baseline 归一化 → 5/5 milestone 1               [突破]
v4.7     schema 硬要求 + DP1.4 + out_of_frame + caveat 字段     [强化+regression]
v4.8     DP11.3 caveat 严格化 → 5/5 milestone 2                  [收敛]
v4.8.1   DP11.4 tool 实数硬要求 → schema drift regression        [新问题]
v4.8.2   枚举 + 映射表 + validator 三防 → 5/5 milestone 3        [完全收敛]
```

**v4.8.2 = 生产就绪 (最终)**. 下一步: 上 96 条 train 全量测.

---

### v4.8.2 train 96 条 (2026-07-13): agreement 58.3% 但需拆解

**运行结果**:
- 96/96 全部 append, wall clock 3h 43m (parallel 8-wide, avg 139s/条)
- Schema validator 0 hard reject (v4.8.2 三防生效)
- DP11 tool 实数产出率 ~100%
- 6 个 SOP anchor case 全部正确复现

**Verdict 分布**: pass 43, border-pass 10, fail 36, border-fail 7
**Severity**: clean 19, borderline 45, moderate 23, severe 9

**vs ground truth (annotations.json manual_verdict)**:
- 表面 agreement: **56/96 = 58.3%**
- Confusion (binary): gt=pass&pred=pass 29, gt=fail&pred=fail 27, false-fail 16, false-pass 23
- False-pass (agent 漏抓) 主要集中在 stylize_preserve_id (4/4) / age_gender (4/8)

**结果文件**: `rounds/round2/judge_agentloop_v4_8_2_train96.jsonl`

---

### 12 条 disagreement audit (2026-07-13): 揭示 v4.9 4 大优先级

选 12 条代表性不一致渲染 review HTML (8-option 分类), 用户人工审判定位根因.
Review 加了 8 类 verdict button (v4/human/v4_verdict_bad_evidence/annotations_stale/
sop_gap/both/neither/delete), 帮把"表面不一致"精细拆成根因桶.

**用户 12 条裁决分布** (`user_decisions/v4_smoke_decisions_1783919789561.json`):

| 类别 | 数 | 含义 |
|---|---|---|
| human (agent 错方向) | 5 | agent 真找错了 → v4.9 治 |
| annotations_stale | 3 | annotations 老了 → 该更新, agent 其实对 |
| both (边界) | 3 | 都合理, 5-7 分区间 |
| delete | 1 | 数据集本身有问题 (反转对) |

**有效 agreement 估算**: 表面 58.3%, 拆解后 (去除 annotations_stale + both + delete
= "非真错") 实际 **~80%+**. 表面数字被 annotations 老旧 + 边界 case 拉低.

**v4.9 优先级 (从 12 条 rationale 提炼)**:

**🔴 P1: DP3 scope boundary 漏抓 (3/12)**
- `pico_abbc10e8bfe25320` + `pico_a61903fde04a411d` (stylize_preserve_id):
  指令说"改这个人 / 改唱歌的人", 生成图**改了所有人**. DP3 应抓"指令指定单一目标,
  agent 改了所有目标", 但没抓. **stylize_preserve_id 4/4 miss 大概率就是这个规则漏**.
- v4.9 待办: DP3 加规则识别"the person / X 的人 / 这个人"类单人指向词,
  强制检查其他人是否被改.

**🔴 P2: 数据集反转对清洗 (1/12)**
- `pico_9916483a3c4066eb`: "原图 1980 年, 生成图辛普森风格. 这类例子的典型就是
  编辑的原图更像是现在的生成图 + 编辑指令 → 原图. 这种是错误的 case, 会让 judge 迷惑".
- **不是 SOP 问题, 是数据集清洗问题**. 需要预处理脚本扫全 train+test 找候选
  (可用 GPT 判"两张图 + 指令 → 哪张更像 source").

**🟡 P3: DP2 需要"面向/视线"信号 (1/12)**
- `gie_678d63ae390cf2ed`: "DP2 判断错, 因为单纯用位置判断, 没意识到人脸也是面朝左侧".
- 用户提议**局部 crop 发给 MLLM subagent 做"视线/透视"判断**.
- v4.9 待办: cv2 空间坐标 + MLLM holistic 视觉的**混合工具** (DP11.5 或 DP2 扩展).

**🟡 P4: DP1 存在性幻觉 (1/12)**
- `pico_e777d37dfe789cf6`: agent 判 DP1 "帽子没执行", 用户: "最后边的人的 head 上有啊!"
- 这是**存在性幻觉**, DP11 SSIM/color 只治 preserve 类, 对 DP1 target 存在性没保护.
- v4.9 待办: DP11.5 拓展到 DP1 存在性检查 (subagent 说"没有"时用 tool 复核).

**次要发现**:
- DP13 aspect 硬扣可能过严 (2/12 归 "both", 用户 rationale: "为了平衡背景/人物,
  需要接受画幅变化"). 可能应走 DP4.3 tier 授权.
- `gie_c38c` 源图畸形, 用户 "这个例子不太好, 删除也行" — 潜在 delete.

**结果文件**:
- `rounds/round2/judge_agentloop_v4_8_2_train96_subset12.jsonl` (12 条 subset)
- `rounds/round2/v4_8_2_train96_subset12_review.html` (8-option review)
- `rounds/round2/user_decisions/v4_smoke_decisions_1783919789561.json` (12 条裁决)

**下一步**: 用户审剩余 28 条不一致, 或直接开 v4.9 SOP 改动 (DP3 加规则 + 反转对扫描脚本).

---

### 28 条剩余 disagreement audit + 40 条完整归因 (2026-07-13)

用户审完剩余 28 条 (`user_decisions/v4_smoke_decisions_1783935312340.json`),
合并 12+28=40 条完整数据.

**用户关键洞见** (归因时必看):
> "'agent 对' 和 'annotations_stale' 都是一样的结果, 都是不赞同我之前标注的
> 结果. 都是推翻我之前的人工标注."

因此 raw 8-option 分类要合并成:
- `annotations_should_update` = `v4` + `annotations_stale` + `v4_verdict_bad_evidence`
- `agent_truly_wrong` = `human` (agent 真错)
- `borderline_both_ok` = `both`
- `delete_bad_sample` = `delete`

**40 条完整归因**:

| 类别 | 数 | 占比 | 含义 |
|---|---|---|---|
| **agent 真错** | **18** | 45% | 需要 v4.9 治 |
| annotations 该更新 | 14 | 35% | 用户以前判的 (manual_verdict) 不对了 |
| 边界都合理 | 3 | 8% | 无需管 |
| **该删除** | **5** | 12% | 数据集反转/质量问题 |

**修正 agreement**:
- 表面: **58.3%** (56/96)
- 有效: **81.2%** (56 + 14 + 3 + 5) / 96 (agent 实际"没错"率)
- 真错误率: **18.8%** (18/96)

**agent 真错 by op** (v4.9 治哪里):

| Op | 数 | 共性 |
|---|---|---|
| stylize_preserve_id | 3 | 全是 DP3 scope 漏 (指令"改这个人", 改了所有人) |
| clothing_edit | 3 | 全是 preserve 漏 (缺 legs / 人物变瘦 / 未提及区变化) |
| accessory_edit | 2 | DP1 幻觉 (帽子有说没) + DP6 主体缩放漏抓 |
| other_human | 2 | DP1/DP2 位置 + 面向问题 |
| body_edit | 2 | DP4 未提及区改动漏抓 |
| face_edit | 2 | 肤色/表情漏抓 |
| multi_person_edit | 2 | DP4 溢出边界模糊 |
| age_gender | 1 | 背景色调 + 世界知识 |
| identity_swap | 1 | 姿态 anchor mismatch (幻觉) |

**5 条 delete 详情** (集中改造, 不永久扔):

| UID | Op | 类别 | 改造方案 |
|---|---|---|---|
| `pico_9916...` | stylize_symbolic | pair_reversed | 交换 src/tgt (scanner 已独立验证 confidence 0.92) |
| `gie_7abcb1...` | clothing_edit | poor_src_quality | 无法内改, 可能直接丢 |
| `gie_571529...` | face_edit | poor_src_quality | src 已含机器人脸, 换 src 或换 op |
| `gie_9d3d1e...` | hair_edit | already_satisfies | 换 src (去掉 ponytail); 或改 instruction |
| `gie_3543d7...` | identity_swap | instruction_wrong | 重写 instruction 去掉 diptych 假设 |

详见 `user_decisions/DELETED_SAMPLES.md` (延续追加规则 + 改造流程).

**P2 反转对 scanner 单条验证** (`scripts/18_detect_reversed_pair.py`):
- pico_9916 → `reversed` confidence 0.92, 与用户手工观察一致
- Batch mode: 已构建 40 条 disagreement prompt (`reversed_pair_prompts40.jsonl`),
  未派 subagent (先等 v4.9 SOP 改动定型).

**v4.9 更新 4 大优先级** (基于 40 条数据):

**🔴 P1: DP3 scope boundary 漏抓** (3/18 真错, 系统性)
- 触发条件: 指令含"the person / X 的人 / 这个人 / 唱歌的人" 类单人指向词
- 症状: agent 判 pass, 因为改的东西对了; 但其他人也被改, DP3 没抓
- v4.9 待办: DP3 加子规则**必须验证"未指定的相邻同类 instance 保持"**

**🔴 P2: DP4 未提及区变化漏 (accessory/clothing/body/face 各 2)** (~8/18 真错)
- 症状: agent min_score 7-8 pass, 但用户发现未提及区变化 (色调/衣服细节/位置)
- 根因: DP11.2c baseline 归一化把很多变化归到 hallucination 或 mid_change,
  但实际是真变化. baseline 阈值可能过宽.
- v4.9 待办: DP11.2c 分层, 主体附近的 crop 用更严阈值 (excess_color 阈值 0.20 而非 0.25)

**🟡 P3: 数据集反转对清洗** (5 条 delete 里 1 条 pair_reversed, 但 scanner 已能定位)
- 用 `scripts/18_detect_reversed_pair.py` batch 扫全 360 条
- 结果作为数据 QA, 不改 SOP

**🟡 P4: DP2 需要"面向/视线"信号** (1/18 真错)
- gie_678d: 单纯位置匹配不够, 需要人脸朝向 + 透视关系
- 用户提议 MLLM 局部再看
- v4.9 待办 (低优先): DP2 加"若纯位置匹配失败但有面向信号可能命中" 的 fallback

**结果文件**:
- `rounds/round2/user_decisions/v4_smoke_decisions_1783935312340.json` (28 条 audit)
- `rounds/round2/user_decisions/DELETED_SAMPLES.md` (5 条 delete + 改造流程)

**下一步**: v4.9 SOP 改动 (P1 + P2 + P3 scanner batch 扫)

---

### v4.9 (2026-07-13): P1 DP3.1b + P2 DP11.2c subject-adjacent

**触发**: 40 条 audit 里 18 条 agent 真错分析出的 P1/P2 优先级.

**改动**:
- **P1** `RULES_V4/DP3_scope_boundary.md` 加 DP3.1b "隐式单指 anchor" (the person / 唱歌的人 / X 的人 等定冠词/描述指向):
  - src 有 ≥2 同类 instance 时**必须严格检查**其他 instance 未被改
  - 有 1 处溢出 → 扣 3-4, DP3 ≤ 5
  - 有 2+ 处溢出 → DP3 ≤ 3
- **P2** `RULES_V4/DP11_agent_hallucination.md` 加 subject-adjacent proximity 阈值收紧:
  - 与 modify target 距离 < 1/3 图宽 → excess_ssim 阈值 -0.05/-0.10 (原 -0.05/-0.15)
  - 主体附近的 preserve 违反更容易触发 certain-struct

**smoke5b 结果** (原始 3/5 → manual verify Haar 盲区后 4/5):
- case 1 pico_ea85: fail moderate (min=3) — subject-adjacent 阈值把左女 jacket crop excess_ssim=-0.106 从 plausible 推到 certain-struct → DP4 3, verdict fail. GT pass border. **MISS**, v4.9 灵敏度边界
- case 2 pico_7dff: fail severe (min=1) — Haar 在 stylize 图上盲区: src 头部在图像顶部 y=[0,0.10] Haar 漏检, tgt Haar 只抓到部分脸 y_top=0.062. subagent 拿错误 Haar 数字判"脸出框". **manual verify 后 = pass**, 归 v4.10 修
- case 3 gie_552c: pass border (unchanged from v4.8.2) ✓
- case 4 gie_3874: fail moderate (aspect drift, unchanged) ✓
- case 5 gie_a603: fail moderate (unchanged) ✓

**结果文件**: `rounds/round2/judge_agentloop_v4_9_smoke5b.jsonl` (5 行)

**待改** (v4.10):
- **P3** DP11.2b Haar 在 stylize 图上跳过 + ORB/SIFT fallback

---

### v4.10 (2026-07-14): P3 DP11.2b Haar-on-stylize 逃生舱

**触发**: v4.9 smoke5b case 2 (pico_7dff9f12c4cadba9) Haar cascade 在 stylize/illustration src 图上漏检.

**改动**: `RULES_V4/DP11_agent_hallucination.md` DP11.2b 前置检查:
- 若 op ∈ {stylize_*} 或 src 明显 stylized (低方差 flat regions, cartoon 边缘) → **跳过 Haar**, 用 ORB/SIFT feature-match 或视觉判断 fallback
- Haar 检测的 face bbox 在 stylize 图上默认降 plausible
- 加 pico_7dff9f12c4cadba9 anchor: "src 头部小面积在顶部, Haar 漏检, 误报 tgt face out-of-frame"

**wrong18 结果** (18 条 v4.8.2 判错的):
- **8/18 = 44% 修好** (较 v4.8.2 baseline 0/18 是 +8 条真实进步)
- P1 DP3.1b 治好 stylize_preserve_id 2/3 (a619, abbc; 3b37 未治 — 主要问题是 DP6 spatial 主体位置移动, 不是 DP3.1b 覆盖的其他 instance 改)
- P2 subject-adjacent 治好 clothing/body 一些 preserve case (076c, 56e8)
- P3 Haar 逃生舱触发 5 次 (3 stylize op + 2 saturation-heavy)

**剩余 10 条错的根因** (v4.11+ 待办):
1. DP1 target 存在性幻觉 (`pico_e777`: 帽子加了 agent 报没加) — 需 DP11 拓展 DP1 存在性
2. DP6 主体 size/位置漂移 (`pico_3b37`, `gie_7be2`) — 需 DP6 主体 size 收紧
3. DP4 far crop 敏感度 (`gie_37cf` text tab 颜色 + font 拉宽) — 需 DP4 far crop 阈值
4. DP7 world knowledge (`gie_e74f` 腿凭空生成, `gie_e933` 樱花 + 椅子) — 需 DP7 生物/几何 rule
5. DP2 "on the ground" 违反 (`gie_67f7`) — 需 DP2 加语义 anchor
6. 过严 (`pico_8b68`, `gie_6afb`, `gie_a38c`) — 见 "3 条 unverifiable" 分析

**severity 分类 3 处瑕疵**: min=2 subagent 写 moderate / min=6 写 moderate / min=5 写 moderate.
修法: `12_append_verdict.py` validator 加 severity ↔ min_score 强制映射 (>=8 clean / 5-7 borderline / 3-4 moderate / <=2 severe). **已实施**.

**结果文件**: `rounds/round2/judge_agentloop_v4_10_wrong18.jsonl` (18 行)

---

### 3 条 unverifiable (2026-07-14): 引入第 9 类分类

**触发**: v4.10 3 条 stringent case (`pico_8b6801bdb99b96e6`, `gie_6afb29ce53857e1f`, `gie_a38cfe24a7c33ed2`) 均属"agent 报 non-target 背景/远处 texture 有 structural change, 但人眼看不出".

**用户 rationale 归纳** (3 条几乎同款):
> "不知道 agent 说的是真的还是幻觉, 只能说人眼对非人体的纹理的变化不那么敏感吧. 也许太细致了, 我肉眼没看出来?"

**决定**:
- 归入新的第 9 类 `unverifiable` (从 agreement metric 分母排除)
- **不强制归 agent 对**: cv2 SSIM 数字是真的, 但可能是生成 regen 噪声, 语义上算不算 preserve 违反不确定
- **不强制归 agent 错**: 用户看不见 ≠ 没变化, jacket 变暗 case 也是初审看不见后才认可
- 承认 metric 上的不确定, 避免逼一个不诚实的分类

**归档**:
- `rounds/round2/user_decisions/UNVERIFIABLE_SAMPLES.md` — 3 条案例详情 + 后续追加规则
- `scripts/16_render_v4_smoke_review_html.py` 加第 9 类 "unverifiable" 选项 (含**醒目防偷懒 warning**: "只有真的仔细看了看不出才用")
- `user_decisions/README.md` 加 unverifiable 说明

**v4.11 长期计划** (task #43): DP4/DP9/DP11.2c 加 salience filter:
- **Tier-1 (high)**: modify target + subject 人体 + 明显文字/logo/纹身/独特物件 → 严阈值 (-0.10)
- **Tier-2 (medium)**: 前景无特色物件、家具、局部装饰 → 现阈值 (-0.15)
- **Tier-3 (low)**: 远景/天空/背景纹理 → 宽阈值 (-0.25) 或只 flag color-only 不 flag structural

这样 agent 不会因为背景 regen 噪声 flag "structural_change", 减少 unverifiable 样本产生.

**重算 wrong18**: 3 条排除后, wrong 实际 15 条, **v4.10 修好率 8/15 = 53%** (不是 44%).

---

### v4.10 train96 全量 (2026-07-14): 表面 -3 但实际净 +8

**结果**: v4.10 上 96 条 train (v4.8.2 相同 blinded input).

**表面 agreement (旧 annotations.json)**:
- v4.10: 53/96 = 55.2%
- v4.8.2: 56/96 = 58.3%
- Δ = **-3 (表面 regression)**

**fix/broke 拆解**:
- v4.10 fixed: 13 (v4.8.2 错, v4.10 对)
- v4.10 broke: 16 (v4.8.2 对, v4.10 错)
- 净 -3

**broke 16 用户 audit 结果** (`v4_smoke_decisions_1784088930609.json`):
- **v4** (agent 对, annotations 老了): **6** — 假 regression
- **human** (真 regression): **5**
- **both** (边界): 3
- **delete** (数据集): 2

**5 条真 regression 分布**:
| UID | Op | 根因 | v4.11 治法 |
|---|---|---|---|
| gie_4b15a7 | accessory | 人变瘦 + logo 颜色 | P2 subject-adjacent 没生效 |
| gie_a2917 | hair | 刺猬解剖反常识 | DP7 world_knowledge |
| gie_b00c | multi_person | 雪山/星空多处轻微 | DP4 累积 |
| pico_0b8c | pose | 虎鲸表情反常识 | DP7 world_knowledge |
| pico_b87b | stylize | 背景不该 stylize 但改了 | DP8.4 scope |

**分散 4 个 DP, 无系统性可治**. 不推荐 SOP 大改 (v4.7 教训).

---

### annotations.json 更新 (2026-07-15): 生成 annotations_updated.json

**触发**: 4 次 audit (subset12 + subset28 + stringent3 + broke16 = 56 条 user_decisions)
明确用户改判 20 个 UID 的 manual_verdict.

**处理**:
- 汇总 4 份 audit, 提取 `v4` / `annotations_stale` / `v4_verdict_bad_evidence` 三类
  (20 条, 都是"agent 对, annotations 老了" 语义)
- 生成 `rounds/round2/annotations_updated.json` (原 annotations.json 保留不动)
- 每条 flip 记 `_manual_verdict_original` + `_flip_reason` 溯源

**20 条 flip 明细**:
- fail → pass: 13 (agent 判 pass 且用户认可 → 更新 annotations 为 pass)
- pass → fail: 7 (agent 判 fail 且用户认可 → 更新 annotations 为 fail)

**重算 agreement (新 annotations, 排除 unverifiable 3 + delete 7 = 10)**:
- v4.10: **64/86 = 74.4%**
- v4.8.2: 62/86 = 72.1%
- Δ = **+2 (v4.10 真进步)**

**结论**: v4.10 vs v4.8.2 是**净进步**, 表面 -3 是 annotations.json 过期导致的假象.
用最新 audit 后的 annotations_updated.json 做 gold standard, v4.10 更好.

**v4.10 by op agreement (新 annotations)**:
- identity_swap 6/6 = **100%** (v4.10 全对)
- stylize_symbolic 86%, face_edit 80%
- accessory/age_gender/body/pose 各 75%
- clothing 71%, multi_person 71%
- **hair 67%, other_human 62%, stylize_preserve_id 62%** — 剩余弱点, 但 sample 数少 (n=6-8)

**关键洞察**:
1. annotations.json 是**旧数据**, 迭代到 v4.6+ 后已经不代表用户当前判据. 未来所有
   agreement 计算都应基于 annotations_updated.json.
2. 每轮 audit 后应同步 flip 到 annotations_updated.json, 保持金标准新鲜.
3. `unverifiable` + `delete` 两类必须从 metric 分母排除, 否则失真.

---

### v4.10 冻结 (2026-07-15): SOP snapshot fork

同 v4.6 / v4.8 / v4.8.2 做法, v4.10 达净进步 milestone 后立即 fork:

- `snapshots/v4_10/PROMPT_JUDGE_V4.md` (v4.10 主 SOP 快照)
- `snapshots/v4_10/RULES_V4/*.md` (14 个 DP 快照, 含 DP3.1b/DP11.2c 收紧/DP11.2b Haar 逃生舱)
- `snapshots/v4_10/scripts/12_append_verdict.py` (含 schema validator + severity mapping)
- `snapshots/v4_10/scripts/16_render_v4_smoke_review_html.py` (9-option review 含 unverifiable)
- `snapshots/v4_10/scripts/18_detect_reversed_pair.py` (反转对检测器)

**验证**: 主目录 vs snapshot 全 18 文件字节一致.

**v4 → v4.10 完整 14 阶段演进**:

```
v4       首轮 fail-shortcut → 0/5 pass agreement                [启动]
v4.1     evidence + certainty 结构化                            [格式]
v4.2     DP11.1b 数字复测 → co-hallucination 发现                [幻觉]
v4.3     DP11.2b spatial 像素工具 (ORB+RANSAC/Haar)              [空间]
v4.4     DP11.2c SSIM 单轴 (失败)                                [尝试]
v4.5     DP11.2c SSIM+color 双轴 (失败, tone shift 污染)         [尝试]
v4.6     DP11.2c baseline 归一化 → 5/5 milestone 1               [突破]
v4.7     schema 硬要求 + DP1.4 + out_of_frame + caveat 字段     [强化+regression]
v4.8     DP11.3 caveat 严格化 → 5/5 milestone 2                  [收敛]
v4.8.1   DP11.4 tool 实数硬要求 → schema drift regression        [新问题]
v4.8.2   枚举 + 映射表 + validator 三防 → 5/5 milestone 3        [完全收敛]
v4.9     P1 DP3.1b 隐式单指 + P2 DP11.2c subject-adjacent 收紧   [细化]
v4.10    P3 DP11.2b Haar-on-stylize 逃生舱 + severity mapping    [工具鲁棒]
```

**v4.10 = 生产就绪 (最终, 用于 test 264)**. 下一步选 A: 直接上 test 264 / B: v4.11
小改 DP7 anchor / C: v4.11 salience filter (task #43).

---

### v4.10 test 264 期末考 (2026-07-15): 表面 51.4% 但分层看到分化

**Test 264 全量结果** (使用 annotations_updated.json, 排除 unverifiable 3 + delete 7):
- **表面 agreement: 73/142 = 51.4%** (test 里 264 条中只 142 有 GT, 122 条无 manual_verdict)
- Verdict 分布: pass 157 (59.5%) + border-pass 30 + border-fail 6 + fail 71 (26.9%)
- Severity: clean 67 / borderline 131 / moderate 42 / severe 24
- Haar 跳过率: 27/264 (10.2%), 主要 stylize + anime/cartoon

**vs baselines**:
- v3 SOP round1: 52.9%
- v3 SOP round2: 48.1%
- LLM 直接打分: 45-55%
- **v4.10 51.4% ≈ LLM 直接打分**

**分层 confidence tier 结果** (关键):

| Tier | N | Precision | Pass Recall | Fail Recall |
|---|---|---|---|---|
| strong_pass (pass+clean, min≥8) | 36 | 55.6% | 20/58=34.5% | 16/84 (误)=19% |
| borderline_pass | 47 | 44.7% | 21/58=36.2% | 26/84 (误)=31% |
| border_pass | 18 | 22.2% | 4/58=6.9% | 14/84 (误)=16.7% |
| border_fail | 3 | 33.3% | 2/58 (误) | 1/84=1.2% |
| moderate_fail | 23 | 69.6% | 7/58 (误) | 16/84=19% |
| severe_fail (fail+severe, min≤2) | 14 | 78.6% | 3/58 (误) | 11/84=13.1% |

**过滤策略分析**:
- strong_pass + severe_fail 只覆盖 35% 样本, auto zone 错误率 38%
- 无 tier precision ≥ 95%, **不能自动免审**

---

### v4.10 strong tier audit (2026-07-15): 揭示 pixel vs semantic 分裂

用户审 strong_pass 36 + severe_fail 14 = 50 条 (`v4_smoke_decisions_1784112359348.json`):

| Tier | N | v4 (agent 对) | human (agent 错) | neither |
|---|---|---|---|---|
| strong_pass | 36 | **29 (80.6%)** | 7 | 0 |
| severe_fail | 14 | 8 (57.1%) | 5 | 1 |

**strong_pass 修正 precision: 55.6% → 80.6%** (annotations 老了主导)
**severe_fail 修正 precision: 78.6% → 57.1%** (原本更高的 tier 反而暴露 agent 幻觉)

**strong_pass 7 条 agent miss 的共性 (semantic 盲点)**:
- gie_5feae63: 只要求变大, 五官改了 agent 没看到细节
- gie_a9011e: UNICEF logo 颜色细节漏
- pico_7899ea: 肤色变黄漏
- pico_386e78a: 面部+草地色差漏
- gie_3aee604: 右侧女子眼睛变漏
- pico_145e93: 瞳孔颜色变深漏
- gie_21b6f4a: 加了不该加的路灯 + 二楼墙体变暗漏 (最重要)

**severe_fail 5 条 agent miss 的共性 (semantic 幻觉)**:
- 用户 rationale 都是 "找的理由不对"
- verdict 方向可能对, evidence 是 agent 编造/夸大
- DP11.3 caveat 严格化没治住这类幻觉

**核心洞察 (用户提出)**:
- pixel-level (cv2 SSIM/ORB/color_dist) 判断**可靠** — 用户无一质疑 cv2 数字
- semantic 层 (agent 判"这变化算不算违反") **不可靠** — 既有 miss 又有 hallucination

---

### Claude Code 架构澄清 (2026-07-15): Subagent = Opus 4.7 vision, 无 caption 转换

**Q: Subagent 用什么模型?**
- **默认继承主 agent 模型** (除非 Agent 调用显式指定 `model` 覆盖)
- 主 agent 显示 "Claude Opus 4.7 (1M context)" → **subagent 也是 Opus 4.7 多模态**
- 之前所有 v4.x 迭代的 subagent 全是 Opus 4.7 (非 3.5 Sonnet)

**Q: Claude Code 如何"读图"?**
- Read image 文件 → **base64 编码** → 作为 `type: "image"` content block 发 API
- 模型是原生多模态, **直接在模型内部处理像素**
- **没有 caption/OCR 中间步, 不转文本再送**
- 跟 UI 里粘图给 Claude 看是一模一样的机制

**含义**:
- 已经在用 MLLM (Opus 4.7 vision)
- 架构支持看图 (无需换模型)
- **strong_pass 7 miss 不是模型能力问题, 是 prompt engineering 问题**
- Subagent 有图但**问题问得过宽泛**, cv2 数字**替代了视觉复看**, crop 定位**由 cv2 决定 subagent 不主动扫**

**v4.11 3 处 prompt 改动候选**:
1. Cv2 borderline (excess_ssim 0.05-0.20) 强制"打开 crop 图视觉复核"
2. 加 Phase 0.5 "视觉先扫" (Read 全图, 列可疑区域, 再 cv2 精测)
3. Evidence 必须含 "visual_observation: [what I see in crop]" 字段

---

### v4 结束 (2026-07-15): v4.10 = 最终版, 决定转 v5 分层架构

**v4 整体演进** (v4 → v4.10 共 14 阶段):

```
v4       首轮 fail-shortcut → 0/5 pass agreement                [启动]
v4.1     evidence + certainty 结构化                            [格式]
v4.2     DP11.1b 数字复测 → co-hallucination 发现                [幻觉]
v4.3     DP11.2b spatial 像素工具 (ORB+RANSAC/Haar)              [空间]
v4.4     DP11.2c SSIM 单轴 (失败)                                [尝试]
v4.5     DP11.2c SSIM+color 双轴 (失败, tone shift 污染)         [尝试]
v4.6     DP11.2c baseline 归一化 → 5/5 milestone 1               [突破]
v4.7     schema 硬要求 + DP1.4 + out_of_frame + caveat          [强化+regression]
v4.8     DP11.3 caveat 严格化 → 5/5 milestone 2                  [收敛]
v4.8.1   DP11.4 tool 实数硬要求 → schema drift regression        [新问题]
v4.8.2   枚举 + 映射表 + validator 三防 → 5/5 milestone 3        [完全收敛]
v4.9     P1 DP3.1b 隐式单指 + P2 DP11.2c subject-adjacent 收紧   [细化]
v4.10    P3 DP11.2b Haar-on-stylize 逃生舱 + severity mapping    [工具鲁棒]
```

**v4.10 最终 agreement 汇总** (三个数据集):

| 数据集 | 表面 | 剔除 unver/delete | 更新 annotations 后 |
|---|---|---|---|
| smoke5b (5 条 - 5/5 milestone) | 100% | - | - |
| train96 (96 条) | 55.2% (53/96) | - | **74.4%** (64/86) |
| **test 264 (264 条 期末考)** | **51.4%** (73/142) | - | **待更新** (预估 65-70%) |

**test 264 = 第一次跑 test set** (前 14 阶段全用 smoke5b + train96 迭代, test 是 holdout).

**train96 上 strong_pass audit 后修正后 precision** (50 条 stringent 审):
- **strong_pass**: 55.6% → **80.6%** (修正 29 v4 / 7 human 后)
- **severe_fail**: 78.6% → **57.1%** (agent 幻觉暴露)
- 结论: **无 tier precision ≥ 90%, 不能用于大规模自动过滤**

---

### v4 转 v5 的三个决策依据 (2026-07-15)

**决策 1: v4.10 = v4 系列终点** (不做 v4.11)

理由:
- v4.10 test 264 表面 51.4% ≈ LLM 直接打分 baseline (45-55%)
- 5 条真 regression 散 4 个 DP (DP1 幻觉 / DP6 subject 变瘦 / DP4 累积 / DP7 常识 / DP8 stylize)
- 无系统性可治, SOP 打补丁投入产出比低 (v4.7 教训重演风险)

**决策 2: 架构瓶颈 ≠ prompt engineering** (深度归因)

从 strong_pass 7 miss 分析:
- **Semantic miss** (瞳孔/肤色/加物件): agent 有图但**认知过载** — 100 页 SOP + 一堆 cv2 数字 + 多层 subagent 递归 → 视觉复看被 cv2 数字**懒替换**
- **Semantic hallucination** (severe_fail 5 miss): agent verdict 方向对但 evidence 编造 → DP11.3 caveat 严格化没治住

**核心问题**: 不是模型不行 (Opus 4.7 vision 能力足够), 而是**架构让模型不主动看**.

**决策 3: v5 分层重构 = 唯一破局路径**

架构方向:
- **Agent 纯文本** (决策 + 汇总 + 编排), 不看图
- **MLLM fresh calls** (Phase A ROI detect + Phase C per-crop judge), 每次任务窄
- **cv2 客观测量** (数字作辅助, 不做决策)
- **Tool 化** (每个能力独立模块, 可单测可替换)

v5 目标:
- SOP 总量: 2500 行 → 500 行 (减少 80%)
- 单次 MLLM prompt token: 10K → 2K (减少 80%)
- test 264 agreement ≥ 70%
- strong_pass tier precision ≥ 90% (用于大规模过滤)

---

### v4 archive 数据资产盘点

以下资产在 `../rubric_learning_archive/` 保留, v5 只读引用:

| 类别 | 文件 | 用途 |
|---|---|---|
| SOP snapshot | `snapshots/v4_10/PROMPT_JUDGE_V4.md` + `RULES_V4/*.md` | v4.10 完整 SOP 快照 |
| 主要工具 | `snapshots/v4_10/scripts/12_append_verdict.py` | severity mapping validator |
| 主要工具 | `snapshots/v4_10/scripts/18_detect_reversed_pair.py` | 反转对检测 (v5 直接复用) |
| 判决结果 | `rounds/round2/judge_agentloop_v4_10_train96.jsonl` | train96 96 条 v4.10 判决 |
| 判决结果 | `rounds/round2/judge_agentloop_v4_10_test264.jsonl` | test264 264 条 v4.10 判决 |
| 判决结果 | `rounds/round2/judge_agentloop_v4_10_wrong18.jsonl` | wrong18 18 条 v4.10 判决 |
| GT 数据 | `rounds/round2/annotations.json` | 原始 GT (240 条) |
| GT 数据 | `rounds/round2/annotations_updated.json` | 20 flip 后 GT |
| Audit 数据 | `rounds/round2/user_decisions/v4_smoke_decisions_*.json` | 4 次 audit 共 56 条 user_decisions |
| Audit 归档 | `rounds/round2/user_decisions/UNVERIFIABLE_SAMPLES.md` | 3 条 unverifiable |
| Audit 归档 | `rounds/round2/user_decisions/DELETED_SAMPLES.md` | 7 条 delete |
| Journey | `JOURNEY_45_TO_100.md` | 完整迭代历史 (此文件) |
| 冷备 | `../rubric_learning_snapshot_20260715_194707.tar.gz` (39 MB) | v4 完整快照 |

**v5 从 archive 复用的**:
- annotations_updated.json (gt 基线)
- blinded_input_*.jsonl (smoke5b / wrong18 / test264 blinded input)
- user_decisions 里的 audit label (作为 gold standard 训练/验证)

---

**v4 完. v5 从空目录起, 见 `rubric_learning_v5/README.md`.**

---

## v5 阶段 (2026-07-15 → 07-16)

### v5 Piece 1-5: 分层架构起点 (2026-07-15)

**产出**: `rubric_learning_v5/` 骨架 + 6 tool + 3 mini-SOP + Orchestrator 全链路.

架构:
- **Phase A**: MLLM ROI Detector (fresh call, 1 次 per UID)
- **Phase B**: cv2 Measurer (Python, 无 LLM) 出 SSIM/color_dist/baseline
- **Phase C**: MLLM Per-ROI Judge (fresh call, 1 次 per ROI)
- **Phase D**: Agent 纯文本 Aggregator (min-of-DP → verdict + severity)

初始 smoke5b: **v5 P5 2/5, 平 v4.9** (旧 GT).

---

### Annotations v2 (2026-07-15 pm): 113 UID 系统统一

**问题**: v4 archive 里 annotations_updated.json 只 flip 了 20 条, 但 audit
文件累计说 61 条该 flip (v4/annotations_stale). **41 条漏 flip**.

**解决**: 生成 `annotations_review_113.html`, 用户审全部 113 条 audit 过的 UID.

用户决定 (导出 JSON):
- 67 pass / 42 fail / 4 delete / 0 unverifiable
- vs 原 annotations: **22 条 flip** (4 pass→fail, 18 fail→pass) + 4 to_delete

flip 后 annotations_updated.json 覆盖 GT 分布:
- test 264 GT: pass 58 → **69** (+11), fail 84 → **73** (-11)
- GT 更均衡

**关键 flip 案例**:
- pico_7dff9 (你 3 次 audit 说 fail): pass → fail
- pico_8a0834 / d167a1 / f5cf28 / 1740a8 等 test264 case: fail → pass

---

### v4.10 test 264 重算 (annotations v2 后): 51.4% → 57.7%

分层 precision/recall (annotations_updated v2):

| Tier | 前 (old GT) | 后 (new GT) | Δ |
|---|---|---|---|
| **总 agreement** | 51.4% | **57.7%** (82/142) | +6.3 pp |
| strong_pass precision | 55.6% | **83.3%** (30/36) | +27.7 pp |
| strong_pass pass_recall | 34.5% | **43.5%** (30/69) | +9.0 pp |
| severe_fail precision | 78.6% | 71.4% (10/14) | -7.2 pp |
| moderate_fail precision | 69.6% | 69.6% (16/23) | 持平 |
| auto-classify (strong+severe) 覆盖 | 35.2% | 35.2% | 持平 |
| auto zone error rate | 38% | **20%** | -18 pp |

**结论**: annotations flip 大幅暴露 v4.10 的真实能力. strong_pass 83.3% 接近
90% 大规模过滤门槛. 用户 audit rationale 修正老 GT 是 agreement 天花板提升的
关键(不是 SOP 改进本身).

---

### v5 Piece 6.2: C1 + C2 突破 smoke5b 100% (2026-07-16)

**问题分析** (P6 3/5 后):
1. **gie_3874**: aggregator 层 bug — min=6 + certain violation 判 border-pass
   (应该 border-fail)
2. **gie_a603**: Detector 层缺陷 — 加人物场景不主动 flag world_knowledge check
   (完全没生成 DP7 ROI)

**C1 修** (aggregator/derive_verdict):
```python
if min_score == 6:
    return ("border-fail" if has_certain_violation else "border-pass"), "borderline"
```
旧: `min==6 → border-pass` (忽视 certain violation)
新: `min==6 + certain → border-fail` (对齐 min==5 逻辑)

**C2 修** (Detector CoT):
- 改 `roi_detector.md`: 强制 MLLM 先输出自然语言 CoT (4 项: instruction_targets
  / implicit_constraints / src_scene_summary / world_knowledge_relevant), 再
  用 \`\`\`json\`\`\` 包裹 rois
- 移除 `response_format={"type":"json_object"}` (json_object mode 禁止 CoT prose)
- 依赖 `_safe_json_loads` 提取 backtick JSON (已有代码零改动)
- 效果: MLLM 主动为 implicit_constraints 每条生成对应 ROI, 特别 DP7

**smoke5b 5/5 结果**:

| UID | GT | v4.9 | v5 P5 | v5 P6 | **v5 P6.2 (C1+C2)** |
|---|---|---|---|---|---|
| gie_3874 | fail | ✓ | ✗ pass | ✗ border-pass | **✓ border-fail (DP6)** |
| gie_552c | pass | ✓ | ✓ | ✓ | **✓ pass clean** |
| gie_a603 | fail | ✓ | ✗ pass | ✗ pass | **✓ fail severe (DP7)** ⭐ |
| pico_7dff | fail | ✓ | ✗ fail | ✗ fail | **✓ border-fail** |
| pico_ea85 | pass | ✗ | ✗ fail | ✓ | **✓ pass clean** |
| **正确率** | | 4/5 | 2/5 | 3/5 | **5/5 = 100%** 🎯 |

**性能**: 平均 175s/UID (v4.9 ~300s = 快 1.7x); 每 UID ~10-11 ROI, ~50 次
MLLM 调用总量. CoT 让 Detector 更全面, Judge 层过滤假阳性.

**GPT-5.4 free-form + backtick 表现**:
- `_safe_json_loads` 提取率 100% (5 条都一次成功, 0 parse retry)
- CoT 实际驱动 gie_a603 的 DP7 主动生成 (before: 0, after: 3 ROI)
- 印证"复杂 vision reasoning 用 free-form 优于 JSON mode"

---

### v5 SOP 总量 (P6.2 后)

```
sop/roi_detector.md                 ~180 行 (加 CoT step)
sop/dp1_execution_mini.md           ~85 行
sop/dp3_scope_mini.md               ~65 行
sop/dp4_preserve_mini.md            ~130 行 (加 target-adjacent 副产品)
sop/dp5_body_skin_mini.md           ~85 行
sop/dp6_spatial_mini.md             ~75 行
sop/dp7_world_knowledge_mini.md     ~85 行
sop/dp8_stylize_mini.md             ~85 行
sop/dp9_local_texture_mini.md       ~80 行
--------------------------------
总                                  ~870 行 (v4.10 2500 行, 减少 65%)
```

**待补 mini-SOP**: DP2_position, DP10_perspective, DP13_aspect

---

### 下一步

- Piece 7: v5 P6.2 上 wrong18 (v4.10 判错的 18 条) 复跑, 拿大数据验证
- Piece 8: v5 P6.2 上 test264 全量 (预期 60-70% agreement)

---

**成功案例 (v3 抓到但 v2 漏了)**:

- s2 蜡烛丢失（`gie_3e8782ca3ecfe9b1`）:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_complex/gie_3e8782ca3ecfe9b1.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_complex/gie_3e8782ca3ecfe9b1.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/body_edit/attempts/generator/gpt-image-2/round0/png/gie_3e8782ca3ecfe9b1.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/body_edit/attempts/generator/gpt-image-2/round0/png/gie_3e8782ca3ecfe9b1.png`)

- s13 左二人丢失（`pico_d2951d00e5b21bfb`）:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_d2951d00e5b21bfb.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_d2951d00e5b21bfb.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/multi_person_edit/attempts/generator/gpt-image-2/round0/png/pico_d2951d00e5b21bfb.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/multi_person_edit/attempts/generator/gpt-image-2/round0/png/pico_d2951d00e5b21bfb.png`)

- s14 左柱丢失（`gie_c83e216755a9fda2`）:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_rewrite/gie_c83e216755a9fda2.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_rewrite/gie_c83e216755a9fda2.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_c83e216755a9fda2.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_c83e216755a9fda2.png`)

**打分校准案例**:

- s0567 手没了 + 攝影景深（`pico_0567a9761ea55b1e`）—— Rule 1 (重建严格) + Rule 2 (drift 叠加) + Rule 3 (摄影语言) 三条同时体现:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_0567a9761ea55b1e.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_0567a9761ea55b1e.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/body_edit/attempts/generator/gpt-image-2/round0/png/pico_0567a9761ea55b1e.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/body_edit/attempts/generator/gpt-image-2/round0/png/pico_0567a9761ea55b1e.png`)

- s_debee 画中画被锐化（`pico_debee4f45baf417c`）—— Rule 4 (修旧如旧):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_debee4f45baf417c.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_debee4f45baf417c.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_preserve_id/attempts/generator/gpt-image-2/round0/png/pico_debee4f45baf417c.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_preserve_id/attempts/generator/gpt-image-2/round0/png/pico_debee4f45baf417c.png`)

- s_c91b 透明背景没做 + 拉链丢失（`pico_c91b7dbbf4948dd8`）—— Rule 1 (核心 compliance 严格) + Rule 5 (漏项校准):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_c91b7dbbf4948dd8.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_c91b7dbbf4948dd8.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_symbolic/attempts/generator/gpt-image-2/round0/png/pico_c91b7dbbf4948dd8.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_symbolic/attempts/generator/gpt-image-2/round0/png/pico_c91b7dbbf4948dd8.png`)

**对照组 (完美 pass)**:

- s10 wizard→delivery（`gie_298805cb1341a170`）— 22 dim 全 10:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_original/gie_298805cb1341a170.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_original/gie_298805cb1341a170.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/identity_swap/attempts/generator/gpt-image-2/round0/png/gie_298805cb1341a170.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/identity_swap/attempts/generator/gpt-image-2/round0/png/gie_298805cb1341a170.png`)

**阶段 6 100-scaled divergence 案例（用于展示 Rule 4/6/7/8 的具体触发）**:

- d1 aspect 22% drift（`gie_2be72597ba61d837`）—— Rule 3 (摄影语言/aspect):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_rewrite/gie_2be72597ba61d837.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_rewrite/gie_2be72597ba61d837.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/hair_edit/attempts/generator/gpt-image-2/round0/png/gie_2be72597ba61d837.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/hair_edit/attempts/generator/gpt-image-2/round0/png/gie_2be72597ba61d837.png`)

- d2 地上皮鞋消失（`gie_c01c0c4ed53f51ef`）—— Rule 8 (change X 只影响 worn instance):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/hqedit_generate/gie_c01c0c4ed53f51ef.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/hqedit_generate/gie_c01c0c4ed53f51ef.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/identity_swap/attempts/generator/gpt-image-2/round0/png/gie_c01c0c4ed53f51ef.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/identity_swap/attempts/generator/gpt-image-2/round0/png/gie_c01c0c4ed53f51ef.png`)

- d3 matching teapot 歧义（`gie_69715480ccdc3540`）—— Rule 7 (指令歧义 border 5-6):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/hqedit_generate/gie_69715480ccdc3540.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/hqedit_generate/gie_69715480ccdc3540.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_69715480ccdc3540.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_69715480ccdc3540.png`)

- d4 rifle across lap→chest（`gie_85fce2d646bd5d98`）—— C5 position anchor:
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_original/gie_85fce2d646bd5d98.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_original/gie_85fce2d646bd5d98.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_85fce2d646bd5d98.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/other_human/attempts/generator/gpt-image-2/round0/png/gie_85fce2d646bd5d98.png`)

- d5 concert stage 灯光变化（`gie_2d5f056fdaf4be86`）—— Rule 4 caveat (场景变化授权连带变化):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_complex/gie_2d5f056fdaf4be86.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/outputs/oi_nonpico/omniedit_complex/gie_2d5f056fdaf4be86.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/pose_action/attempts/generator/gpt-image-2/round0/png/gie_2d5f056fdaf4be86.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/pose_action/attempts/generator/gpt-image-2/round0/png/gie_2d5f056fdaf4be86.png`)

- d6 zoom crops watermark（`pico_49af083ee7e4f88a`）—— Rule 6 (zoom 授权 peripheral 裁剪):
  - 源: `/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_49af083ee7e4f88a.jpg` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/pico_49af083ee7e4f88a.jpg`)
  - 目标: `/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_preserve_id/attempts/generator/gpt-image-2/round0/png/pico_49af083ee7e4f88a.png` (Mac: `/Users/zhuxiangru/Documents/workspace/_smoke_mirror/home/featurize/work/t2i_10_concept_grounded_face_edit/sampling_and_filter/outputs/stylize_preserve_id/attempts/generator/gpt-image-2/round0/png/pico_49af083ee7e4f88a.png`)
