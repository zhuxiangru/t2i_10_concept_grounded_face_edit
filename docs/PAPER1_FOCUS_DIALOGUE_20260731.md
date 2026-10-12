# Paper 1 定题收束对话记录（2026-07-31，Fable 5）

> 记录时间: 2026-07-31
> 参与者: 用户 × Claude Fable 5（首次引入该模型作为独立专家意见；此前文档含 Claude Opus 4.8 / Gemini-3.1-pro / Gemini-3.6-flash 的内容）
> 用途: 供用户重启上下文 + 后续写作直接引用。如实记录三轮讨论全过程。
> **最终结论在第 4 章（核心章节），赶时间直接跳 §4。**
> 配套文档: `PAPER1_SCOPE_AND_GONOGO_PLAN.md`（07-28 范围计划）、
> `sampling_and_filter/rubric_learning_v5/PAPER1_DISCUSSION_LOG_20260730.md`（07-30 路线甲讨论）、
> `RUBRIC_SCORER_THEORY_DIALOGUE_20260729.md`（07-29 理论红线）、
> `docs/REVISED_THEORY_AND_FRAMING_ICLR_STYLE.md` + `docs/RELATED_WORK_AND_SYNTHESIS_20260731.md`（07-31 Gemini #3 方案，本次讨论的评审对象）

---

## 0. 起因：用户的问题

用户在 7 天内对定题进行了大量讨论，感觉"要做的工作越来越多、越来越不聚焦"，非常迷惑。
07-31 Gemini 侧新产出两份文档并把其私有记忆改为"关注点正式切换为**非补偿型 Verifier
Scaling Law 和 MCP Perceptual Skill Library**"。用户请 Fable 5 通读最近 7 天全部文档，
给出独立专家意见：文章重点应该聚焦在哪里。

### 7 天内出现过的三个 headline（时间线）

| # | 日期 | 来源 | Headline |
|---|---|---|---|
| #1 | 07-26 | Gemini | Axis-Guarded Rubric Distillation：人工反馈=维度膨胀算子、双层优化、极限环振荡、单调收敛 |
| #2 | 07-28~30 | Claude | 路线甲 finding-first：SOTA reward model 在 preservation 微缺陷上失明，band 漏检率主表，data selection 定位 |
| #3 | 07-31 | Gemini | 非补偿型 Verifier Test-Time Compute Scaling Law + MCP Perceptual Skill Library，Theorem 1-3 + EXP1/EXP2 |

---

## 1. 第一轮：Fable 5 的初始判断

### 1.1 总判断

> 病根不是"工作量大"，是 7 天里 headline 换了三次。**每换一次 headline，已有证据就不再
> 支撑新主张，于是需要造新实验去支撑新 headline——工作量是换题的函数，不是论文本身的函数。**

结论：定在 #2，理论只保留 07-29 对话里幸存的部分，#1 降级为动机语言，#3 大部分砍掉、少量拆件回收。

### 1.2 判据："证据库存测试"

定题不问"哪个故事最高级"，问"**哪个 headline 的杀手级证据已经躺在硬盘上**"。

**#2 证据已存在**（07-30 讨论记录 §5，权威 GT 重算）：
- rubric AUROC 72-73% vs EditReward 60.4% vs EditScore 50.3%；
- **EditScore 坏图中位分 9.19 ≈ 好图 9.20**（核弹级 / Figure 1 级证据）；
- EditScore 扫遍所有阈值平衡准确率最高 47.8%（"不是阈值没调好，是分不开"）；
- EditReward 硬编码 448² 分辨率（微缺陷物理上不可见）；
- 360 条权威 GT registry、两个已部署 baseline、完整错误归因。

**#3 证据不存在且当时被自家数据反对**（此点第二轮被部分修正，见 §2）：
- Scaling Law 需要"误差随 k 单调/指数下降"，但 optimization trail 中 P6.6 sub-ROI
  扩张 55.4%→50%（回退）、P6.16-18 净负（回退）；
- MCP "Semantic Planner 动态组合技能"是 overclaim：v5 实际是 `judge_uid.py` 编排的
  **确定性四段流水线**，无 agent 运行时规划——与 07-30 已否决的 "active observation"
  是同一 overclaim 换衣服；
- MCP 是部署封装，不是科学贡献。

**#1 证据大半不存在**：极限环振荡从未被系统测量（只有构造的 2D 数例）；"人工工时降 80%"
无测量记录；过程数据要考古式重建（P6.1-P6.17 快照没存结果）。

### 1.3 理论红线：07-29 已画好，07-31 越线

