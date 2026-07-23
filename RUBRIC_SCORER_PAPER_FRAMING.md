# 细粒度评分器论文 — Framing 与讨论稿

> 用途：把当前收敛的方向写成一份可供多个模型/合作者交叉讨论的底稿。
> 状态：framing 已与用户对齐三点（见 §1），核心争议点（"最小完备集"措辞）已给出结论（见 §4）。
> 日期锚点：2026-07-23 起草。

---

## 0. 一句话定位

**Less is more：以最小充分工具集 + regression-gated rubric 蒸馏，用极少人工构建高保真细粒度编辑/生成评分器，并以下游数据过滤的增益证明其外部价值。**

（注意措辞：用 "最小充分 (compact & sufficient)"，**不用** "最小完备 (minimal & complete)"。理由见 §4。）

---

## 1. 已对齐的三个方向决策

1. **"self-evolving" 降级为 "human-efficient rubric distillation"。**
   - 现实流程里每次 plateau 都要人工校验 GT、人工判 SOP/tool/judge 归因 → 本质是 human-in-the-loop active learning，不是无人自进化。
   - 卖点改为"用**极少人工**把评分器调到高保真"，比"自进化"更诚实、攻击面更小。
   - "self-evolving" 这个词会招来它并不需要承受的攻击（"你不还是得人来判错吗"）。

2. **editing 做主，generation 做泛化。**
   - editing 是深水区（MPF 框架、train96、v5 全套都在这），作为主战场。
   - generation（可复用 8_Winoground-T2I 那套）作为迁移实验，证明同一套 regression-gated 流程能迁到 T2I 生成也涨点 → 支撑"通用性" claim，又不两边做浅。

3. **主线不训 scorer 模型，把资源压到下游数据过滤对照实验 (H3)。**
   - 纯 prompt/SOP 评分器：便宜、可解释。
   - 唯一能消掉"这不就是带 loop 的 prompt engineering"指控的证据 = **用本评分器过滤的数据，在同等预算下训出的下游模型，比 CLIP/PickScore/VIEScore 过滤更好**。
   - 把稳定版 SOP 蒸馏成轻量 scorer 是**加分项 / 可部署 artifact**，不是主线。

---

## 2. 核心贡献（真正硬的那块）

论文的方法学内核 = **test-driven / regression-gated rubric distillation**。三个可复现、可 ablate 的机制：

1. **Regression-gated 更新**：一条经验要不要进 SOP，只看大规模验证后性能是否下降。下降就回退。
   - 已有活证据：P6.6 净负 → 回退；P6.11 FP-priority net win → 保留。
2. **错误归因协议 (error attribution)**：plateau 后人工介入，判定 GT 错 / SOP 错 / tool 错 / judge 错。
   - 已有原则：系统性错位先查语义（是否看 instruction/op），别第一时间归为"过严"或阈值问题。
3. **多目标回退 (multi-objective rollback)**：即使聚合准确率不变，只要关心的"角度"（per-dimension 指标，如 must-preserve FP 率、某类 edit 召回）下降也回退。

> 关键姿态：这不是"我们发明了一个自进化 agent"，而是"我们把 rubric 的迭代做成了一个**受控的、可证伪的、regression-gated 的方法学**，并证明它产生外部价值"。

---

## 3. 让它成为科学而非工程：4 个可证伪假设

reviewer 最大的风险评价："a well-run pipeline, not a research contribution"。用这 4 条反制，每条对应一个 ablation：

| 假设 | 陈述 | 对应 ablation |
|------|------|---------------|
| **H1（核心）** | regression-gated 保守更新 > greedy 更新 | 去掉回退门控，每条经验都吞，看是否崩 |
| **H2** | 学到的 rubric > 固定专家 rubric，且 > 单体 LLM-judge | 人类相关性对比 |
| **H3（命门）** | 本过滤 > CLIP/PickScore/VIEScore 过滤，同预算下游涨点 | 受控下游过滤实验 |
| **H4（less-is-more）** | 最小工具集 + 组合 ≥ 大工具集 | 见 §5 工具集 ablation 协议 |

> curriculum（小样本-细修 → 大样本-粗调 → 回验）放成 **ablation 而非 headline**，除非能证明"这个顺序 > flat 训练"。否则它只是训练 recipe。

---

## 4. 关于"最小完备集"的结论（重要措辞陷阱）

### 不要去"证明"最小完备集 —— 跑题且必输。

"完备 (complete)" 是数学/形式化承诺词。一旦写进 claim，reviewer 会问三个答不出的问题：

1. **完备性相对于什么全集？** "所有可能的细粒度编辑评分能力"这个空间没有形式化定义 → 无法证明覆盖 → claim 破。
2. **最小性怎么证？** 严格最小性要证"去掉任意一个工具，存在某任务做不了" → 组合论证包袱扛不起。
3. **为什么是这几个？** 只要 reviewer 举出一个覆盖不了的编辑类型，"完备"就死。

这是 over-claim 招致的自杀式攻击面，和 self-evolving 那个坑同构：**承诺了形式化性质，却只能给经验证据。**

### 该证的不是"完备"，是三条经验性质：

- **充分性 (sufficiency，替代"完备")**：在 benchmark 上，这组工具组合覆盖 X% 的评分 case。经验覆盖率，非完备性证明。
- **不冗余 (non-redundancy，替代"最小")**：leave-one-out ablation，去掉任一工具，某维度人类相关性/下游增益显著掉。
- **组合涌现 (compositional gain)**：N 个原子工具能处理的 case 数 >> N。画"工具数 vs 覆盖 case 数"曲线，证明组合带来超线性收益 —— 这才是 "less is more" 的实证内核。

