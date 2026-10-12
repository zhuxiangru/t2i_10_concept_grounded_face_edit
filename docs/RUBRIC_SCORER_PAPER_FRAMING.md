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

## 12. 标题候选（2026-07-23）

### 原则：标题押 headline，不押撞车词
- **主关键词只能来自**：finding（PS 档位）+ RQ1（聚合门控坏）+ 价值（data selection）。
- **❌ 标题禁用词**（一出现就被归到 GrowLoop/Ratchet/active-learning 堆里）：`self-evolving`、`rubric learning`、`minimal toolset`、`continual/lifelong`、`active learning`、`agent-as-judge`。
- 澄清：contribution 3（data selection）**扛的是价值/命门（回答 So-what），不是新颖度**（新颖度靠 finding+RQ1；data selection 别人 EditReward 做过类似）。finding 提供新颖度，data selection 把它兑现成下游收益，两者咬合才成立。

### 可用关键词（按支柱分组）
- **Finding 组**：`fine-grained` / `micro-defect` / `sub-perceptual` / `expert-fidelity` / `Photoshop-grade` / `preservation-critical`
- **RQ1 组**：`axis-guarded` / `per-dimension` / `beyond aggregate agreement` / `non-regressive` / `regression-gated`（比 self-evolving 安全，描述具体动作）
- **价值组**：`data selection` / `data filtering` / `data curation` / `downstream`
- **载体组**：`image editing evaluation` / `editing scorer` / `MLLM judge` / `human-efficient` / `label-efficient`（比 "minimal human" 安全）

### A. editing-only 标题（当前主定位）
1. **【首选，RQ1+Finding】** *Beyond Aggregate Agreement: Axis-Guarded Distillation of Fine-Grained Image-Editing Scorers*
2. 【Finding+价值】 *What Crowd Labels Miss: An Expert-Fidelity Editing Scorer that Improves Downstream Data Selection*
3. 【less-is-more 初心】 *Label-Efficient Distillation of a Preservation-Aware Editing Scorer via Non-Regressive Updates*
- `axis-guarded` / `beyond aggregate agreement` = 辨识度最高且不撞任何人的词，一出现 reviewer 就知道"这不是又一篇 self-evolving rubric，而是揭示聚合标准有漏洞"。

### B. 纳入 T2I generation 的标题（⚠️ 用上位词，不并列）
- **坑**：`editing and generation` 并列 → 承诺对等深度，但 generation 只做 proof-of-transfer（现状准确率 70%+/召回 90%+，够迁移不够当主贡献），补不齐会被打。
- **解**：用同时覆盖两者的**上位词**，标题够宽但不承诺对等；主次留正文。
  - `text-guided image synthesis`（**推荐**，覆盖 editing+generation，且比 VIEScore 的 "conditional image synthesis" 措辞新）
  - `conditional image synthesis`（标准统称，但撞 VIEScore 标题措辞，用需加限定词）
  - `generative image models`（太宽，不推荐）
1. **【首选】** *Beyond Aggregate Agreement: Axis-Guarded Distillation of Fine-Grained Scorers for Text-Guided Image Synthesis*
2. 【Finding+价值】 *What Crowd Labels Miss: Expert-Fidelity Scoring for Text-Guided Image Synthesis and Downstream Data Selection*
3. 【主次编码进标题】 *Axis-Guarded Fine-Grained Scoring: From Image Editing to Text-to-Image Data Selection*（`From...to...` 天然表达 editing 主 / T2I 延伸）
- **配套诚实约束**：标题用宽上位词，但 abstract/正文明确 "primarily on editing, with T2I generation as a generalization study"。标题的宽 + 正文的诚实两不耽误。

### 建议
主标题押 **`axis-guarded` + `fine-grained (editing) scorer`**，副标题带 **`data selection`**。纳入 generation 时把载体换成 `text-guided image synthesis`。

---

## 13. 为什么是细粒度图像编辑：方法通用但必要性 domain-specific（2026-07-23）

**要回答的 reviewer 问题**："这套 regression-gated + 人工升级 + axis-guarded 是通用方法论，凭什么绑在图像编辑上？" —— 答不好则降级为"a general recipe, demonstrated on editing"；答好则 editing 从"demo 场景"变成"这套方法**唯一必要**的地方"。

**核心论证**：方法确实通用，但在细粒度编辑/生成上是**必要的**，在多数任务上只是**可用的**。差别 = 四个前提在别处往往不同时成立，在本场景**全部同时成立且被逼到极限**。

### 四前提 + 证据状态

| 前提 | 内容 | 为什么 editing 独特 | 证据状态 |
|---|---|---|---|
| **P1 无可靠自动验证器** | 现有自动 scorer 够不到 PS 档 → 自动反馈必然震荡 | 代码有测试(Ratchet 自动)、对话有够用 LLM judge(GrowLoop 自动)；你两者皆无 → 人工是**逻辑必然** | ✅ 已有（自动反馈震荡实验 + 鸡生蛋论证，§11.5 D） |
| **P2 多维且维度间真实冲突** | M/P/F、must-preserve vs must-edit 天然冲突 → 聚合掩盖单维退化 | 标量 metric 任务无"guard 哪些量"问题；你的多维结构逼出 axis-guard | ✅ 已有（M/P/F 结构 + RQ1，§11.3） |
| **P3 错误是感知盲区、可用粒度升级消除** | 微缺陷 = 模型整图分辨率不够没看见 → 裁 ROI 喂进去可救 | 推理/知识型错误给再细观察也没用；你的错误恰是感知型 | 🟡 **假设 + 标注实践经验支撑**（用户标注中已确认，缺受控 ROI ablation；**低风险，可后补**） |
| **P4 高保真档存在且下游买单** | 专家档 vs 众包档有差距，且差距迁移成下游收益 | 众包够好的任务无此档；你的场景 band 大 + 开源自动标注确实粗错 | 拆成 4a/4b，见下 |

### P4 必须拆成三层（避免把共识和命门混为一谈）

- **4a（质量决定上限）** = 行业共识，**不证**。
- **4b-弱（> CLIP/PickScore/HPS 等粗指标）** = 近共识（传统指标区分度弱，学界公认）→ 主实验**走过场**，introduction 一句带过。
- **4b-强（> EditReward/EditScore 等 human-aligned reward model）** = **非共识，主实验命门对照**。EditReward/EditScore **不是弱指标**：2025 专门训练的 human-aligned 编辑 reward，EditReward 已用自己的过滤提升 Step1X-Edit。**赢它们才是把工作从 borderline 抬到 accept 的那个对照臂**；只打 CLIP/PickScore = "专挑弱的打"。

**关键区分（P3 vs P4b 的证据性质）**：
- P3 用户**标注中能确认**（看到裁 ROI 后模型判对）→ 可当假设，低风险。
- 4b **标注中无法确认**（"用专家档筛的数据训出更好下游模型"这个结果在标注阶段根本不发生，只能由下游训练实验生成）→ 不是"缺实验的已知事实"，是"**尚未产生的证据**" → 主实验命门。

### 写作原则（消除时间压力）
- **Introduction 零证明**：四前提在 introduction 全部**只陈述**，配 forward reference 指向各自主实验章节。没有论文在 intro 证明主实验结论。
- 全文层面：P1/P2 已证直接用；P3 明示假设 + 经验支撑 + "ROI ablation 待补"；**4b-强是主实验必跑命门**（等预算对照、细粒度指标、严格度 vs 数据量 trade-off，是最贵/最易错/最不可返工的一环）。