07-29 对话严格区分：
- **可证**：补偿型聚合不可实现盒子/否决约束 + 门控噪声鲁棒不对称（§18 有严格证明）；
- **不可证**：真值合取、充分维度集存在性、"收敛≠收敛到充分"。

07-31 REVISED 文档把不可证的重新包装成定理：Theorem 1（零空间）证明是**同义反复**
（假设 Δx 在零空间 → 推出 encoder 不变 = 复述假设）；Theorem 2 的证明是散文；
Theorem 3 指数衰减依赖从未建立的正交独立前提。一条假定理会连累真定理的可信度。
正确分工：**理论是解释 finding 的解剖刀，不是 headline**（framing 母文档 §11.2 +
07-29 §20 早已写对）。零空间/流形塌陷降级为 motivation 的假说性直觉（用 BAGEL thinking
分析 + ActiveVision exam 当经验证据），不写成定理。

### 1.4 发散机制的诊断

- 07-31 换题由 SEED / LLM-as-a-Verifier / Resource2Skill 三篇新论文触发，违反用户自立
  规矩（memory `feedback_no_novelty_anxiety`：遇同期相似工作只判读、不改 framing）。
  三篇甚至不同赛道（SEED=agent RL 有确定性模拟器；Resource2Skill=教程蒸馏技能）。
  各值一段 related work，不值一次换题。
- 多模型协作的结构性问题：**每个模型都倾向交付"一套全新完整 framing"来显示价值，而非
  在已签字 framing 上做增量**。Opus 一版、Gemini 两版。Fable 5 的意见不是第四套方案，
  是回到 07-28/07-30 已签字版本并宣布定题冻结。
- Gemini 侧 MEMORY.md 的"关注点正式切换"**用户并未签字**，建议改回（项目记忆记录已签
  决策，不是最新头脑风暴）。
- 流程闸门建议：任何换 framing 提议必须先过一道闸——"**这个主张的证据现在存在吗？
  不存在的话需要几类新实验？**"——需要新实验类别的一律进 Paper 2 / future work。

---

## 2. 第二轮：用户反驳 与 Fable 5 回应

### 2.1 用户的两个反驳

1. **新事实**：P6.21/P6.22 仲裁器已让 train96 稳定 70.7%（超 P6.15 的 69.6%），
   "你说的'自家数据反对粒度提升'被改掉了"。
2. **工作量对比**：认为 #2 要"微调模型、训 reward model + SFT + RL，最少构造数据集+
   筛数据+SFT"；#3 则可拆两篇：Paper 1 = llm-as-a-verifier，Paper 2 = 数据集+筛选+
   偏好规则+reward model+SFT/RL。

### 2.2 Fable 5 回应之一：70.7% 改变了什么、没改变什么

- 承认：仲裁器净正 +1.1，"最新一步加机制是净正的"这点上第一轮的说法过时。
- 但仲裁器是**判准修正**（A 严净正、B 松 FN 爆），不是"切得更细"。四次"增加分解/步骤"
  一成三败（sub-ROI −5.4 回退 / tier·重定位净负回退 / 仲裁器 B 弃用 / 仲裁器 A +1.1
  保留），成败分界变量不是 k，而是新步骤判准语义对不对（呼应 memory
  `feedback_semantic_bug_vs_strict`）。一个 +1.1 数据点不构成 law。
- Scaling law 框架三个独立暴露面（与 70.7% 无关）：
  1. **幸存者偏差**：EXP2 曲线只能用活下来的组件画，repo/trail/快照全记录着负例，
     审稿人一句"把 sub-ROI 加回去还单调吗"即破功；
  2. **平台期自证其否**：理论写 Var→0，曲线终点 70%/72%，离天花板 30 个点；
  3. **test-time compute 对照**：headline 若是"scale 验证算力"，审稿人有权要求给
     baseline 同等算力——EditScore 原生就有 `num_pass` 自集成。真正的主张是"结构化
     分解+否决门控"，是另一根轴。
- honest 版 EXP2 = **组件消融 + 回退组件当负对照**："加步骤只有过了 axis-guarded
  验收闸才净正，闸拦下过 3 次倒退"——比假 law 更真更有意思，把尴尬历史变成门控证据。

### 2.3 Fable 5 回应之二：工作量二分法不成立（发散病根所在）

**#2 已签字最小版从来不含 SFT/reward/RL**。07-28 计划 §8 原文：
> 最小版（最轻）：rubric + 几百条盲标 reversal-band 评测集 + go/no-go。核心主张即成立。
> 均不含任何编辑模型训练（那是 Paper 2）。