### 落地：改两个词

- 标题/正文 **"最小完备集" → "紧凑充分工具集 (compact & sufficient toolset)"** 或 "最小充分工具集"。
- "完备"的直觉可留在 motivation/intuition 段当叙事，但**任何 claim 句都不出现 complete/完备**。

### 会增强说服力（前提：做成 ablation 而非定理）

- leave-one-out + 组合曲线两张图，是消掉"prompt engineering pipeline"指控的**第二道证据**（第一道是 H3）。
- 证明工具集是被**实验筛选**出来的，不是拍脑袋堆的。
- 顺手支撑主 claim：工具取舍和 SOP 经验取舍走**同一套门控**，方法论内部自洽。

---

## 5. H4 工具集 ablation 协议（待展开 / 讨论点）

> 这一节是留给多模型讨论细化的骨架。

1. **工具全集怎么列**：枚举当前 v5/MPF 里所有原子工具（Detector ROI、Haar、Classifier、Router、Judge 各子能力…），去重成"原子能力"清单。
2. **leave-one-out 指标**：每去掉一个工具，测 (a) 每维度人类相关性下降，(b) 下游过滤增益下降。二者任一显著掉 = 该工具不冗余。
3. **组合曲线怎么画**：横轴 = 启用的工具数 k（从 1 到 N，可按贪心加入顺序或随机子集平均），纵轴 = 覆盖的评分 case 数 / benchmark 准确率。展示超线性段 = 组合涌现。
4. **充分性覆盖率**：全集 N 个工具在 benchmark 上覆盖 X% case，剩余 (100-X)% 归为已知盲区（诚实列出，如 subtle-smile ROI 粒度、Haar-on-stylized 盲区）。

---

## 6. 必引 / 必比 baseline（novelty 拥挤，须正面 differentiate）

- **VIEScore** —— LLM-as-judge 同时做 generation + editing 细粒度打分。最贴的必引/必比 baseline。
- **Self-Rewarding / Agent-as-Judge** —— "评估器自我改进"一类。
- **Voyager 式 skill library** —— "最小工具集 + 组合释放能力"与之高度同构，须区分。
- **reward model 做数据过滤**（PickScore / ImageReward / HPS）—— H3 的直接对照组。

---

## 7. 需要合作者/其他模型拍板或压力测试的开放问题

1. framing 里 "human-efficient" 是否已经足够，还是要更强调 active-learning 的采样效率（多少人工换多少性能）？
2. H3 下游实验的下游模型选谁、预算怎么锁"同等"（同数据量？同步数？同 FLOPs？）—— 这是命门实验，协议必须无懈可击。
3. curriculum（小-细 → 大-粗 → 回验）到底能不能给出 "> flat 训练" 的证据？给不出就降级为 recipe 描述。
4. §5 组合曲线用"贪心加入顺序"还是"随机子集平均"更有说服力、更不易被质疑 cherry-pick？
5. editing 主 / generation 泛化的比重：generation 侧只做一个 proof-of-transfer，还是要做到和 editing 同规模？
6. 目标 venue（评估类工作，ICLR / NeurIPS D&B track / CVPR？）—— 影响 benchmark 规模与写法。

---

## 8. Novelty-check 结论与 framing 调整（2026-07-23，gpt-5.4 xhigh 两轮）

### 分数（⚠️ 双轴，别混）
- **机制新颖度轴（method-paper 尺子）**：初判 4/10 → 加"低人工×高保真"前提 → **5.5/10**（证据全齐 6.5）。校准正确，不是 mean。
- **NeurIPS E&D / benchmark 接收轴（这才是本工作该用的尺子）**：
  - (i) 跨专家盲标一致性 + (ii) 下游专家档过滤胜出 **都落地** → **7.5–8.0/10，接收概率 55–70%**（前提：submission 时 artifact 已发布可用）。
  - 只有 (i)、没有 (ii) → 6.3–6.8/10，接收概率 25–40%（borderline）。
  - 只有 (ii)、没有 (i) → reviewer 不信前提。
- **核心 recalibration**：5.5 是 novelty 分不是接收分。benchmark 论文（GrowLoop/EditReward/PICABench 机制都不新）不靠机制新中稿，靠 evaluative failure mode 重要 + 证明严谨 + artifact 可用。**别再优化机制新颖度，去优化专家一致率 + 下游增益两个数。**

### 本 venue 的贡献分工（Codex 明确，采纳）
- **finding 扛论文**：存在大的、可复现的 expert-only reversal band；现有监督全漏；漏掉它改变下游训练决策。← 头条。
- **regression-gated / axis-guarded 蒸馏方法 扛采用**：降低专家成本、把难跑的专家协议变可复用 scorer、让人愿意用。"极少人工"从 novelty 卖点变成 adoption 理由——这是它该待的位置。

### 变 clear accept 的最小结果集（按优先级，Codex 排序）
1. **【单一最高优先级】盲标多专家一致性** + defect taxonomy + 专家 vs 众包系统性分歧。注意：和专家口头聊"档位大"≠ 盲标 agreement 数字；口头仍是单一信源，顶不掉"一个偏严标注者的私人品味"这个 kill。
2. **等预算下游过滤胜出**：专家档 > 众包档 > 强 automatic baseline，在反映微缺陷的细粒度指标上。
3. 现有评估器在 reversal set 上的**失败分析**（众包 judge / 训练 reward / MLLM judge 漏同一批接缝/光照/identity 微漂）。
4. **发布可用 artifact**（数据+协议+scorer+代码）。E&D track 看重。
5. 低人工成本曲线（Active Learning 卖点）。
- 有 1+2 = strong；1 无 2 = borderline；2 无 1 = 前提没人信。