**一句话（可进 Introduction motivation 段）**：
> 我们的协议在方法上是通用的，但每个组件都由细粒度图像编辑的一个内在特性所必需：(P1) 缺乏可靠自动验证器 → 人工在环是必然而非选择；(P2) M/P/F 维度间真实冲突 → 聚合门控不充分，per-dimension 护栏必要；(P3) 错误源于感知盲区 → 升级监督粒度(ROI grounding)可消除；(P4) 专家保真档存在且下游买单 → 极致严格有外部价值。四条同时满足的任务上，这套协议不是可选 recipe，而是唯一可行路径。

---

*（本文件为讨论底稿，非最终 proposal。定位 = scorer/pipeline + data selection，非 benchmark（见 §9）。任何进入 claim 的性质承诺，先过 §4 的闸。motivation 已锁定（见 §8），不再回头论证。协议写正文的方式见 §10：先挂 RQ+零假设，描述进 Method、辩护进 Experiments。形式化机制见 §11：全部当支撑，headline 仍是 data selection + RQ1。标题见 §12：押 axis-guarded/fine-grained/data selection，禁用 self-evolving 等撞车词。方法为何绑定 editing 见 §13：四前提必要性，intro 零证明、4b-强是主实验命门。）*


## 14. 核心前作的精准对位与降维打击 (Positioning vs Ratchet & GrowLoop)

> 这一节明确了在 Related Work 或 Introduction 中如何向审稿人论述我们与 2026 年最新重磅前作（Ratchet 和 GrowLoop）的关系。核心原则：**不能说是“改进（Improvement）”，而应定位为这两篇文章在“高维/物理感知评测领域（High-dimensional & Perceptual Evaluation Domain）”的必要扩展与范式修正。**

### 14.1 与 Ratchet (Self-Evolving LLM Agents) 的关系

*   **Ratchet 在做什么：** 提出了“抗回退（Non-divergence）”理论。证明了只要 Agent 生成技能代码并通过客观测试集（0/1 执行结果）过滤，Agent 就不会越学越笨。
*   **Ratchet 的盲区：** 假定反馈是免费且绝对正确的（如代码编译器）。但在图像编辑打分领域，没有现成的客观编译器，用现成 LLM 会产生错误指导，导致 Ratchet 的 0/1 奖励失效。
*   **我们的扩展/修正（论文话术）：**
    > "While Ratchet provides a theoretical foundation for non-divergent agent evolution through discrete skill libraries, its assumption of an *omniscient objective reward (e.g., code execution)* breaks down in perceptual tasks like fine-grained image editing. We extend Ratchet's non-divergence principle into domains devoid of automatic reward models. By introducing **Plateau-triggered Supervision Escalation** and **Axis-guarded Monotonic Acceptance**, we demonstrate how human-in-the-loop error attribution can serve as the reliable feedback engine that Ratchet assumes, guaranteeing convergence without prohibitive human annotation costs."
*   **白话总结：** Ratchet 靠代码编译器防回退；我们在没有编译器（自动打分器失效）的视觉打分领域，用“轴门控”和“人工监督阶梯”补齐了那个必须绝对正确的反馈环。

### 14.2 与 GrowLoop (Self-Evolving Conversation Evaluation) 的关系

*   **GrowLoop 在做什么：** 提出了基于人类种子的自我进化对话评估。靠大模型自己修改 Rubric，并利用多个大模型的“共识（Consensus / 标量聚合门控）”作为验收标准。
*   **GrowLoop 的盲区：**
    1.  **标量聚合门控陷阱：** 在细粒度图像编辑中，只看“整体共识”会掩盖关键维度（如身份保持）的静默退化（拆东墙补西墙）。
    2.  **缺乏物理定位（Grounding）：** 只改文本 Rubric，无法解决大模型看不清图片像素级接缝/微缺陷的分辨率瓶颈。
*   **我们的扩展/修正（论文话术）：**
    > "GrowLoop pioneers human-seeded rubric evolution for conversational AI, relying on LLM consensus as an acceptance gate. However, we empirically reveal that in high-dimensional perceptual domains, scalar consensus gates are vulnerable to *silent cross-dimensional degradation* (e.g., improving instruction fidelity while collapsing identity preservation). We rectify this by proposing the **Axis-Guarded Gate**, proving that multi-objective monotonic constraints are strictly necessary to avoid limit-cycle oscillation. Furthermore, unlike GrowLoop’s text-only refinement, we introduce **Neuro-Symbolic ROI Grounding** to bypass the inherent visual resolution bottleneck of MLLM judges."
*   **白话总结：** GrowLoop 的“看均分通过”在多维视觉评测中会死，我们修成了“不准偏科的多维独立门控”；GrowLoop 纯文本改不动微缺陷，我们加了“局部 ROI 裁切”赋予大模型视力。

### 14.3 终极防御：独有的 Data Selection 闭环（The Killer Blow）

无论 Ratchet 还是 GrowLoop，都止步于“我们得到了一个更好的 Agent 或规则”，并在内部静态测试集上自嗨。这是本论文最强大的降维打击点：

*   **论文话术：**
    > "Most importantly, whereas both Ratchet and GrowLoop evaluate their success *internally* on static test sets, we close the loop entirely. We demonstrate the extrinsic utility of our learned rubric by applying it as a zero-shot data filter. We prove that down-stream generative models (e.g., LoRA) fine-tuned on data selected by our axis-guarded rubric significantly outperform models trained on data filtered by SOTA models like CLIP, PickScore, and VIEScore under equivalent budgets."
*   **白话总结：** 别人只是优化打分器，我们把打分器拿去当 Data Filter，真的训出了超越 SOTA 的下游大模型，完成了从评估到生成的全闭环。

---

## 15. 理论机制的直觉化解释（数学公式与人话对照）

> 此节用于指导正文 Method 部分的写作。目的在于用“打游戏给角色配装备”的直觉比喻，去无缝映射严谨的单调收敛数学框架，保证理论不枯燥且无懈可击。

### 15.1 记号系统（我们在玩什么游戏？）
*   **数学公式：** 状态空间 $S$；表现维度 $a_d(s) \in [0, 1], d \in \{1..D\}$；目标配置需满足 $orall d, a_d(s) \ge p_d$。
*   **通俗比喻：** 手头有一个游戏角色，$S$ 是装备库（SOP与工具），$a_d(s)$ 是各个维度的面板属性（如辨识度、身份保持），$ec{p}$ 是必须每一项都达标的通关及格线。

### 15.2 轴门控规则（怎么换装备才安全？）
*   **数学公式：** Axis-Guarded Gate：$s_{t+1} = s'_t$ 当且仅当 $orall d, \hat{a}_d(s'_t) \ge \hat{a}_d(s_t)$，否则回退。
*   **通俗比喻（不偏科规则）：** 试穿新装备，只有在这件装备能提升某属性且**其他任何属性都不掉**时才换；如果为了涨 10 分辨识度掉 1 分身份保持，坚决脱掉换回老装备。

### 15.3 单调收敛定理（这样玩能通关吗？）
*   **数学公式：** 在存在单步改进下界 $\delta > 2\epsilon$ 的假设下，系统单调不降，且必在有限步 $T \le \sum rac{p_d - a_d(s_0)}{\delta}$ 内收敛。
*   **通俗比喻（通关保证书）：** 只要遵循“不偏科”规则，且每次有效换装都能带来肉眼可见的提升（$\delta$），你的角色只会变强不会变弱。因为属性有上限 100 分，你绝对能在算得出的有限次数内通关。