且用户在 #3 下设想的两篇拆分与 07-26 `STRATEGIC_PLANNING_LOG` §5 已签的 Sequential
Strategy 一模一样。实验对比表：

| 要做的事 | #2 最小版（已签字） | #3（REVISED 文档） |
|---|---|---|
| band 主表（漏检率/AUROC vs baselines） | ✅ | ✅（=EXP1，同一张表） |
| 盲标专家 GT | ✅ | ✅ |
| 组件消融 | ✅（诚实版曲线） | ✅（EXP2，且必须单调） |
| 下游 SFT / reward model / RL | ❌ Paper 2 | ❌ Paper 2 |
| LLM-as-a-Verifier 复现 | 可选，便宜 | ✅ 必须 |
| MCP server 封装 | ❌ | ✅ |
| 单调 scaling 曲线 + 撑得住的理论 | ❌ | ✅（最大风险项） |

**两方案实验主体是同一篇论文，#3 反而多两项，其中一项高危。** 用户感觉 #2 更重，
是因为 07-30 三支柱把 SFT 写进了支柱 3；#3 文档"omit downstream SFT"看似卸包袱，
但那个包袱本来就不在 Paper 1 身上——"减负"是框架切换的错觉。

### 2.4 Fable 5 回应之三："llm-as-a-verifier" 当论文身份的定位代价

arXiv:2607.05391 是 2026 年 7 月的论文，以"视觉版 LLM-as-a-Verifier"为身份 = 自认
上月论文的 follow-up。真实关系是**反驳性的**：它证明"分解成 sub-criteria 就够"，
我们的证据证明"分解但全局视野+补偿聚合仍然瞎"。正确用法是进主表当 baseline，
构成消融链条：**整体打分（VIEScore）< 分解+补偿聚合（LLM-as-a-Verifier）<
分解+ROI 投影+否决门控（Ours）**。它当垫脚石比当门牌值钱。

---

## 3. 第三轮：用户的关键修正 与 双方收束

### 3.1 用户的修正（用户原话，避免转述失真）

> "nonono，你根本没理解我的工作的内容。我拆解 SOP 这么细致，就是因为 agent 本身的
> 拆解效果很差，更不要说让 MLLM 主动观察了，更差。恰恰说明了我们的方法是支持粒度
> 提升的。你刚好理解反了。"

> "我懂了。……可以只做 verifier……paper1 不做数据集构建 + SFT，专注于 verifier，
> 但是论点不能是 agent 自己多思考几轮就可以自己变好，也就是并不是这么简单的
> scaling law。可能这里的规律更加复杂，我们的工作证明了这一点，
> **让 agent 自己进化并不会一直变好**。"

### 3.2 收束后的共识条件句

- sub-ROI = **系统自主加粒度** → 崩（−5.4）；
- tier/重定位 = 未经充分验证的机制 → 净负回退；
- 仲裁器 A = **专家设计判准 + 修过单点 + 过闸** → 净正（+1.1）；
- 决定成败的变量 = **"谁在供给这个新维度、有没有过闸"**。

而 #3 headline（scaling law）承诺的恰恰是这个条件不存在：scaling law 的全部价值在于
**可自动伸缩、任何人都能摇曲柄**；但实际是**这根曲柄只有人能摇，机器自己摇会把系统
摇崩**。Theorem 3 无任何"仅限专家设计的 k"条件——审稿人按字面检验它的方式就是
"让系统自己加一步试试"，repo 里躺着答案：sub-ROI，−5.4。

### 3.3 用户最终问题

> "如果我想 paper1 专注做 verifier，或者专注于推翻这个（简单 scaling law /
> agent 自进化变好），我应该怎么写呢？"

---

# 4.【核心章节】Fable 5 的论文写法完整方案 ★★★

> **这是本次对话的最终交付。后续写作以本章为纲。**
> 前置约束：**纯推翻撑不起一篇论文**（审稿人会问"那什么行？"）。结构必须是：
> **一个 finding（现有 verifier 瞎）+ 一个负结果（自助式 scaling 救不了）+
> 一个机制（专家门控升维救得了）**。三件事证据都在手里。
> 这个论点比 scaling law 更稀缺：正结果满大街都是，**有一手数据支撑的负结果 +
> 条件刻画**才是 ICLR 喜欢的东西。

## 4.1 一句话论点（thesis statement）