### 状态更新（2026-07-23 用户反馈）
- gate (iv) 稀有性风险：用户已与 PS 专家沟通，确认 reversal band **很大（15–20%+ regime）**→ 稀有性风险**已清**。
- **【MOTIVATION 已锁定，停止再验证】** 用户高度信任该专家；且项目进程中已独立确认：大公司开源的机器自动标注结果存在大量错误、标注偏粗。"精细标注重要 + 现有粗标注不可靠"作为前提**定案，不再讨论**。后续所有讨论转向"如何把工作本身做强"，不再回头论证 motivation / novelty。
- 仍未测（转为**建设任务**而非验证任务）：(i) 跨专家盲标一致性数字、(ii) 下游迁移增益、(iii) 可发布 artifact。这些是从 borderline 抬到 clear accept 的关键交付物。

### 必须放弃的说法
- ❌ **"空象限 / 别人只用众包·pairwise，只有我高保真"** —— 当前文献下为假，写进去会被一枪打死。
- ❌ "self-evolving rubric"、"minimal toolset discovery" 当头条 —— 地盘已满（GrowLoop / Ratchet / AutoRubric-T2I）。
- ❌ "下游过滤能提升模型" 当新发现 —— EditReward 已做过。降级为"冻结 judge 在**等量人工预算**下追平训练型 reward"。

### 可辩护的窄 framing（采纳）
> 现有编辑评估器验证所用的监督信号仍然太粗（MOS / ranking / task-specific）；**没有前作证明存在一个"跨专家可复现的 PS 级微缺陷档位"，且该信号能迁移成下游过滤增益**。regression-gated / axis-guarded 更新只是达到该档位的**低人工手段**，不独扛 novelty。

### 命门：go/no-go 预检（投入前先跑，最便宜）
1. 3–5 个**最强**编辑器采 200–400 输出；2. 只取 preservation 敏感任务（人脸/产品文字/带阴影反射的移除/重打光/局部插入）；3. 预筛到"粗判已打高分或打平"的 case；4. 2 位 PS 专家标"胜负是否主要由微缺陷决定"+ 缺陷类型；5. 算 **expert-only reversal rate**。
- **< 5–10%** → 档位太稀有，别以它为中心。
- **15–20%+** 且能驱动下游增益 → 故事成立，投入。

### 四道证据门槛（决定最终分）
- (i) 2–3 PS 专家盲标、彼此高一致 ← 硬门槛，崩则全崩 → 5 分
- (ii) 专家 vs 众包**系统性**分歧（非随机）
- (iii) 分歧集中在**可命名缺陷**（接缝/局部重光失配/identity 漂移/边界渗色/阴影反射不一致）→ 建固定 defect taxonomy → 5.5 分
- (iv) 专家档过滤 > 众包档过滤（细粒度指标）→ 6~6.5 分

### Active Learning / Curriculum / 下游微调 三点的定位（用户 2026-07-23 提出）
- **Active Learning（"N=100 次人工归因 → X% 保真"效率曲线）**：把 claim-2 从增量抬成核心。**必须加对照臂**：同人工预算，归因驱动定向修复 vs 多标 pairwise / 多调 prompt，我们更快到高保真。无对照 = 好看的工程图。
- **Curriculum（小-细→大-粗→回验）**：默认只能当 ablation。要成贡献须证 "> flat 训练"，且与 GrowLoop rubric-case co-evolution differentiate。
- **下游微调证明**：最强牌，但 anchor 被 EditReward 占。重定义为"冻结 judge 等预算追平训练 reward"，与 less-is-more 自洽。

### 新增必比 / 必引 baseline（Codex 挖出，原 §6 未覆盖）
- **EditReward** (2509.26346) —— 20 万专家偏好数据 + 过滤提升 Step1X-Edit。最危险，直接抢下游 anchor。
- **EditScore** (2509.23909) —— benchmark→reward→RL 全链路。
- **PICABench** (2510.17681) —— 物理真实局部效果 + region-level 人工标注。
- **TIEdit / EditProbe** (2603.19775) —— 20 专家。
- **GEditBench v2** (2603.28547) —— 专家标注偏好对，visual consistency。
- **FED-Bench** (2603.29697) —— identity-preserving 细粒度人脸编辑。**与本项目人脸方向正面重叠，必查。**
- **HP-Edit** (2604.19406) —— 每子任务 50–100 人工评分 triple 自举 scorer。**与"极少人工"正面撞，必 differentiate。**
- **UniEditBench** (2604.15871) —— cost-effective 蒸馏评估器。
- Human-Aligned MLLM Judges (2602.13028)、GrowLoop (2605.28882)、Ratchet (2605.22148)、AutoRubric-T2I (2605.17602)、VIEScore (ACL 2024) —— 见 §6。

### 待核实
- 2602.13028 的 "25 众包/5 投票" 特征未经 Codex 独立核实，勿把论证建在这一条上。

---

## 9. 定位纠偏（2026-07-23）：这是 scorer/pipeline 工作，不是 benchmark，核心用途是 DATA SELECTION

**产出物链条**：打分 rubric/agent（核心产出）→ 用它做 data selection（用途）→ 过滤数据训下游模型涨点（价值证明）。
- **不是**造一个数据集让别人刷。专家标注在这里是**监督/校验信号（手段）**，不是对外交付的 benchmark（非 contribution）。
- 专家校验的一小批 case = 内部工具，用来 (a) 调准 rubric，(b) 报告 rubric 的 precision/recall。