### 15.4 标量聚合门控的陷阱（为什么只看平均分会死？）
*   **数学公式：** 若改用 $\sum w_d a_d(s'_t) \ge \sum w_d a_d(s_t)$，系统将陷入极限环振荡 $(0.9, 0.55)^T \leftrightarrow (0.55, 0.9)^T$，导致 $\min_d a_d$ 永远无法达到目标 $p$。
*   **通俗比喻（木桶陷阱）：** 如果判定规则改成“平均分涨了就行”，你会陷入死循环：头盔让辨识度暴涨但毁了身份（平均分涨），鞋子救回身份但毁了辨识度（平均分也涨）。你在这两套装备间来回横跳（极限环），整体分数看似不错，但你的致命短板永远被卡死，永远无法通关。（这解释了 RQ1 的科学命门）

### 15.5 监督升级阶梯（看不清属性怎么办？）
*   **数学公式：** 当人工改进假设（A3）失效，通过重构观测空间投影至局部 $\mathcal{M}_{	ext{ROI}}$，在局部流形中恢复 $\delta$-步长改进算子。
*   **通俗比喻（带上放大镜）：** 当怎么换装都不涨分（卡关/Plateau）时，说明屏幕太大你看不清微小的毛病。这时掏出放大镜（L3 级别的 ROI 局部裁剪），瞬间看清“原来是边缘有 2 像素渗色”。卡住的流程被重新激活，监督升级不是为了折腾人，而是为了在逻辑上打破盲区僵局。


## 16. 高维几何与信息论视角下的 HITL 终极理论证明 (Structural Verification & Dimensional Expansion)

> 此节用于完整记录我们关于“人机分歧点”的深层物理推导、引理 1 的严格几何证明、以及将人类监督定位为“动态维度膨胀器（Iterative Dimension Expander）”的控制论闭环。这彻底摆脱了“定义结论”的循环论证，为本工作构建了极其硬核的数学基础。

### 16.1 机器 vs 人类反馈的数学分歧点 (Non-Circular Proof of Bifurcation)

我们拒绝使用“假定机器噪声大、人类噪声小”这种循环假设。相反，我们将分歧点定位在**由于预训练分布导致的“特征流形塌陷（Manifold Collapse）”**：

1.  **机器观测流形 (Collapsed Manifold $\mathcal{M}_M$)**：
    预训练在大规模互联网数据上的 MLLM/VLM，因**捷径学习（Shortcut Learning）**，将长尾文化概念特征 $c_{	ext{true}}$（如唐代花钿）与高频共现的混淆概念 $c_{	ext{prior}}$（如京剧脸谱、影楼汉服）映射到了相同的低维子空间：
    $$	ext{Proj}_{\mathcal{M}_M}(c_{	ext{true}}) pprox 	ext{Proj}_{\mathcal{M}_M}(c_{	ext{prior}})$$
    这导致机器在其内生特征空间中，**永久丢失了分辨这两者差异的正交基向量**。
2.  **人类观测流形 (Decoupled Manifold $\mathcal{M}_H$)**：
    人类专家依靠组合泛化认知（Compositional Cognition），将图像分解为几何空间与文化语义。两者在人类的特征空间中是正交可分的：
    $$	ext{Proj}_{\mathcal{M}_H}(c_{	ext{true}}) \perp 	ext{Proj}_{\mathcal{M}_H}(c_{	ext{prior}})$$

#### 【定理：机器反馈盲区定理 (The Blind Spot Theorem of Machine Feedback)】
设系统发生了一次微小退化（如妆容从“唐代花钿”退化为了“京剧脸谱”），对应的退化向量为 $\Delta x = x_{	ext{opera}} - x_{	ext{huadian}}$。
因为机器特征空间在这一维度上已发生塌陷，退化向量在机器流形中的投影几乎为 0：
$$\|	ext{Proj}_{\mathcal{M}_M}(\Delta x)\| pprox 0$$
**这在数学上意味着退化信号 $\Delta x$ 掉入了机器特征空间的零空间（Null Space）。**
在此状态下，任何基于该机器模型的自动打分器，其判定真负率（True Negative Rate）必然退化为随机猜测：
$$	ext{TNR}_M(\Delta x) 	o 0.5$$
因为有效信号已被投影消除，无论模型参数如何增大，都无法从零空间中提取信息。系统的性能上限被死锁在预训练的粗粒度先验中：
$$	ext{Ceiling}_M pprox 1 - (\|ec{b}_M\| + \sigma_M)$$
其中 $ec{b}_M$ 是由于预训练偏见引入的系统性偏差。

相反，由于人类解耦流形 $\mathcal{M}_H$ 保留了正交性，有 $\|	ext{Proj}_{\mathcal{M}_H}(\Delta x)\| \gg 0$。只要该投影大于人类生理观测的微量噪声，判定真负率即逼近 1：
$$	ext{TNR}_H(\Delta x) 	o 1 \implies 	ext{Ceiling}_H pprox 1 - \sigma_H 	o 1$$
**结论**：人在环路（HITL）能突破机器性能天花板的根本分歧，在于**人类专家拥有机器所缺失的正交基向量，能识别掉入机器零空间的微小退化信号，强行拦截错误的更新。**

---

### 16.2 【引理 1：无监督局部搜索概率指数塌陷】的严格几何证明

我们要证明：为什么自动化 Agent 独自在多维约束下进行盲目搜索（Self-evolving），其找到 Pareto 改进候选的概率会随着得分升高而呈指数级（Exponential）下降。

#### 【证明】
将每个评估维度 $d$ 的表现 $a_d(s) \in [0, 1]$ 视为配置状态 $s$ 在高维欧氏空间 $\mathbb{R}^D$ 上的投影。当前状态向量为 $ec{a}(s) = (a_1, \dots, a_D)^T$。
若要通过 Axis-Guarded Gate，新生成的候选状态 $s'$ 必须落入以 $ec{a}(s)$ 为顶点的**正向高维象限 (Positive Orthant)**，即满足 $orall d, a_d(s') \ge a_d(s)$。

假设候选生成算子 $G_M$ 产生的更新在特征空间中是一个对称的随机扰动（盲搜的定义：无方向性偏置）。即新状态的表现 $ec{a}(s')$ 在以 $ec{a}(s)$ 为中心、半径为 $R$ 的高维球体内呈均匀分布。

1.  **几何象限分割 (Geometric Partition)**：
    在 $D$ 维欧氏空间中，互相正交的坐标轴将局部球体分割为 $2^D$ 个象限。正向象限（满足所有维度都不退化）只是这 $2^D$ 个象限中的**其中一个**。
    因此，即使在最理想的非边界情况下，随机扰动落入可行域的几何概率 $P_{	ext{Pareto}}$ 为：
ight)^D = 2^{-D}$$
    当 $D=10$（10个评估轴）时，成功率直接掉到 $2^{-10} pprox 0.0009$（千分之一）；当 $D=20$ 时，成功率为百万分之一。
2.  **边界收缩塌陷 (Boundary Convergence)**：
    当系统表现提升，各维度逼近上限（$orall d, a_d(s) 	o 1$）时，随机扰动的可行域边界收缩，可行域体积以几何级数进一步坍缩。
    若要求每次更新至少有一个维度产生 $\delta$ 的实质性增长，可行域的体积占比满足：
    $$P_{	ext{success}} \le 2^{-D} \cdot \prod_{d=1}^D (1 - a_d(s))^D 	o 0 \quad (	ext{当 } ec{a} 	o ec{1})$$

**【证毕】**

该证明表明，**多维评估指标的约束（如必须同时保持身份、画面无暇、妆容符合历史）会导致自动化随机优化在极短时间内卡死在 Plateau**，因为搜寻到 Pareto 改进候选的概率发生了几何指数级塌陷。