> 在 human-centric 图像编辑的 preservation 微缺陷验证上：
> **(1)** SOTA 训练型 reward model 和分解式 LLM verifier 都结构性失明；
> **(2)** 三种"自助式"提升验证算力的方式——多采样自集成、模型自己提判据、模型自己
> 加细 ROI——都不能修复失明，其中自助加粒度反而净负；
> **(3)** 能修复的是**专家供给新维度 + 非补偿否决门控 + 回归验收闸**的升维协议，
> 我们给出该协议在 23 个版本上的纵向记录和两个不可绕过性命题。

## 4.2 标题方向（等主表定型再敲）

1. **稳健版**（方法导向）：*Decomposition Is Not Self-Service: Expert-Gated Dimension
   Expansion for Verifying Fine-Grained Image Edits*
2. **对抗版**（负结果导向，需三条负曲线跑实）：*No Free Crank: Why Test-Time Scaling
   Fails to Fix Blind Visual Verifiers*
3. **发现版**（延续 07-30 方向 3 + 新元素）：*Blind Verifiers Don't Heal Themselves:
   Expert-Gated Scrutiny for Preservation Defects in Human-Centric Image Editing*

均无 "scaling law"、"self-evolving"（对手的词）、"MCP"、"active"。

## 4.3 三个 RQ 与证据映射（几乎全是存量）

| RQ | 主张 | 证据 | 状态 |
|---|---|---|---|
| **RQ1 失明** | 训练型 reward + 分解式 verifier 在 band 上漏检 | EditScore 坏图中位 9.19≈好图 9.20；AUROC 50/60 vs 72；EditReward 448² 硬伤 | ✅ 已有 |
| **RQ2 自助不灵** | (a) 多采样自集成不灵 | EditScore `num_pass`=1→8→32 扫描，画平坦曲线 | 🔶 便宜，一次离线跑 |
| | (b) 自提判据不灵 | LLM-as-a-Verifier 式分解（自列 sub-criteria、全局看图、补偿聚合）当 baseline | 🔶 便宜，纯 prompt |
| | (c) 自加粒度不灵 | sub-ROI 扩张：73/96 case 膨胀 467 个 sub-ROI，55.4%→50% | ✅ 已有（P6.6 存档），可控化重跑更硬 |
| **RQ3 什么灵** | 专家门控升维净正 | 主表 + 消融阶梯（含负对照）+ 仲裁器 A/B 对照（同一原语，判准严松之差，+1.1 vs FN 爆） | ✅ 大部分已有 |

RQ2 三条负臂是独门武器：把"曲柄"的三种摇法**逐一实例化并逐一证伪**。
(a) 打"加算力"，(b) 打 LLM-as-a-Verifier 的"分解就够"，(c) 打 SEED/GrowLoop 的
"自进化"。三条都便宜——(a) 现成开关，(b) 一个 prompt，(c) 已跑过、代码还在。

## 4.4 主图设计（这张图就是论文）

**Figure 2（核心图）：四条"摇曲柄"曲线。** x 轴 = 各自扩展量（采样数/判据数/ROI 数/
过闸维度数），y 轴 = band 漏检率或准确率：
- 曲线 1：EditScore 自集成 → 平坦；
- 曲线 2：自提判据分解 → 平坦或微升；
- 曲线 3：自加 sub-ROI → **下降**（负增长）；
- 曲线 4：专家门控阶梯（P6.5→P6.11→P6.15→仲裁器 A）→ 上升，且**用红叉标出被闸
  拦下的回退点**（sub-ROI、tier/重定位、仲裁器 B）。

红叉是点睛之笔：把 23 个快照的"尴尬历史"变成门控机制有效性的一手证据——
**闸不是装饰，它真的拦下过三次倒退**。没有别的 verifier 论文有这种带完整版本记录的
纵向数据，这是 `optimization_trail.md` + 快照体系白送的。

**Figure 1** 维持原计划：好/坏图分数分布小提琴图（EditScore 重叠 vs 我们分开）。

## 4.5 章节骨架

- **§1 Intro**：以 RQ1 数字开场（9.19 vs 9.20）；第二段立"曲柄"隐喻并预告三条负臂；
  第三段给机制和条件性结论。ActiveVision exam（Fable5 3.5% vs 人类 96%，加算力无用）
  当旁证引。
- **§2 Related Work**：LLM-as-a-Verifier（分解但补偿+全局 → baseline）；
  SEED/Ratchet/GrowLoop（自进化依赖客观 reward 或文本域，感知域无编译器 → 一段说清，
  不当反驳主靶）；EditReward/EditScore（训练型，主表对手）。
- **§3 Method**：M/P/F 三分 + taxonomy 门控 pipeline + **验收闸协议**（新维度候选 →
  held-out 回归验证 → 净正才合入，否则回退）。监督升级阶梯写成协议而非操作手册
  （framing 母文档 §10 已定写法）。