### 四贡献结构（用户 2026-07-23 定）+ 排序风险提醒
1. **打分器本身**（scorer/agent artifact）
2. **主动学习 + 持续学习构建 rubric 的方法论/pipeline**
3. **data selection 效果**（过滤数据训下游涨点 vs CLIP/PickScore/ImageReward/HPS/VIEScore）
4. **消融 + 与人工打分对比**（证明 agent 判分更接近人）

**⚠️ 排序风险（如实记录，非重翻 motivation）**：contribution 2 落在 Codex 打 5.5 的拥挤区 —— GrowLoop = human-seeded 自进化 rubric（≈持续学习构建 rubric），Ratchet = 持续学习 + 抗回退 skill library。若把 contribution 2 当**并列头号新颖点**去打，reviewer 会拿这两篇怼"机制不新"。

**采纳的定位（四贡献全留，调"谁扛什么"）**：
- **头号价值锚 = contribution 3（data selection 涨点）** —— 别人没闭环，reviewer 最买账，扛新颖度。
- **contribution 2 的写法** = "使 scorer 在极少人工下达到并**维持**专家档保真的机制"；区分点用 **regression-gated 抗回退 + axis-guarded 多目标**（GrowLoop 有 consensus-gate 但无 per-dimension 护栏；Ratchet 在 coding agent 不在 scorer）——**用"别人没做的具体控制动作"区分，不用"我做主动/持续学习"区分**（后者必撞车）。扛"delta + 采用性"，不扛概念新。
- contribution 1、4 = 必备支撑。
- **人工效率曲线**（"N 次专家归因→X% 保真"）= contribution 2 的**证据**（证明主动学习省人工），**非独立头条**。带对照臂：同预算，归因驱动修复 vs 多标 pairwise / 多调 prompt。

### editing / generation 主次（已定 2026-07-23）
- **editing 为主**（rubric_learning_v5）。generation 后续做迁移；generation 打分现状准确率 70%+、召回 90%+，是现成的 proof-of-transfer 正面证据。

### ⚠️ 与 GrowLoop / Ratchet 的区分：别走"动态 vs 静态"这条死路（2026-07-23 核实）
用户初拟区分"它们静态/固定 rubric，我动态可进化+回退" —— **两条事实错误，写进 related work 会被读过原文的 reviewer 当场打穿**：
- ❌ "GrowLoop 没用/固定 rubric" —— 错。GrowLoop 就是 rubric-based，heuristic-learning loop 在优化文本 rubric。（Ratchet 确非 rubric，是 skill library，这条对 Ratchet 成立）
- ❌ "它们静态、我动态可进化" —— 错。GrowLoop 全称 "**Self-Evolving** Conversation Evaluation"，Ratchet 全称 "**Self-Evolving** LLM Agents"。动态/持续进化是**它俩的卖点**，不是区别。
- ❌ "进化失败就回退是我的功能" —— 撞最狠。Ratchet 的 **Proposition 1 non-divergence**（cap+retirement 保证不掉到 no-skill 地板）就是形式化的回退保护。
- ✅ domain 差异（对话/代码 vs 图像编辑）真但弱，只能辅助。

**真正站得住的 delta（下沉到别人没做的具体动作）**：
1. **axis-guarded per-dimension 回退**：GrowLoop 是整体 consensus-gate，**无** per-dimension 护栏；你是"聚合持平但 must-preserve FPR/某类召回一掉就回退"。真 delta。
2. **held-out 大规模验证上显式 accept/reject 门控**（vs GrowLoop 的 heuristic revision）。
3. **闭环到 data selection**：两篇都不做下游过滤。**唯一别人没闭环的，是真头条。**
4. **PS 级微缺陷粒度**：两篇够不到像素级缺陷。
→ 区分用"per-dimension 护栏 + 下游 selection 闭环 + PS 级缺陷粒度"，**不用"动态 vs 静态"**。

### 最硬的一条分界：反馈信号来源（2026-07-23，用户 #3 的鸡生蛋问题扶正）
三篇的反馈信号本质不同：
- **Ratchet（代码）**：反馈 = 测试过不过 = **可验证 reward**（0/1 客观，无需人）。
- **GrowLoop（对话）**：反馈 = LLM judge consensus-zone 一致率（LLM judge 已能逼近 human-likeness 判断，故敢自动）。
- **本工作（PS 级编辑）**：**不存在可靠自动验证器** —— 因为整篇前提就是"现有自动打分器够不到这个保真档"。用户实测：用自动打分模型做反馈 → scorer 本身不达标 → 指导的 rubric 写不对 → 在某处**反复震荡**。

**关键论证（正面写，不藏不道歉）**：human-in-the-loop 不是实现退路，是**逻辑必然** —— 在"无可靠自动验证器"的高保真档做蒸馏，自动反馈必然因 scorer 不达标而震荡（用瞎子指导瞎子）。这是 finding（现有 scorer 够不到）的直接推论。Ratchet 有可验证 reward、GrowLoop 有够用 LLM judge，故能自动；本工作没有，故**必须人工归因**，并用效率曲线证明人工成本极低。
- **动作项**：把"自动反馈震荡"做成一张 **ablation 图**放进论文，作为"为什么必须人工"的证据（非黑历史）。