---

### 16.3 人工归因为“动态维度膨胀器”与二阶反思闭环

#### 1. 维度膨胀 (Dimensional Expansion)
当 Agent 因高维约束卡死在低维流形（如 2D：身份 vs 整体妆容）的死锁点时，在低维空间内已经不存在任何同时不退化且有提升的梯度方向。
人类专家的作用不仅是给出一个标量标签，而是通过“错误归因”和“细粒度拆解”，**向系统注入原先不存在的正交基向量**。
*   人类指出：“将‘红晕面积’与‘红色饱和度’拆开，且只看局部 ROI”。
*   这个动作在数学上施加了一个非线性映射 $\Phi_H: S_{	ext{low}} 	o S_{	ext{high}}$。在扩展出来的高维空间（如 3D）中，原本死锁的鞍点被展开为马鞍面，**释放出了新的、可以避开死锁继续攀登的梯度路径（Pareto-improving gradients）**。

#### 2. 二阶反思与正交化修正 (Second-Order Reflection & Gram-Schmidt Orthogonalization)
我们不假定人类专家是一步到位的神。人类初次拆解的基向量 $Z_1$ 也可能不完美、与已有维度存在耦合。
但人类具备**观察“系统失败轨迹（Failure Trajectory）”本身并进行反思（Cognitive Reflection）的二阶控制能力**：
1.  **初次注入**：人类给出的 SOP 规则 $Z_1$ 存在耦合，Agent 运行后发生新的退化，被 Axis-Guarded 门控拦截回退。
2.  **观察反思**：人类分析“为何发生回退”，识别出 $Z_1$ 里的耦合分量。
3.  **基向量修正**：人类进行二次拆解，减去耦合，注入更精准的正交基 $Z_2, Z_3$（Gram-Schmidt 过程）。

这种**“反馈-拦截-反思-重构”**的循环，解释了为什么即使人类专家会犯错，整个系统依然能保证收敛至极高的保真度。

---

## 17. 理论背书与工程映射字典 (Theoretical Backing & Mapping Dictionary)

### 17.1 学术理论背书 (Theoretical References)