- **§4 Theory（半页到一页，三个命题）**：
  1. **非补偿命题**（已严格证明）：任何补偿型聚合不能实现否决约束 → 解释 RQ1
     为什么是结构性的、加数据救不了；
  2. **噪声鲁棒不对称定理**（07-29 §18 已严格证明）→ 解释门控为什么扛得住判分噪声；
  3. **随机提议塌陷命题**（2^-D 引理降格使用）：*在提议分布无先验信息的模型下*，
     同时不伤及全部 D 维的概率按 2^-D 塌陷 → 解释 RQ2(c) 为什么自助加粒度净负。
     **必须带条件句写**（"under an uninformed proposal model"），它是解释负结果的
     模型，不是普适定理。
- **§5 Experiments**：Table 1 主表（VIEScore / LLM-as-a-Verifier / EditReward /
  EditScore / Ours，band 漏检率为主指标）；Figure 2 四曲线；消融（门控 on/off、
  逐组件阶梯）。
- **§6 Honest limitations**：纵向证据是开发史、非预注册（故 RQ2 三臂要可控重跑）；
  单域（human-centric 写成 scope 不写成 limitation）；per-op 样本小。

## 4.6 千万别写的词（每个都对应一次已付学费的教训）

| 禁词 | 替代 / 原因 |
|---|---|
| ~~scaling law / lim Var→0~~ | 写 "conditional expansion"；Theorem 3 指数衰减公式整个删 |
| ~~self-evolving~~ | 对手的机制，我们的论点是它不灵 |
| ~~active observation / 主动观察~~ | 07-30 已否；用户已确认 MLLM 主动观察更差——这句话可写进 RQ2(b) 讨论 |
| ~~MCP / Semantic Planner 动态组合~~ | 发布形式，reproducibility 一句话 |
| ~~hierarchical / atomic~~ | 07-30 判过：没做到 / 没理论 |

## 4.7 从今天到成稿的增量清单（真的只有这些）

1. **存量收尾**（本来就要做）：补丁验证 → 主力版本定型（仲裁器版是头号候选）→
   合并 test264 出 band 主表 + 盲标 GT 补齐。
2. **新增负臂 (a)**：EditScore num_pass 扫描，一次离线批跑。
3. **新增负臂 (b)**：LLM-as-a-Verifier 式 prompt baseline，一个 prompt + 一次批跑。
4. **负臂 (c) 可控化**：P6.6 存档重算即可发论文；想更硬则在定型版本上重开
   `ENABLE_SUBROI_EXPANSION` 跑一次 test264。
5. **Figure 2 数据整理**：从快照和 trail 把阶梯与回退点整理成表——整理工作，非实验。

**没有 SFT、没有 reward model 训练、没有新数据集构建、没有 MCP 工程。**
数据集构建、偏好规则、reward model、SFT/RL 全部原封不动留给 Paper 2。且 Paper 2 的
动机因 Paper 1 的负结果**更硬**："自助式验证 scaling 已被证伪，所以下游对齐必须用
专家门控 verifier 当 reward"——两篇的钩子比原来任何一版都咬得紧。

---

## 5. 决策登记

| 决策 | 内容 | 状态 |
|---|---|---|
| Paper 1 范围 | 只做 verifier；不做数据集构建 + SFT + reward model + RL（全留 Paper 2） | ✅ 用户确认 |
| Headline | finding（失明）+ 负结果（自助 scaling 不灵）+ 机制（专家门控升维） | ✅ 用户认可方向 |
| 拒绝 | #3 的 scaling law headline、MCP 框架、Theorem 1-3 原样式 | ✅ 本对话论证 |
| 回收 | 补偿/非补偿形式化进 Method；LLM-as-a-Verifier 进 baseline；EXP2 降级为带负对照的诚实消融 | ✅ |
| 待办 | Gemini 侧 MEMORY.md 的"关注点切换"建议改回（未经用户签字） | ⬜ 用户处理 |
| 流程闸 | 换 framing 提议必须先过"证据现在存在吗"闸；需新实验类别的进 Paper 2 / future work | 建议采纳 |

---

*（全记录结束。本文件为 2026-07-31 定题收束的权威记录，与 `PAPER1_SCOPE_AND_GONOGO_PLAN.md`
的范围计划、`PAPER1_DISCUSSION_LOG_20260730.md` 的路线甲讨论共同构成 Paper 1 的定题文档链。
写作时以 §4 为纲。）*