### 区分性精确化（替换用户初版四条；"演化协议"危险，易撞 GrowLoop self-evolving）
| 用户说法 | 防弹版 | 扛什么 |
|---|---|---|
| data selection | **下游 data selection 闭环**（两篇都不做） | **头号新颖度锚** |
| 验证协议 | **held-out 大规模 accept/reject 门控 + axis-guarded per-dimension 回退** | delta（具体动作）|
| 演化协议 | → **人工归因驱动的蒸馏**（无可靠自动验证器，domain 逼出的必然；非 "self-evolving 概念"）| delta + 采用性 |
| 评判粒度 | **PS 级微缺陷粒度**（两篇够不到像素级）| 支撑 finding |
→ 一句话区分性 = **下游 selection 闭环（头号）+ per-dimension 护栏门控 + 人工归因蒸馏（domain 必然）+ PS 级粒度**。

### 「人工归因蒸馏」的具体展开：监督升级阶梯（2026-07-23 用户描述）

> 保留上面的旧称呼「**人工归因蒸馏**」；这里补充它的实际形态和一个新说法，方便日后对照认读。旧称是这一节的**简称**，下面的阶梯是它的**详细定义**。

**新说法（定义）**：**plateau-triggered supervision escalation（plateau 触发的监督升级）** ——
每当 loop 迭代几次不再提升（plateau），就把监督**升一级**：监督粒度往上走，同时人的角色从「作者(写)」退化为「校验者(看)」，人工边际成本反而下降。旧称「人工归因蒸馏」= 这整个阶梯的简称。

**当前已走到的层级（用户实况）**：

| 层级 | 监督形式（粒度 ↑） | 人工角色（成本 ↓） | 触发条件 |
|---|---|---|---|
| L0 | pass/fail 二元标注 | 人**写**标签 | 起点 |
| L1 | 判断原因；agent 分析拆解「未考虑的角度」 | 人**写**原因 | L0 plateau |
| L2 | agent 给各维度「观察 / 推理 / 打分」 | 人**校验**（不再写） | L1 plateau |
| L3 | **ROI grounding**（agent 给出做判断的区域，裁给模型看细节）+ 各维度观察/推理/打分 | 人**校验** | L2 plateau ← **现在在这** |
| L4+ | 大循环 / 小循环 / 更细致的循环 | 待定 | 未来 |

**两个轴反向移动 = less-is-more 的实证内核**：常规「监督越细 → 人越累」被倒转为「粒度↑ 同时 人工成本↓（作者→校验者）」。这是「极少人工够到高保真档」的**具体引擎**。

**L3 的 ROI grounding 是技术钩子，不只是标注流程**：现有 scorer 够不到 PS 级档，一个直接原因是它们**在整张图上判分、有效分辨率不够、微缺陷看不见**。把判断依据的区域裁出来喂模型 → 模型才**感知得到**接缝/局部光照/identity 微漂。这把 method（ROI grounding）和 finding（别人为何漏）用**同一机制**串起来：别人漏不是模型笨，是没把 ROI 送到模型眼前。值得单独写。

**定位与写法**：
- 仍属 **contribution 2（method / 采用性）**，不抢头号；头号仍是 contribution 3（data selection 闭环）。
- 让**效率曲线从一条变一族**：每层一条「人工量 vs 保真」曲线，升级点 = 当前层边际收益到顶。
- **诚实提醒（概念有邻居，勿当头条）**：rationale-based / variable-cost active learning、human-verifies-AI-reasoning 都沾边。正确用法 = 做成一张 **Pareto 图** ablation：全程最细（L3 起步）人工爆炸不划算 / 全程最粗（L0）保真到顶即停 / **按需升级（本工作）在(人工成本, 保真)上 Pareto 最优**。有图则是贡献，无图只是流程描述。
- ⚠️「escalating annotation granularity」这一条**尚未做定向 novelty check**（用户暂缓）；日后若要正面主张，需专门查 rationale-based active learning 近作。

### 两类人工动作 / 两道串联闸（2026-07-23）：判断层 vs 实现层

用户补充：人工有时不是标 case，而是**检查一条更新的 SOP/tool 是否被正确落实**。判断 = 有用，但**必须和标注分开**，否则变噪声。

| | 动作 A：判断层 | 动作 B：实现层（新增澄清） |
|---|---|---|
| 人在干什么 | 判 case 对错 / 归因 / ROI 校验（L0–L3 阶梯） | 检查一条 SOP/tool 更新**是否被正确落实** |
| 验证什么 | rubric 的**判断标准**对不对 | rubric 的**代码/实现**改对没改对 |
| 类比 | 「这道题该判几分」 | 「照答案改代码，有没有改错行」 |
| 归因桶 | GT错 / SOP错(判断层) / judge错 | **SOP错(实现层) / tool错** |

**为什么混着 = 噪声**：性能下降时，regression-gate 分不清是「经验本身错(判断层)」还是「经验对但代码写错(实现层)」。两者处理相反：
- 判断层错 → 回退这条经验，别再进 SOP。
- 实现层错 → 经验**是对的**，只是没落实好 → **修实现后重试**，不该丢掉经验。
- 不分则会把「本来对、只是实现 bug」的好经验**误当坏经验回退掉** → 信号污染，pipeline 学得更慢甚至震荡。呼应 memory `feedback_semantic_bug_vs_strict`（系统性错位先查语义/实现，别先归为「过严」）——动作 B 就是这条 feedback 的操作化。

**技术方案定位**：命名 **update fidelity check（更新落实校验）**，属 pipeline 的**执行层门控**，与 regression-gate（判断层门控）**串联**：
> 提出经验 → **动作B：实现校验（便宜）** → 大规模 regression 验证（贵）→ accept/reject。
- 实现校验通过 + 性能降 → 真·经验错，回退（**干净信号**）。
- 实现校验没过 → 实现 bug，修了重跑，**不消耗 regression 判决**。

