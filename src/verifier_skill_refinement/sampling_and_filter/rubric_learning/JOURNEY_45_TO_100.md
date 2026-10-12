# 从 45% → 100% 的完整进步过程

从 LLM-as-Judge 直接给 pass/fail 到 per-sample target enumeration + 人工校准的完整复盘。20-sample smoke 集上匹配率从 45% 提升到 100%。

## 一句话总结

**先用通用 rubric 汇总打分行不通（v1/v2 卡在 45-50%），必须每个 sample 具体列出该保留什么、该修改什么、独立打分，才能不让缺陷被平均掉；然后再用人工反馈迭代校准打分刻度到与人工一致。**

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

## 附：可复用图像样例路径（做 PPT/文档用）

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