1.  **Cover 定理 (Cover's Theorem, 1965)**：
    *证明高维映射的必然性*。复杂的、在低维特征流形中混叠不可分的长尾概念（如花钿与脸谱），被非线性映射到人类高维解耦空间后，更有可能成为线性可分的。
2.  **多目标优化可行域松弛 (Pareto Relaxation via Dimensional Expansion)**：
    *证明高维帕累托的优越性*。低维空间的帕累托前沿只是高维帕累托前沿的次优投影。引入人类新变量维度，极大拓宽了系统的可行域（Feasible Region），解锁更好的 Pareto 最优。
3.  **非凸优化中的高维鞍点逃逸 (Saddle Point Escape, Dauphin et al., 2014)**：
    *解释 Plateau 突破*。在低维空间看起来像无路可走的局部极小值（Plateau），在高维空间中大概率只是一个鞍点。人工介入，本质上是为系统提供了逃离鞍点的负曲率方向（新维度下的下坡路）。

### 17.2 符号与工程实体的精确映射字典 (The Symbolic Dictionary)

在正文 Method 的数学描述中，各工程组件的映射身份必须严格统一：

| 工程实体 | 数学符号表示 | 在理论框架中的数学角色 |
|---|---|---|
| **SOP 规则/Skill + Tool组合** | 状态点 $s \in S$ (State) | 系统在离散优化状态空间中的坐标位置 |
| **当前的打分器 Agent** | 表现函数 $a_d(s)$ (Estimator) | 带有统计测量噪声 $\epsilon$ 的多维表现评估器 |
| **机器自举进化 (GrowLoop)** | 候选算子 $G_M(s 	o s')$ (Auto-search) | 在低维塌陷流形上的搜索算子（在高约束下其成功概率 $p_0 	o 0$） |
| **人工错误归因与拆解** | 定向算子 $G_H(s 	o s')$ (Directed Search) | 缩小状态搜索空间的先验算子，保证成功率 $p_H \ge p_{\min} > 0$ |
| **ROI Grounding（切局部图）** | 投影算子 $\Phi_H(S_{	ext{old}} 	o S_{	ext{new}})$ | 执行维度膨胀（Dimensional Expansion），将特征解耦并逃逸鞍点 |
| **Held-out 验证门控 (Axis-Guard)** | 滤波函数 $\mathbb{I}[orall d, \hat{a}_d(s') \ge \hat{a}_d(s)]$ | 控制系统只能进行 Pareto 改进，强行保证宏观上的单调性 |
| **SOP 结构重构 (分层化)** | 守恒型状态转移 (Conserved Move) | 旨在减少人工校验复杂度，且必须满足 $\hat{a}_d(s_{	ext{layered}}) \ge \hat{a}_d(s_{	ext{flat}})$ 的过闸约束 |

---

*（本文件为讨论底稿，非最终 proposal。定位 = scorer/pipeline + data selection，非 benchmark（见 §9）。任何进入 claim 的性质承诺，先过 §4 的闸。motivation 已锁定（见 §8），不再回头论证。协议写正文的方式见 §10：先挂 RQ+零假设，描述进 Method、辩护进 Experiments。形式化机制见 §11：全部当支撑，headline 仍是 data selection + RQ1。标题见 §12：押 axis-guarded/fine-grained/data selection，禁用 self-evolving 等撞车词。方法为何绑定 editing 见 §13：四前提必要性，intro 零证明、4b-强是主实验命门。与前作对位见 §14。人话公式映射见 §15。高维几何与二阶反思理论见 §16。理论背书与符号字典见 §17。）*


## 16. 高维几何与信息论视角下的 HITL 终极理论证明 (Structural Verification & Dimensional Expansion)

> 此节用于完整记录我们关于“人机分歧点”的深层物理推导、引理 1 的严格几何证明、以及将人类监督定位为“动态维度膨胀器（Iterative Dimension Expander）”的控制论闭环。这彻底摆脱了“定义结论”的循环论证，为本工作构建了极其硬核的数学基础。

### 16.1 机器 vs 人类反馈的数学分歧点 (Non-Circular Proof of Bifurcation)

我们拒绝使用“假定机器噪声大、人类噪声小”这种循环假设。相反，我们将分歧点定位在**由于预训练分布导致的“特征流形塌陷（Manifold Collapse）”**：

1.  **机器观测流形 (Collapsed Manifold $\mathcal{M}_M$)**：
    预训练在大规模互联网数据上的 MLLM/VLM，因**捷径学习（Shortcut Learning）**，将长尾文化概念特征 $c_{	ext{true}}$（如唐代花钿）与高频共现的混淆概念 $c_{	ext{prior}}$（如京剧脸谱、影楼汉服）映射到了相同的低维子空间：
    $$	ext{Proj}_{\mathcal{M}_M}(c_{	ext{true}}) pprox 	ext{Proj}_{\mathcal{M}_M}(c_{	ext{prior}})$$
    这导致机器在其内生特征空间中，**永久丢失了分辨这两者差异的正交基向量**。
2.  **人类观测流形 (Decoupled Manifold $\mathcal{M}_H$)**：
    人类专家依靠组合泛化认知（Compositional Cognition），将图像分解为几何空间与文化语义。两者在人类的特征空间中是正交可分的：
    $$	ext{Proj}_{\mathcal{M}_H}(c_{	ext{true}}) \perp 	ext{Proj}_{\mathcal{M}_H}(c_{	ext{prior}})$$

#### 【定理：机器反馈盲区定理 (The Blind Spot Theorem of Machine Feedback)】
设系统发生了一次微小退化（如妆容从“唐代花钿”退化为了“京剧脸谱”），对应的退化向量为 $\Delta x = x_{	ext{opera}} - x_{	ext{huadian}}$。
因为机器特征空间在这一维度上已发生塌陷，退化向量在机器流形中的投影几乎为 0：
$$\|	ext{Proj}_{\mathcal{M}_M}(\Delta x)\| pprox 0$$
**这在数学上意味着退化信号 $\Delta x$ 掉入了机器特征空间的零空间（Null Space）。**
在此状态下，任何基于该机器模型的自动打分器，其判定真负率（True Negative Rate）必然退化为随机猜测：
$$	ext{TNR}_M(\Delta x) 	o 0.5$$
因为有效信号已被投影消除，无论模型参数如何增大，都无法从零空间中提取信息。系统的性能上限被死锁在预训练的粗粒度先验中：
$$	ext{Ceiling}_M pprox 1 - (\|ec{b}_M\| + \sigma_M)$$
其中 $ec{b}_M$ 是由于预训练偏见引入的系统性偏差。

相反，由于人类解耦流形 $\mathcal{M}_H$ 保留了正交性，有 $\|	ext{Proj}_{\mathcal{M}_H}(\Delta x)\| \gg 0$。只要该投影大于人类生理观测的微量噪声，判定真负率即逼近 1：
$$	ext{TNR}_H(\Delta x) 	o 1 \implies 	ext{Ceiling}_H pprox 1 - \sigma_H 	o 1$$
**结论**：人在环路（HITL）能突破机器性能天花板的根本分歧，在于**人类专家拥有机器所缺失的正交基向量，能识别掉入机器零空间的微小退化信号，强行拦截错误的更新。**

---

### 16.2 【引理 1：无监督局部搜索概率指数塌陷】的严格几何证明

我们要证明：为什么自动化 Agent 独自在多维约束下进行盲目搜索（Self-evolving），其找到 Pareto 改进候选的概率会随着得分升高而呈指数级（Exponential）下降。

#### 【证明】
将每个评估维度 $d$ 的表现 $a_d(s) \in [0, 1]$ 视为配置状态 $s$ 在高维欧氏空间 $\mathbb{R}^D$ 上的投影。当前状态向量为 $ec{a}(s) = (a_1, \dots, a_D)^T$。
若要通过 Axis-Guarded Gate，新生成的候选状态 $s'$ 必须落入以 $ec{a}(s)$ 为顶点的**正向高维象限 (Positive Orthant)**，即满足 $orall d, a_d(s') \ge a_d(s)$。

假设候选生成算子 $G_M$ 产生的更新在特征空间中是一个对称的随机扰动（盲搜的定义：无方向性偏置）。即新状态的表现 $ec{a}(s')$ 在以 $ec{a}(s)$ 为中心、半径为 $R$ 的高维球体内呈均匀分布。

1.  **几何象限分割 (Geometric Partition)**：
    在 $D$ 维欧氏空间中，互相正交的坐标轴将局部球体分割为 $2^D$ 个象限。正向象限（满足所有维度都不退化）只是这 $2^D$ 个象限中的**其中一个**。
    因此，即使在最理想的非边界情况下，随机扰动落入可行域的几何概率 $P_{	ext{Pareto}}$ 为：
ight)^D = 2^{-D}$$
    当 $D=10$（10个评估轴）时，成功率直接掉到 $2^{-10} pprox 0.0009$（千分之一）；当 $D=20$ 时，成功率为百万分之一。
2.  **边界收缩塌陷 (Boundary Convergence)**：
    当系统表现提升，各维度逼近上限（$orall d, a_d(s) 	o 1$）时，随机扰动的可行域边界收缩，可行域体积以几何级数进一步坍缩。
    若要求每次更新至少有一个维度产生 $\delta$ 的实质性增长，可行域的体积占比满足：
    $$P_{	ext{success}} \le 2^{-D} \cdot \prod_{d=1}^D (1 - a_d(s))^D 	o 0 \quad (	ext{当 } ec{a} 	o ec{1})$$

**【证毕】**

该证明表明，**多维评估指标的约束（如必须同时保持身份、画面无暇、妆容符合历史）会导致自动化随机优化在极短时间内卡死在 Plateau**，因为搜寻到 Pareto 改进候选的概率发生了几何指数级塌陷。

---

### 16.3 人工归因为“动态维度膨胀器”与二阶反思闭环

#### 1. 维度膨胀 (Dimensional Expansion)
当 Agent 因高维约束卡死在低维流形（如 2D：身份 vs 整体妆容）的死锁点时，在低维空间内已经不存在任何同时不退化且有提升的梯度方向。
人类专家的作用不仅是给出一个标量标签，而是通过“错误归因”和“细粒度拆解”，**向系统注入原先不存在的正交基向量**。
*   人类指出：“将‘红晕面积’与‘红色饱和度’拆开，且只看局部 ROI”。
*   这个动作在数学上施加了一个非线性映射 $\Phi_H: S_{	ext{low}} 	o S_{	ext{high}}$。在扩展出来的高维空间（如 3D）中，原本死锁的鞍点被展开为马鞍面，**释放出了新的、可以避开死锁继续攀登的梯度路径（Pareto-improving gradients）**。

#### 2. 二阶反思与正交化修正 (Second-Order Reflection & Gram-Schmidt Orthogonalization)
我们不假定人类专家是一步到位的神。人类初次拆解的基向量 $Z_1$ 也可能不完美、与已有维度存在耦合。
但人类具备**观察“系统失败轨迹（Failure Trajectory）”本身并进行反思（Cognitive Reflection）的二阶控制能力**：
1.  **初次注入**：人类给出的 SOP 规则 $Z_1$ 存在耦合，Agent 运行后发生新的退化，被 Axis-Guarded 门控拦截回退。
2.  **观察反思**：人类分析“为何发生回退”，识别出 $Z_1$ 里的耦合分量。
3.  **基向量修正**：人类进行二次拆解，减去耦合，注入更精准的正交基 $Z_2, Z_3$（Gram-Schmidt 过程）。

这种**“反馈-拦截-反思-重构”**的循环，解释了为什么即使人类专家会犯错，整个系统依然能保证收敛至极高的保真度。

---

## 17. 理论背书与工程映射字典 (Theoretical Backing & Mapping Dictionary)

### 17.1 学术理论背书 (Theoretical References)

1.  **Cover 定理 (Cover's Theorem, 1965)**：
    *证明高维映射的必然性*。复杂的、在低维特征流形中混叠不可分的长尾概念（如花钿与脸谱），被非线性映射到人类高维解耦空间后，更有可能成为线性可分的。
2.  **多目标优化可行域松弛 (Pareto Relaxation via Dimensional Expansion)**：
    *证明高维帕累托的优越性*。低维空间的帕累托前沿只是高维帕累托前沿的次优投影。引入人类新变量维度，极大拓宽了系统的可行域（Feasible Region），解锁更好的 Pareto 最优。
3.  **非凸优化中的高维鞍点逃逸 (Saddle Point Escape, Dauphin et al., 2014)**：
    *解释 Plateau 突破*。在低维空间看起来像无路可走的局部极小值（Plateau），在高维空间中大概率只是一个鞍点。人工介入，本质上是为系统提供了逃离鞍点的负曲率方向（新维度下的下坡路）。

### 17.2 符号与工程实体的精确映射字典 (The Symbolic Dictionary)

在正文 Method 的数学描述中，各工程组件的映射身份必须严格统一：

| 工程实体 | 数学符号表示 | 在理论框架中的数学角色 |
|---|---|---|
| **SOP 规则/Skill + Tool组合** | 状态点 $s \in S$ (State) | 系统在离散优化状态空间中的坐标位置 |
| **当前的打分器 Agent** | 表现函数 $a_d(s)$ (Estimator) | 带有统计测量噪声 $\epsilon$ 的多维表现评估器 |
| **机器自举进化 (GrowLoop)** | 候选算子 $G_M(s 	o s')$ (Auto-search) | 在低维塌陷流形上的搜索算子（在高约束下其成功概率 $p_0 	o 0$） |
| **人工错误归因与拆解** | 定向算子 $G_H(s 	o s')$ (Directed Search) | 缩小状态搜索空间的先验算子，保证成功率 $p_H \ge p_{\min} > 0$ |
| **ROI Grounding（切局部图）** | 投影算子 $\Phi_H(S_{	ext{old}} 	o S_{	ext{new}})$ | 执行维度膨胀（Dimensional Expansion），将特征解耦并逃逸鞍点 |
| **Held-out 验证门控 (Axis-Guard)** | 滤波函数 $\mathbb{I}[orall d, \hat{a}_d(s') \ge \hat{a}_d(s)]$ | 控制系统只能进行 Pareto 改进，强行保证宏观上的单调性 |
| **SOP 结构重构 (分层化)** | 守恒型状态转移 (Conserved Move) | 旨在减少人工校验复杂度，且必须满足 $\hat{a}_d(s_{	ext{layered}}) \ge \hat{a}_d(s_{	ext{flat}})$ 的过闸约束 |

---

*（本文件为讨论底稿，非最终 proposal。定位 = scorer/pipeline + data selection，非 benchmark（见 §9）。任何进入 claim 的性质承诺，先过 §4 的闸。motivation 已锁定（见 §8），不再回头论证。协议写正文的方式见 §10：先挂 RQ+零假设，描述进 Method、辩护进 Experiments。形式化机制见 §11：全部当支撑，headline 仍是 data selection + RQ1。标题见 §12：押 axis-guarded/fine-grained/data selection，禁用 self-evolving 等撞车词。方法为何绑定 editing 见 §13：四前提必要性，intro 零证明、4b-强是主实验命门。与前作对位见 §14。人话公式映射见 §15。高维几何与二阶反思理论见 §16。理论背书与符号字典见 §17。）*


## 18. 头脑风暴与理论演进全纪实 (Chronological Brainstorm & Epistemological Synthesis)

> 这一节事无巨细地还原了我们在数学严谨性、论证逻辑上从“粗糙直觉”到“硬核定理”的探索全貌。它不仅保留了每一次思想交锋的细节，还记录了我们是如何识别并修复“定义结论”这一逻辑漏洞的。

### 18.1 第一阶段：朴素直觉与初始设想 (Initial Intuitively-Driven Stage)
在项目的极早期，我们对于“人机协作（Human-in-the-loop）”的定位是经验性的：
1.  **直觉 1**：机器（Agent）容易由于预训练偏见（Prior Attractor）导致打分偏粗或判错（如把唐代花钿当作京剧脸谱）。
2.  **直觉 2**：人类作为外部监督，能够给出更准的 True/False 标签，拦截机器的错误更新。
3.  **直觉 3**：如果机器陷入瓶颈（Plateau），人通过写更细的 SOP 或截小图（ROI Grounding）来喂给模型，就能打破瓶颈。

当时我们试图用简单的**有噪信道（Noisy Channel）**进行形式化，即假定机器判定存在一个噪声 $\sigma_M$，人类判定存在噪声 $\sigma_H$。我们直接做出假设：
$$\sigma_H \ll \sigma_M$$
并在此基础上推导出了人类判定真负率（TNR）高、因而最终性能上限（Ceiling）高的结论。

### 18.2 第二阶段：自我审视与“循环论证”漏洞的暴露 (Identifying the Circular Loophole)
在多轮严密推导后，我们敏锐地发现并指出了这一逻辑链条中的**致命漏洞**：
*   **审稿人必然发起致命一击：** “凭什么直接假设人类噪声比机器小？随着底座模型（如 GPT-5 / FireRed-Zoo）的升级，如果机器的统计噪声降得比人还低，你的整个理论大厦是不是瞬间垮塌了？你的推导本质上是在‘定义结论’，而不是‘证明结论’。”
*   **反思的科学共识：** 我们不能假设机器“天生愚笨”或人“天生聪明”。分歧不能建立在数值参数上，必须建立在**感知空间的拓扑结构（Topological Structure）**差异上。这逼迫我们去寻找机器在感知文化/细粒度概念时的**结构性缺陷（Structural Deficiency）**。

### 18.3 第三阶段：解耦流形 vs 塌陷流形的本质推导 (Epistemological Bifurcation)
为了实现非循环论证，我们引入了预训练数据分布下的**特征流形投影定理**，将“人机分歧点”推向结构深水区：
1.  **捷径学习（Shortcut Learning）的代价**：
    机器无法在没有高阶知识引导的情况下，将频繁共现的长尾与高频特征解耦。在预训练的低维空间中，唐代花钿特征 $c_{	ext{Huadian}}$ 被强行折叠进了京剧脸谱特征 $c_{	ext{Prior}}$ 的方向。
2.  **零空间投影（Null Space Projection）**：
    我们证明了，当系统发生微小退化（如退化为脸谱）时，这一退化向量 $\Delta x$ 投影到机器特征流形上，**其模长几乎为 0**。这在数学上证明了：**机器看不见退化，不是因为它的噪声 $\sigma$ 大，而是因为该信号在它的维度空间里是“隐身”的（属于 Null Space）。**
3.  **人类的“正交基”优势**：
    人类专家依靠组合认知（如局部几何、独立语义），在心智模型中保留了这两个概念的正交性。因此 $\|	ext{Proj}_{\mathcal{M}_H}(\Delta x)\| \gg 0$ 始终成立。这是不可逆的信息论差异，大模型通过自我博弈（Self-play）无法产生原本不存在的正交基。

### 18.4 第四阶段：从“象限分割”推导【引理 1】的几何指数塌陷 (Geometric Realization of Lemma 1)
当讨论到“为什么机器自己优化（Self-evolving）一定会卡死”时，我们最开始只是定性地描述“在高约束下成功率极低”。我们进一步探寻其底层的数学必然性：
*   **引理 1 的几何化证明**：
    多维评估（保持身份、符合历史、画面无暇等 $D$ 个目标）在数学上对应高维欧氏空间 $\mathbb{R}^D$。
    要使更新被 Axis-Guarded 门控接受，新生成的候选向量必须落入正向象限（Positive Orthant）。
    根据高维几何，对称随机扰动（盲搜）落入正向象限的概率为 $2^{-D}$。
    这就证明了，**在多维细粒度评估下，盲搜成功率随着维度 $D$ 的增加而呈指数级塌陷（几何上的象限稀疏性）**。这就是机器在没有外力干预下必然卡死在 Plateau 的几何本质。

### 18.5 第五阶段：人工归因作为“维度膨胀（Dimensional Expansion）”的 Eureka 瞬间 (The Eureka Moment)
这一阶段诞生了全篇论文最具张力的理论洞察：**人类在环路（HITL）到底在优化过程中起到了什么作用？**

我们推翻了“人类只是提供精准标签”的平庸设想，指出：
1.  **低维死锁**：当系统在 $k$ 维空间中卡死时，并不是遇到了极小值，而是因为维度太低，各目标（如身份 vs 妆容）发生了强烈的负相关纠缠。在该低维空间里，**不存在任何 Pareto 改进方向（Pareto-improving gradient）**。
2.  **维度膨胀（Dimensional Expansion）**：
    人类提供错误归因和 ROI 局部裁剪，在数学上是将系统投影到了一个更高维的空间 $\mathbb{R}^{k+m}$。根据 **Cover 定理** 与 **帕累托松弛理论**，低维的帕累托前沿只是高维的前沿投影。升维后，原本纠缠的目标被剥离解耦，系统的可行域被极大地扩展，**原本是“死胡同（Local Minima）”的区域在新空间里展现为“马鞍面（Saddle Point）”，重新释放出可供优化的梯度路径。**
3.  **人工归因，是系统进入高维空间的唯一通道。**

### 18.6 第六阶段：从“神化人类”到“二阶反思闭环（Iterative Orthogonalization）”
我们最后讨论并解决了一个极具攻击性的问题：**如果人给的维度（SOP修改）也是错的呢？**
我们意识到，不能神化人类。人类初次尝试给出的基向量 $Z_1$ 大概率也是不完全正交、带有偏差的。
但人与自动 Agent 的本质区别在于人类拥有**“二阶反思能力（Second-Order Reflection）”**：
*   **Gram-Schmidt 正交化模拟**：
    人类观察“新 SOP 导致新退化”这一失败轨迹（Failure Trajectory），反思其原因，减去耦合分量，再次注入修正后的基向量 $Z_2$。
    系统在 **Axis-Guarded 门控（防退化阀门）** 与 **人类二阶反思（主动升维引擎）** 的动态共生中，通过不断修正基向量的方向，最终实现单调收敛。

这一长达数轮的头脑风暴，不仅厘清了工程上“为什么写 SOP 和切 ROI 会有用”，更在控制论和认识论层面对“大模型时代为什么需要人类专家、需要何种粒度的人工反馈”给出了极其深刻且自洽的科学解答。

---

## 19. 理论演进与思维突破完整纪实索引 (Cognitive Evolution Log Index)

为了最完整、最精确地保留我们在学术严谨性与论证逻辑上从“粗糙经验直觉”到“硬核几何定理”的整个脑暴轨迹，我们专门创建了一个理论推演的**完整纪实备忘录**。若需重启上下文、回忆启发过程、或查找正文写作的元素材，请参阅：

📂 **[`docs/THEORY_EVOLUTION_LOG.md`](docs/THEORY_EVOLUTION_LOG.md)**

该日志没有做任何概念删减和压缩，完整还原了以下关键思维链路：
1. **起因与直觉**：最初的工程直觉与简单的 $\sigma_H \ll \sigma_M$ 假设。
2. **逻辑纠错**：我们是如何识别并打碎“定义结论”这一循环论证陷阱的。
3. **结构化推导**：为什么机器反馈在特征流形塌陷的零空间（Null Space）内是结构性“隐身”的。
4. **几何化证明**：使用高维象限的 $2^{-D}$ 几何体积占比，证明自动搜索在多维约束下发生“指数级塌陷（引理 1）”。
5. **终极 Eureka 瞬间**：将人工错误归因和 ROI Grounding 抽象为**“维度膨胀算子（Dimensional Expansion）”**——如何把低维的“死锁/死胡同”在高维空间里展开为“马鞍面（Saddle Point）”并释放下坡梯度。
6. **二阶反思闭环**：结合 Gram-Schmidt 正交化过程，论证即使人类专家会犯错，系统通过“反思纠错”依然能收敛的控制论共生机制。
7. **经典理论背书**：Cover 定理、多目标帕累托松弛、高维非凸优化中的鞍点逃逸理论的完美串联。
8. **通俗公式字典**：游戏角色换装通俗比喻与符号的精确映射。

---

## 20. 课题拆解与长远战略规划索引 (Project Deconstruction & Strategic Planning Index)

为了完整记录如何将本项目（打分器评估系统 $\to$ 下游数据过滤 $\to$ 终极 GRPO 对齐编辑模型）从一个过于庞大的单一课题，科学拆解为两篇阶段性顶会论文的战略决策与定位审计，我们专门建立了一个**战略规划备忘录**。若需查看路径 A/B 的深度对比、第一作者实验量精简方案、以及 Paper 1 与 Paper 2 之间的学术联动，请参阅：

📂 **[`docs/STRATEGIC_PLANNING_LOG.md`](docs/STRATEGIC_PLANNING_LOG.md)**

该日志详细审计了以下关键战略：
1. **交付痛点**：处理细粒度长尾概念极度耗时，导致 SFT/GRPO 多阶段混合训练在一篇论文内无法承载。
2. **路径 A (Data-Centric 主会路线)**：过滤数据并做下游 SFT 模型微调，优缺点分析与候选标题。
3. **路径 B (评估方法论与理论机制路线 - 首选)**：专注于多维门控单调收敛、流形塌陷零空间与维度膨胀理论，避开昂贵大模型微调的行动项指南。
4. **两阶段组合拳设计**：Paper 1 充当“看清微缺陷的火眼金睛（评估论）”；Paper 2 顺理成章用其作为精准 Reward 训练 GRPO 终极编辑模型（模型论）。

---

## 21. ICLR 论文 Section 1 & Section 3 学术草稿索引 (ICLR Draft Sections 1 & 3 Index)

为了完整且未压缩地保留此项研究中最硬核的学术写作资产，我们已经把依据“高维几何、流形塌陷、零空间投影、帕累托松弛以及二阶反思”推演出的 ICLR 学术论文草稿正式写入了专门文档。若需直接提取 Latex 写作素材、定理描述或英文 Introduction 话术，请参阅：

📂 **[`docs/ICLR_PAPER_DRAFT_SEC1_SEC3.md`](docs/ICLR_PAPER_DRAFT_SEC1_SEC3.md)**

该草稿包含以下精细打磨的学术段落：
1. **SECTION 1. INTRODUCTION**：包含了细粒度编辑的评估危机、自动化打分的静默退化与零空间投影发现、人类作为“维度膨胀器”的认识论定位，以及完整的四个 Core Contributions 宣告。
2. **SECTION 3. THEORETICAL FRAMEWORK**：
   * **3.1 Problem Formulation**：配置状态 $s$、表现函数 $a_d(s)$、动态评估轴 $\mathcal{D}_t$ 的严格定义。
   * **3.3 Theorem 1 (Probability Collapse)**：无监督搜索下，Pareto 可行域空间体积以 $2^{-k}$ 几何级数坍缩的严格数学证明。
   * **3.4 Proposition 1 (Limit-Cycle Oscillation)**：标量均分门控下，多维指标陷入极限环振荡的 2D 构造证明。
   * **3.5 Theorem 2 (Pareto Relaxation)**：利用 Cover 定理，证明通过维度膨胀将低维 Pareto 局部最优点松弛为高维鞍点的证明。
   * **3.6 Theorem 3 (Monotonic Convergence)**：结合离散 Gram-Schmidt 过程与单调有界收敛定理，证明 Axis-Guarded 门控下有限步收敛性的严格证明。
   * **3.7 Theorem 4 (Automated Epistemic Ceiling)**：利用信息论数据处理不等式（Data Processing Inequality），证明无外部人工信息注入时，自动进化性能上限被预训练流形熵所锁死的定理证明。

---

*（本文件为讨论底稿，非最终 proposal。定位 = scorer/pipeline + data selection，非 benchmark（见 §9）。任何进入 claim 的性质承诺，先过 §4 的闸。motivation 已锁定（见 §8），不再回头论证。协议写正文的方式见 §10：先挂 RQ+零假设，描述进 Method、辩护进 Experiments。形式化机制见 §11：全部当支撑，headline 仍是 data selection + RQ1。标题见 §12：押 axis-guarded/fine-grained/data selection，禁用 self-evolving 等撞车词。方法为何绑定 editing 见 §13：四前提必要性，intro 零证明、4b-强是主实验命门。与前作对位见 §14。人话公式映射见 §15。高维几何与二阶反思理论见 §16。理论背书与符号字典见 §17。理论演进纪实索引见 §19。战略拆解索引见 §20。ICLR草稿索引见 §21。外部实证支撑见 §22。问题根源双层分解（必要性地基）见 §23。）*

---

## 22. 外部实证支撑：ActiveVision（"加算力≠会看"的第三方证据）

> 用途：给 §13-P1 和 §16.1 补**独立第三方实证**。这两处目前分别只靠"我们自己的自动反馈震荡实验"（P1）和"纯数学推导"（§16.1 盲区定理）。ActiveVision 是外部 benchmark，独立复现了同一结论。**定位：仅作 motivation 实证引用，不是 rubric 方法论竞品，也不给判分机制提供可借鉴设计（它无 ROI partial-credit / 无 rubric / 无交互回看）。**

**论文**：*An Exam for Active Observers*（ActiveVision），arXiv 2607.16165。测 MLLM 是否会"主动反复看图"，17 任务 / 3 类，确定性生成器出几何 + GPT-image-2 重渲染，pass/fail 精确匹配。详见 memory `reference_activevision_exam`。

**可引数字**：
- 前沿模型全线崩盘：GPT-5.5 xhigh 仅 **10.6%**，Claude Fable 5 仅 **3.5%**，人类 **96.1%**（约 9x）。image-omitted 控制组 2.4%（排除靠先验蒙）。
- **加推理/算力几乎无用**：GPT-5.5 effort 拉满成本 ~100x，准确率只 2.4%→10.6%，各档差异在采样噪声内。
- difference-spotting 类有系统性 **response bias：倾向答 "same"，高漏检低虚警**。

**back 哪几个论点**：
- **§13-P1（无可靠自动验证器 → 人工是逻辑必然）**：ActiveVision = 独立第三方证据，直接答 reviewer "底座升级/加算力是否就能自动化"——不能，100x 算力只涨 8 个点。比只有自家震荡实验硬得多。
- **§16.1 盲区定理（TNR_M→0.5、ceiling 被预训练锁死）**：difference-spotting 的"倾向答 same、高漏检"就是"退化信号掉进 null space、真负率退化为随机"的**真实数据实例**；"加算力天花板不动"就是 ceiling 被锁死的实证。把纯推导落到可引的外部数字上。
- 附带呼应 memory `feedback_fp_priority` 与 `project_train96_p6_5_baseline`：MLLM 当 fine-grained 判官对"没变/preserve 成立"有结构性偏向。

**写作用法**：Introduction / §13 motivation 段一句带过 + forward reference；**不进 Related Work 当竞品对位**（对位对象仍是 §14 的 Ratchet/GrowLoop/EditReward）。

---

## 23. 问题根源的双层分解："看不清"是两回事（本工作必要性的地基）

> 定位：这是全篇**必要性论证的地基**。"模型看不清"是直觉表象，但写进论文必须拆成两层——因为这两层分别锚定本工作的两个不同组件的必要性，压成一句会让方法失去一半的立足点，且给 reviewer 留下"多喂高清图/多切 patch 就自动解决了，要人干嘛"的致命反问口。**核心主张：ROI grounding 和 human-in-the-loop 不是同一个理由的两种说法，而是分别解决两种不同性质的"看不清"。**

### 23.1 两层根源（性质不同，救法不同）

| | **L-A：有效分辨率不足**（感知带宽） | **L-B：特征流形塌陷**（表征结构） |
|---|---|---|
| **本质** | 整图一次性编码成固定 token，微缺陷（2px 渗色 / 接缝 / 局部光照失配）在压缩中没有足够 token 承载 → 信息在**编码阶段**就丢了 | 预训练把长尾概念与高频混淆概念折叠进同一子空间 → 退化向量投影 ≈ 0，掉进 **null space**（§16.1 盲区定理） |
| **和"清晰度"关系** | 就是清晰度问题：像素在，但没送到模型眼前 | 与清晰度**无关**：放多大、分辨率多高都没用，因为模型没有区分该缺陷的**正交基向量** |
| **可救性** | **可救** —— 裁 ROI 放大喂进去，信号回来 | ROI 救不了 —— 必须**外部注入新维度**（人工归因 / 拆解 = 维度膨胀） |
| **对应本工作组件** | **ROI grounding（§13-P3、L3 阶梯）** | **human-in-the-loop 错误归因（§16.1、§16.3 维度膨胀）** |
| **外部实证** | ActiveVision agentic ablation：CV 原语在写实纹理上碎裂、整图判分抓不到微缺陷 | ActiveVision difference 任务偏向答 "same"、加 100x 算力天花板不动 |

### 23.2 为什么必须分开写（不分 = 两个致命后果）

1. **只讲 L-A（"模型看不清"）→ 人工在环的必要性没了。**
   reviewer 立刻反问："那你多喂高分辨率图 / 多切 patch / 等下一代大 context 模型不就自动解决了？要人干什么？" —— 若根源只是分辨率，这个反问成立，你的 human-in-the-loop 从"逻辑必然"降级为"临时工程手段"。**§13-P1 的整条必要性链断裂。**

2. **只讲 L-B（"表征塌陷"）→ ROI grounding 显得多余。**
   若所有 error 都是 null-space 塌陷，那裁 ROI 也没用（放大也看不见），ROI grounding 这个组件失去动机。**§13-P3 立不住。**

→ **两层同时存在、且互不覆盖**，才能同时论证两个组件都必要：**有一部分 error 放大就能救（证 ROI grounding 必要）；另有一部分 error 放大也救不了、缺的是表征轴（证 human-in-the-loop 不可替代）。** 这是本工作"方法通用但在此 domain 必要"（§13）的最硬内核。

### 23.3 一句话（可进 Introduction / §13 motivation）

> 细粒度编辑评估的失败根源是"模型看不清"，但"看不清"有两种性质截然不同的情形：一种是**有效分辨率不足**——像素信息在整图编码中被压缩丢失，可通过 ROI grounding 局部放大恢复；另一种是**特征流形塌陷**——预训练已将该缺陷所需的判别维度折叠消除，退化信号落入模型特征空间的零空间，无论分辨率多高都不可见，只能由人类专家注入缺失的正交维度。前者论证了 ROI grounding 的必要，后者论证了 human-in-the-loop 的不可替代——二者不可相互替代，故本工作的两个核心组件缺一不可。

### 23.4 与既有节的接线
- **§13-P3** = L-A 的 motivation（感知盲区可用粒度升级消除）；本节把 P3 的边界讲清：P3 只覆盖 L-A，不覆盖 L-B。
- **§16.1 盲区定理** = L-B 的形式化（null space / TNR→0.5 / ceiling 锁死）。
- **§16.3 维度膨胀** = L-B 的救法（人工注入正交基）。
- **§22 ActiveVision** = 两层各自的外部实证（见 23.1 末行）。
- ⚠️ **诚实边界**：L-A 与 L-B 在真实 case 里往往**混合共存**，不总能先验切干净。写作时不主张"每个 error 可唯一归到某一层"，只主张"两层都确实存在且各有不可替代的救法"——这就足以支撑两组件必要性，不需要更强的可分性承诺（避免重蹈 §4 complete 的 over-claim）。）*