**写进论文的价值**：让四分归因**可分离**（SOP判断错 vs SOP实现错）。reviewer 问「你怎么保证归因准」，这道前置校验就是答案之一。

---

## 10. 科学问题与章节结构（2026-07-23）：协议如何写成正文而非操作手册

**核心原则**：同一段协议，写成「我们做了哪些步骤」= 工程流程（附录料，不加分）；写成「一个正确的协议必须具备 X，否则会 Y，我们证明 X 必要」= 可证伪主张 + 证据（正文贡献）。**差别只在于协议前面挂没挂一个科学问题（RQ + 零假设）。** 两个协议都进正文，但每个必须先有 RQ，协议只是"回答 RQ 的手段 + 证据"。

### 三条科学问题（带零假设）

**RQ1（验证协议 → 全篇 scientific anchor，最强、最干净）**
> 聚合人类一致率（aggregate agreement）是不是更新编辑评分器的**安全验收标准**？
> - **H0**：聚合一致率不降 = scorer 没退化。
> - **主张**：H0 为假 —— 聚合可持平/上升，而 preservation-critical 维度（must-preserve FPR、某类 edit 召回）在**同一次更新里退化**。故 **axis-guarded per-dimension 门控是必要的，非可选**。
> - 为何强：不是"我们提出一个门控方法"，而是"**现有通用验收标准在这个 domain 是错的**" —— 关于评估方法本身的**负面发现**，D&B track 最吃。可量化：直接测"贪心聚合门控通过、但 axis 退化"的 case 占比。

**RQ2（演化协议 = 监督升级阶梯 → 支撑性，不当头条）**
> 高保真评分器能否在**次线性人工成本**下蒸馏 —— 只在 plateau 时才升级监督粒度？
> - **H0**：达到保真 X，人工成本随粒度固定线性增长。
> - **主张**：按需升级（plateau-triggered）在 (人工成本, 保真) 平面 **Pareto 支配**固定粒度监督（全程最细 / 全程最粗）。
> - 证据 = 那族效率曲线 + Pareto 图。⚠️ 概念有邻居（rationale-based active learning），**不当头条**，答案是一张 Pareto 图。

**RQ3（update fidelity check → 防守型，可并入 RQ1 方法小节，不单列）**
> 错误归因能否干净分离（判断层错 vs 实现层错）？
> - **主张**：前置实现落实校验让 regression-gate 收到干净信号，否则好经验被误回退。回答 reviewer "你怎么保证归因准"。

### 章节骨架（协议躺在哪）

```
3. Method
   3.1 问题设定 + 记号（M/P/F、per-dimension 指标定义）
   3.2 验证协议 = 门控（回答 RQ1 的机制）
       - axis-guarded accept/reject on held-out
       - update fidelity check（两道串联闸，一句带过，细节进附录）
   3.3 演化协议 = 监督升级阶梯（回答 RQ2 的机制）
       - L0→L3 阶梯 + ROI grounding
4. Experiments
   4.1 RQ1: aggregate-gate vs axis-guarded gate   ← 全篇 scientific 命门
       证据：贪心聚合门控下的 per-dimension 退化率
   4.2 RQ2: 按需升级 vs 固定粒度  → Pareto 图
   4.3 下游 data selection（头号价值锚，contribution 3）
   4.4 与人工打分一致性 + 消融
```

**关键摆位**：3.2/3.3 只写"机制是什么"，把"机制为什么必要"的证明全部推到 4.1/4.2。**协议的描述（Method，短）与协议的辩护（Experiments，是 RQ 答案）分开** —— 这一分，工程就变成科学。

### 必避陷阱
- **别把两协议并列成两个 headline claim**：演化协议撞 active-learning 邻居，验证协议的"regression 回退"撞 Ratchet non-divergence，并列则互相稀释。
- 正确姿态：**RQ1（聚合一致率是坏标准）= scientific headline**（别人没说过，最干净）；RQ2/RQ3 = 支撑性，扛"可用/可信"，不扛新颖度；真正价值锚仍是 4.3 data selection 闭环。

---

## 11. 形式化与更新协议的机制（2026-07-23 多轮讨论固化）

> 定位先说死：本节所有形式化都是**支撑性/澄清性**的 —— 用来证明 method 不是拍脑袋、有理论兜底、人工次数有上界。**headline 永远是 data selection 闭环 + RQ1 聚合门控负面发现**，理论不当头条（数学上初等，高调摆会被"这不就是单调收敛定理"稀释）。

### 11.0 论文骨架：仿 Ratchet，不仿 GrowLoop
- GrowLoop = 描述型（Method 描述架构 → Experiments 证明"它 work"，无 RQ）。Ratchet = 设计规范 + **对抗式自我拆解**（Experiments 逐个 ablation 测哪个组件 load-bearing，甚至推翻自己 Method 假设）。**Ratchet 的姿态 = §10 定的姿态**，故仿 Ratchet。
- Ratchet 四 contribution 标签 → 本工作映射（**把 Theoretical 格换成 Finding 格**，避免硬造定理撞 non-divergence）：
  - Thesis：聚合一致率是坏验收标准（= RQ1）
  - Empirical：data selection 下游涨点（头号价值锚）
  - Mechanistic：axis-guarded 门控 / 升级阶梯哪层 load-bearing（消融）
  - **Finding（替换 Theoretical）**：PS 级微缺陷档位存在、可复现、下游买单
- 两处必抄 Ratchet：(a) Related Work 放一张 **design-axis 对比表**（把 §9 四条区分 vs GrowLoop/Ratchet/EditReward 可视化）；(b) Experiments 敢拆自己（诚实 ablation，如"哪层升级性价比不高"）。
- Method 用 **Ratchet 骨架 + GrowLoop 的 Algorithm box**（验证协议、升级阶梯各一个伪代码框）。两者不冲突。

### 11.1 轻量单调收敛命题（放 Method 3.1，半页 Proposition，服务 RQ1）
记号：skill 空间 S；维度 d=1..D，per-dim 准确率 a_d(s)；目标 p。更新算子：人工归因产出候选 s'。

**假设（全部明示，不写 always）**：
- **A1 (Realizability)** = 用户原「一定能找到 skill 达到 p」→ **降为假设**：∃ s*, ∀d: a_d(s*) ≥ p。证不了（取决于 SOP/tool 空间表达力），**明示 + 经验事后验证**（PAC 式）。⚠️「一定/always」= §4 complete 同类陷阱。
- **A2 (可靠验证)**：a_d 在大规模 held-out 近似精确测量，误差 ε（= regression-gate 用大验证集的理由）。
- **A3 (人工进步条件)**：当 min_d a_d(s) < p，人工归因能产出 s' 使 ∀d a_d 不降、且 ≥1 欠缺维度严格 +δ。**← 这条就是"为什么必须人工"**。

**axis-guarded 接受**：仅当 ∀d: a_d(s') ≥ a_d(s) 才接受（任一维度退化即回退）。

**命题（单调收敛）**：A1+A2+A3 + axis-guarded 下，{a_d(s_t)} 每维单调不降、上界 1 → 收敛；每步 ≥δ → 有限步达 min_d a_d ≥ p（**顺带给出人工干预次数上界 → 接效率曲线**）。

**分离结果（= RQ1 的负面半边，headline）**：仅聚合门控下，可构造实例使被接受序列振荡（两维拉锯：修好 A 打坏 B 但聚合仍升 → 被接受）→ min_d a_d 永远 < p。**用户的"自动反馈震荡"失败实验 = 这个分离的真实数据实例**（缺 A3 → 不收敛）。

**为何不撞 Ratchet Prop.1**：Ratchet = non-divergence（不掉地板下，概率界，Hoeffding+无偏估计）；本命题 = convergence（爬到 p，确定性，单调有界）。**不同对象、不同证明工具、不同假设**。且本工作**不引用/不改造** Ratchet 定理（假设不匹配：人工反馈非 i.i.d./有偏/粒度漂移，三条假设一条都不满足 → 硬套会被打）。

### 11.2 三条诚实风险（理论审稿人必打，主动交代）
1. A1 是假设非定理 → 写「under realizability, validated empirically」。
2. A3（人工总能修）理想化 → 若人工修不了，收敛到"最佳可达"而非 p，用效率曲线经验支撑。
3. A2 噪声破坏严格单调 → 有噪声时单调只到 ε 级；大 held-out 压小 ε。

### 11.3 per-dim 单调 ≠ 联合有保证（用户纠正，收回旧 corollary）
- 旧错误 corollary：「每维不降 → 自动不掉地板下」。**错**。10 维各 90%，联合正确率下界 = union bound 1−D(1−p)，D=10,p=90% 时 = 0，无用；且 count 单调推不出联合单调（修好 case4 打坏 case3，count 不变但交集缩水）。
- **修法（反而更强）**：axis-guarded 非发散**只对放进 guard 的量成立**，guard 外的派生量（联合等非线性函数）不受保护。**在乎联合就把联合放进 guard**（按构造单调，不用证）。
- **RQ1 从单向升级为双向负面结果**：只 guard 聚合 → per-dim 退化；只 guard per-dim → 联合/交互退化。**没有任一单层 guard 充分；必须 guard 全部在乎的量**。GrowLoop/Ratchet 是标量 metric，不存在"guard 哪些量"问题 → 这是本工作多维/M-P-F 结构独有。
- **代价（诚实旋钮）**：guard 越多 → 约束越多 → 可行更新区越小 → A3 越难成立、δ 越小、步数越多 → 人工次数上界越大。「guard 集大小 = 保证强度 vs 收敛可行性」权衡，做成曲线。

### 11.4 人工 = Pareto 改进 oracle；两种卡住
- axis-guarded 接受 = 只接受 Pareto 改进；「回退了不更新」= 拒绝非 Pareto 候选。人工在某维退化时重新拆解找"不伤别的维还能进步"的改写 = **人工手工搜索 Pareto 改进方向**。A3 精确含义 = "存在 Pareto move **且**人工能找到它"。
- **两种卡住必须分**：① Pareto move 不存在（真 trade-off，A1 联合不成立）→ 救不了，收敛到前沿而非 p，诚实 limitation；② move 存在但人工没看出（A3 操作失败）→ **可救，正是 L3 ROI grounding 用武之地**：越往阶梯上走 ② 越少，A3 越成立。**升级阶梯 = 在 operational 层把 A3 兜住的手段**（不只是省人工）。
- 门控只保证单调（monotone），**不保证进步**；进步全靠 A3。A3 是"能否收敛到 p"的唯一发动机，写死。

### 11.5 回退信号的因果分解：D 前置闸 → A/B/C
回退是信号，但解读前**必须先排 D**：
- **D (judge 错 = 模型抖动/幻觉)** = 测量污染，**前置闸**。不排 D 会去追不存在的盲区（空转）。D 早在四分归因的"judge错"桶里。
- 治理 D：最强模型压幻觉(bias) + 大验证压抖动(variance，均值~1/N) + **GT 反查检残余**（GT 是 D 之外的独立标尺，GrowLoop 没有这把尺，只能靠 consensus）。目标 = 让回退因果集中到 SOP/tool 本身（用户原话"让主要影响因素变成 sop/tool"）。
- 排 D 后三分（GT 可信下）：**回退 ⟺ 当前特征拆解 unfaithful**（拆解若能完整表达 GT 依据，agent 不会在"看不见的维度"踩雷）：
  - **A 拆解不忠实**：有盲区 → 细化拆解（前进）。
  - **B 真 trade-off**：拆解已充分，冲突真实 → 停机，接受回退。
  - **C 人没看见**：盲区在但人认知/精力有限 → 被迫回退，但非本质不可能。
- **停机准则**：细化后不再回退 = 曾是 A；反复细化仍回退 = 判 B。**C vs B 有限步内无法严格区分**（诚实 limitation）；方法价值 = 用多层拆解 + ROI grounding 把 C 尽量转 A，剩余归 B。
- δ（回退阈值）= 噪声鲁棒 vs 灵敏度旋钮：高 → 抗噪但放过真小退化；低 → 抓小退化但被 D 频繁误触发。诚实做曲线。
- **RQ0（faithfulness，深化 RQ1 的机制解释，非 headline）**：rubric 特征拆解是否 GT 判断的充分表示？回退 = 不充分的可观测证据，驱动细化。⚠️「faithfulness/sufficiency of explanation」在可解释性/充分统计量/rationale learning 有大量前人 → 当机制深化用，不当 headline。

### 11.6 单处更新（single-edit）= credit assignment 的前提
- **理论设定写死**：每轮恰好一处原子改动 + 完整验证 → **回退 ⟺ 就是这处坏的**（双射，归因无歧义）。credit assignment 退化为恒等映射，单调命题每步原子化，A3 = "找一个 Pareto 改进的单处 move"。
- **改 2 处 = 实现层妥协**：独立的 2 处 ≡ 共用一次验证的两个单步，只省验证次数、不动任何命题 → 附录一句话。**前提：打包的多处必须判断上独立**；回退无法归因时退回逐处单测。
- **耦合多处 ≠ 日常更新**：归**显式成组消融**（experiments），这正是"组合涌现"的观测手段。**分工**：日常小步保归因（method）；组合/交互效应靠成组消融（experiments）——小步单改恰恰测不出涌现，不能一刀切掉成组测试。

### 11.7 加分布内样本 = plateau 证伪测试
- 表观 plateau 有两类：**真 plateau**（拆解已 faithful / 到真 trade-off B，加样本无用）vs **假 plateau/样本饥饿**（盲区存在但触发它的 case 在小样本里太少 → 误判无盲区，加同分布样本能激活盲区）。
- **停机升级**：提升不动 → 加分布内样本 → 又提升 = 曾假 plateau；仍不动 = 真 plateau → 才进 A/B/C。防审稿人"你怎么知道不是数据不够"。
- ⚠️**"分布内"必须显式约束**：样本偏出训练分布 = 悄悄改任务，提升不算数、测试集未必兑现。需（哪怕粗的）分布内检验，否则是过拟合测试分布的后门。
- 接 point-5 上界：固定分布内盲区有限 → 加样本能激活的盲区有限 → 收敛 + 人工次数有界；**不引入新领域/OOD 则人工量有定数**。

### 11.8 SOP 分层 = 门控内的守恒型候选更新（用户纠正，收回"需额外过闸"说法）
- 分层不是游离的结构重构，其**触发条件本身就是"SOP 太长导致性能下降"** → 它就是门控内又一个候选更新，与"加 rule/改 tool"同构。
- **自动被 axis-guarded 管住**：分层后不损失表现（≥，允许持平）才接受，损失就不分层 → 不需要任何豁免。
- 特殊性：成功标准是"**表现守恒(≥)**"非"提升"，正落在门控"允许持平"侧。判定"是否损失"复用 A2 大验证 + δ（D 类噪声处理原样适用）。
- 方法层写一句："扁平 SOP 过长损害性能时重构为分层，要求重构不损失任何 guarded 维度表现"——**分层动机（控复杂度保人工可校验 + 层级=组合表达，是 §5 组合原则在 SOP 侧的镜像）进 method；怎么切文件进附录/不写**。

### 11.9 待办：定向查新（用户点头后才做）
- 目标 claim：**axis-guarded monotone-acceptance convergence + faithfulness-driven feature refinement**（纯理论/机制 claim，非 finding）。
- **框定问题（别让它评"论文新不新"，只问撞没撞 + 撞了引谁）**：(a) 有无**完全相同**的 convergence/faithfulness 结果已发表（事实指认，需去核原文）；(b) 若只是"已知套路组合"，具体哪些套路（monotone/Pareto-improving acceptance、rationale-based refinement）→ 引用做 positioning 即可（不影响当支撑用）。
- 预判：大概率回"作为理论不新，是已知套路组合" → **这正好确认摆位正确（当支撑不当头条）**，非打击。
- 处理规矩（用户立）：查新说"新不新"= 可怼（前提可能没吃全）；查新指认"存在某篇 X 做了 Y"= 不怼，去读原文核对。

---

*（本文件为讨论底稿，非最终 proposal。定位 = scorer/pipeline + data selection，非 benchmark（见 §9）。任何进入 claim 的性质承诺，先过 §4 的闸。motivation 已锁定（见 §8），不再回头论证。协议写正文的方式见 §10：先挂 RQ+零假设，描述进 Method、辩护进 Experiments。形式化机制见 §11：全部当支撑，headline 仍是 data selection + RQ1。）*
