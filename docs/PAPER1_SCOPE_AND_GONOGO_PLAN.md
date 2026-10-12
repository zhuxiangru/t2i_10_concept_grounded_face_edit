# Paper 1 收缩方案 + go/no-go 预检 + baseline 部署调研

> 用途：记录 2026-07-28 敲定的 Paper 1（评估器/scorer 论文）范围收缩决策、投入前必跑的 go/no-go 预检协议、以及 EditReward/EditScore 两个命门 baseline 的本地部署调研结论。
> 与 `RUBRIC_SCORER_PAPER_FRAMING.md` 平级：那份是 framing/理论底稿，这份是**范围 + 可执行计划**。
> 定位承接：Paper 1 = 评估器 + 方法论（本文件）；Paper 2 = 用冻结 scorer 当 reward 做 GRPO/OPD 训练编辑模型（见 `docs/STRATEGIC_PLANNING_LOG.md` §5，不在本文件范围）。

---

## 0. 一句话范围

Paper 1 收缩成一篇**低工作量、高复现的 eval-track scorer 论文**：不微调图像编辑模型，最多用 Paper 1 的数据蒸馏一个轻量打分模型。成败压在一件事——**主对比必须打在 expert-only reversal band 的微缺陷轴上，不是聚合一致率**。

---

## 1. 核心决策（2026-07-28 多轮敲定）

### 1.1 复现焦虑的解法：人工反馈退出复现表面
- 用户最初焦虑：人工反馈难定量 → 论文难复现 → 没法和机器打分同类比。
- **解法**：把"artifact 构建"和"被评估的方法"分家。scorer 一旦冻结发布（SOP + 代码 + 可选蒸馏模型），它和 CLIP/PickScore/EditReward 是**同一个复现标准**——别人靠发布冻结权重，你靠发布冻结 SOP。"这个 scorer 是人帮着调出来的"**不进复现表面**，正如"CLIP 是 OpenAI 用你搞不到的数据训的"也不进任何用 CLIP 的论文的复现表面。
- 人工成本 = Paper 1 报告一次的构建代价，**不是每次改进都要复现的东西**。
- scorer-vs-scorer 在固定 benchmark 上比对（跑分、算与人类 GT 的相关性）= 和机器打分同类**完全一样的复现方式**。焦虑消解。

### 1.2 三个交付物（+ 定位提醒）
1. **发布的带专家标签评测集**（reversal-band cases + 盲标 GT）
   - ⚠️ **定位**：当"发布的 artifact"（利复现），**不当 headline benchmark contribution**。理由：`RUBRIC_SCORER_PAPER_FRAMING.md` §9 已锁死"这是 scorer/pipeline 工作，不是 benchmark"；且 benchmark 地盘挤（FED-Bench/PICABench/GEditBench）。
2. **rubric 构造理论 + 流程**（axis-guarded gate、监督升级阶梯、regression-gate）= **头号新颖点**。
3. **蒸馏得到的轻量 scorer**（可部署 artifact + Paper 2 的 reward 接口）
   - ⚠️ **定位**：当"低人工学生"——用 1/N 人工标注把 SOP 教师蒸成推理时轻量模型，**赢在 label efficiency + 可解释，不是数据规模**。绝不摆成"我训得比 EditReward 好"（人家 20 万对，拼规模必输）。

### 1.3 明确边界
- **不微调图像编辑模型**（editor SFT/RL 是 Paper 2 的事）。
- 最多**蒸一个打分模型**。
- SFT 数据过滤对照实验 = **可选加分**，加了更有说服力，砍了不塌（前提：投 eval track + forward-reference Paper 2 作为外部价值承诺）。
- T2I generation = **低成本迁移臂**（现状 scorer 70%+/90%+），白赚 generality claim；标题用上位词 `text-guided image synthesis`，不写 editing/generation 并列。

---

## 2. 主对比设计：2×2 表 + reversal-band 指标

### 2.1 主表结构

| | LLM-judge 类 | Trained-model 类 |
|---|---|---|
| **Baseline** | VIEScore | EditReward / EditScore |
| **Ours** | SOP/agent judge（**头号新颖点**） | 蒸馏学生（**可部署 artifact**） |

- "Ours"主角 = SOP judge（可解释、低人工 = novelty）；蒸馏模型 = 配角（跑得快、已发布）。
- 别让两个 Ours 混着说，主表要能看清谁在赢。

### 2.2 赢在哪根轴（命门）
- **必须赢在 reversal band / preservation-critical / 微缺陷轴**，不是聚合一致率。
- 理由（`RUBRIC_SCORER_PAPER_FRAMING.md` §8 + §13-P4b）：
  1. EditReward/EditScore 是 2025 专门训的 human-aligned reward，聚合轴拼规模拼不过。
  2. Paper 1 的 RQ1 headline 恰恰是"聚合一致率是坏验收标准"——在聚合上赢等于自拆。
- 聚合分只配 intro 一句带过（打平 CLIP/PickScore 那档）。

### 2.3 "赢"要经得起的三个反问
1. **场景原则性预注册**：用 preservation-critical 微缺陷 / expert-only reversal 这种可独立定义的判据划分子集，写进方法，别事后挑 case。
2. **GT 是盲标多专家**：不是自己团队标的，否则被"一个偏严标注者的私人品味"一枪打死。
3. **聚合轴别翻船**：理想是"难 case 大赢、易 case 打平"。"难 case 赢、易 case 输"会招怀疑。

### 2.4 baseline 的两种用法（一种可以一种不行）
- ❌ **把 EditReward 放进 Ours scorer 内部当组件**：一旦内含，就不能声称"打败 EditReward"；毁掉"无需训练型 reward"的差异性；给 less-is-more 塞黑箱。
- ✅ **当 data-selection 流程的粗筛前置（coarse→fine）**：EditReward 做便宜第一道粗过滤，你的 scorer 做第二道抓微缺陷。**主对比表里 Ours 仍是单独 fine scorer**（不含 EditReward），头对头不被污染，且强化"它们只配当粗闸、我们提供细闸"的定位。
- ❌ **拿 EditReward/EditScore 当"判断我 scorer 好不好"的尺子**：错且自杀。尺子只能是**盲标专家 GT**，EditReward/EditScore 和你一起被这把尺量，是参赛选手不是标准答案。用竞争对手当 GT 会把你自己限死在它水平，且否定你"它在 band 上是瞎的"这个核心发现。

---

## 3. 【最先跑】go/no-go 预检协议

> 这是投入前最便宜、无论结果如何都会进论文的实验。对应 `RUBRIC_SCORER_PAPER_FRAMING.md` §8 命门预检。

### 3.1 决策逻辑
- 拿 EditReward/EditScore 在你的细粒度数据上打分：
  - **若它在 reversal band 上就已经够好（漏检率低）** → 你的 rubric 工作白做，直接用它筛数据去做 editor 微调（跳 Path A/Paper 2），省下整个 rubric 优化。
  - **若漏检率高**（§16.1 盲区定理预测会高）→ 工作更稳，且"现有训练型 reward 在 reversal band 只有 X%"= Paper 1 的 **Figure 1 / 全篇 motivation**（打最强对手，比自家自动反馈震荡实验还硬）。
- **两个结局都有牌**：稳赚不赔。

### 3.2 测量陷阱（必须避开，否则假绿灯诱你收工）
- **别在聚合准确率上做这个 go/no-go。** 简单 case 会把难 case 的惨状稀释盖住。
- 算例：80% 简单 case（EditReward 95%）+ 20% reversal band（EditReward 55% ≈ 掷硬币）→ 聚合 = 0.8×95 + 0.2×55 ≈ **87%**，看着很棒，但它在真正决定数据质量的 20% 上是瞎的，会把带微缺陷的图对放进训练集。
- **正确做法**：只在 reversal-band 子集上、用盲标专家 GT 算指标。

### 3.3 核心指标（对齐 FP 优先原则，见 memory `feedback_fp_priority`）
- 对 data selection 最致命的错误 = **把坏编辑判成好、放进训练集**。
- **核心数字 = reversal band 里"真坏"的 case 中，被 EditReward 放过去的比例（漏检率 / miss rate）。**
- 不是总体准确率。低 FP（不把坏图当好图）优先。

### 3.4 执行步骤
1. **框 reversal-band 子集**：从已有标注数据里，取"粗判打高分或打平、preservation 敏感（人脸/妆容/身份/局部光照/边界渗色）"的 case。
2. **盲标 GT**：专家在看不到任何 scorer 分数的情况下，标每个 case 好/坏 + 缺陷类型；2-3 位专家、报一致性。
3. **跑 baseline**：EditReward + EditScore 在这些 case 上打分（部署见 §4）。
4. **定 pass/fail 阈值**：EditReward 输出是未校准相对分 → 用 pairwise 或在校准集上定阈值；EditScore 是 0-10 分 → 直接定阈值。
5. **算漏检率**：真坏 case 中被判 pass 的比例。分维度/缺陷类型细分。
6. **go/no-go 判据**：
   - 漏检率低（如 < 15-20%）→ 考虑直接用它、收掉 rubric（但注意 §3.5）。
   - 漏检率高 → rubric 工作成立，此数字进 motivation。

### 3.5 两个实操提醒
1. **先确认跑得动**：EditReward/EditScore 在通用编辑上训，你的细粒度人脸/妆容是 OOD——先确认能吐出可比较分数（见 §4）。
2. **"筛数据够用" ≠ "当 RL reward 够用"**：就算它在 band 上到 80%，做粗筛可能够，但当 GExPO/OPD 的 reward（需更高保真、否则 reward hacking）未必够。别把一个门槛的通过当两个都通过。

---

## 4. baseline 部署调研结论（2026-07-28）

> 目标硬件：A800 80GB，1/2/4 卡。结论：**两个都能在 1 卡 A800 跑，都能薄包成 API。EditScore 更好部署。**

### 4.1 EditReward（arXiv 2509.26346，TIGER-Lab，ICLR 2026）
- **发布状态**：已完整发布。GitHub `TIGER-AI-Lab/EditReward`；HF checkpoint 两个变体（MiMo-VL-7B-SFT-2508 底座 / Qwen2.5-VL-7B 底座）；200K 偏好数据集也公开。
- **规模**：~8B 全量权重（非 LoRA）。无更大变体。
- **许可证**：代码 MIT，权重 Apache-2.0，研究使用无障碍（数据集 CC-BY-NC，不影响推理）。
- **显存**：8B bf16 ≈ 20-24GB，**1 卡 A800 绰绰有余**。
- **接口**：transformers-only（有自定义 reward head，**不支持 vLLM**）。输入 =(指令, 源图, 编辑图)，输出 = 标量 reward（RankNet 头，相对分，适合 pairwise 排序而非绝对阈值）。依赖锁死 `transformers==4.57.0` / `torch 2.5.1+cu124`，建议独立 conda 环境。
- **API 包裹**：【薄包】FastAPI wrapper 实例化 `EditRewardInferencer`，约半天。
- ⚠️ **分辨率硬伤**：config 硬编码 `max_pixels=200704`（≈ 448×448 等效），训练/推理一致。**微小缺陷基本不可见**。改大偏离训练分布。→ **这条直接强化你的论文动机**：连专门训的 reward 都把图压到 448² 看，物理上就看不见微缺陷（呼应 §23 L-A 有效分辨率不足）。

### 4.2 EditScore（arXiv 2509.23909，VectorSpaceLab/智源，ICLR 2026）
- **发布状态**：已完整发布，有 PyPI 包 `pip install editscore`。GitHub `VectorSpaceLab/EditScore`；HF 6 个模型。
- **规模**：全是 LoRA adapter（需下对应 Qwen 底座）。EditScore-7B/32B/72B（Qwen2.5-VL）+ Qwen3-VL-4B/8B/32B。README 称 Qwen3-VL-8B ≈ 旧 72B 水平。
- **许可证**：Apache-2.0（72B 底座是 Qwen license，研究可用）。
- **显存**：7B / Qwen3-VL-4B/8B ~10-18GB → **1 卡轻松**；32B ~66GB → 推荐 2 卡 TP=2；72B ~145GB → 需 4 卡 TP=4。
- **接口**：生成式 VLM-as-judge，两个 prompt（SC 指令遵循+一致性、PQ 感知质量）输出 JSON，`overall=sqrt(SC×PQ)` 0-10 分。**Pointwise**。`num_pass>1` 自集成提精度。
- **vLLM**：官方推荐路径，构造函数直接暴露 `tensor_parallel_size`，多卡开箱即用。
- **API 包裹**：【薄包，接近开箱】FastAPI 建 `EditScore` 实例调 `evaluate`/`batch_evaluate`；或 merge LoRA 后 `vllm serve` 走 OpenAI API + 客户端复现打分 prompt（`vie_prompts.py` 公开）。
- **分辨率**：无硬编码 resize，但 vLLM 默认 `max_model_len=1536` → 每张图 ~620² 等效；**可手动调大 max_model_len**（7B 显存无压力），比 EditReward 灵活。

### 4.3 部署矩阵

| 配置 | EditReward (8B) | EditScore |
|---|---|---|
| 1 卡 | ✅ 轻松 (~20GB) | ✅ 7B/Qwen3-VL-4B/8B 轻松；32B 勉强 |
| 2 卡 | 无收益 | ✅ 32B 舒适 (TP=2) |
| 4 卡 | 4 实例提吞吐 | ✅ 72B (TP=4) 或 32B×2 |

### 4.4 推荐部署
1. **EditScore 优先**（更好部署）：Qwen3-VL-8B 单卡（官方称达旧 72B 水平）+ ~100 行 FastAPI；冲最高精度用 4 卡 72B + `num_pass` 自集成。
2. **EditReward** 单卡 + FastAPI 薄包，注意 pinned 依赖用独立环境；输出相对分，用 pairwise；**448² 分辨率是硬伤**，微缺陷检测大概率看不见——这既是 go/no-go 里它可能漏检的原因，也是论文动机的实证。

---

## 5. baseline 训练范式对比（2026-07-28 深挖，决定我们对标什么）

> 关键结论：**两者训练方式完全不同，且只有 EditReward 用真人 pair；EditScore 用 GPT-4.1 伪标、pointwise、不用 pair。** 我们对标训练**配方**（为公平+复现），但赢点不在配方（见 §6）。

| | EditReward (2509.26346, TIGER-Lab) | EditScore (2509.23909, 智源) |
|---|---|---|
| 训练目标 + loss | 全参训练；判别式 reward head；**RankNet 排序 loss**（多维高斯不确定性，每维输出 μ+log σ，`L=−log P(I_h≻I_l)`） | **标准自回归 SFT**（LoRA rank32），把打分当 "conditional text generation"，输出 reasoning+分数；无排序 loss |
| 数据单位 | **Pairwise 偏好对**（底层保留 4-点 Likert pointwise） | **Pointwise 绝对分** |
| 监督信号来源 | **真人专家**（3 组交叉核对，拒众包/闭源伪标）；两维度 Instruction Following + Visual Quality 分开标；IAA α≈0.60-0.67 | **GPT-4.1 蒸馏伪标**（不是人！）；SC+PQ+reasoning，按 group-max/std 过滤 |
| 数据合成用编辑器 | 6 开源：Step1X-Edit、FLUX-Kontext、Qwen-Image-Edit、BAGEL、Ovis-U1、OmniGen2（GPT-Image/Seedream 只当动机基线，**不进训练**） | 从 11 池随机选 5：上述 + gpt-image-1、Gemini-2.5、OmniGen 等 |
| 源图/指令来源 | 复用 6 已有 benchmark（9,557 指令-图对）；每组 12 候选抽 7 | 图像自筛；**指令 Qwen-2.5-VL-72B 生成** + K-center 去重；每组 5 候选 |
| 规模 | **200K = 偏好对数（不是图数）**；bench ≈ 500 组 | 训练 70K + RL 60K；bench 3,072 对 |
| 部署含义 | 自定义 head → **只能 transformers 跑**（见 §4.1） | 纯文本生成 → **vLLM 开箱**（见 §4.2） |

**一句话差异**：EditReward = 真人 pairwise + 判别式 head；EditScore = GPT-4.1 伪标 pointwise + 生成式 SFT。

---

## 6. 三层 scorer + 配方 vs 赢点（别成为 EditReward 第三名）

### 6.1 三层别混
1. **rubric / SOP judge** = **headline**，**不需要神经网络训练**，就是 SOP + 工具流程（可解释、低人工 = novelty）。
2. **蒸馏学生模型** = "模仿他们训"的那个，用 **EditScore 的 pointwise-SFT 配方**训出来，快、可部署 = artifact。
3. EditReward/EditScore = baseline。

### 6.2 配方可以抄，赢点不在配方
- 抄训练配方**只为对比公平 + 可复现**，训练方法**不是贡献**。
- 贡献 = ①rubric 本身；②rubric 标出的高保真数据（可标几百万，见 §7）；③蒸馏学生只是**证据 artifact**。
- **"同配方换老师"的毁灭性对比**：同一 pointwise-SFT 配方，EditScore 从 **GPT-4.1** 蒸（微缺陷轴上瞎）、我们从 **rubric** 蒸（看得见）→ 学生在 reversal band 上打败 EditScore → **证明赢在数据/老师，不在算法**。这与 Paper 2 "reward fidelity > algorithm" 同构。
- ⚠️ 只抄配方、不 foreground rubric + finding = 变成"EditReward 第三名"，无 novelty。学生模型要摆成"承载 finding 的 artifact"，不是"我训了个更好的 reward model"。
- 现成便利：SOP judge 本就输出 reasoning + 各维度分 = EditScore sharegpt SFT 格式的**现成训练数据**，连格式都不用改。**走 EditScore 的 pointwise-SFT-从自家 judge 蒸，不走 EditReward 的 pairwise-RankNet 全参**（后者要 pair + 更重）。

---

## 7. 2D competitive map + 两个顺序约束（修正"拼规模输"的错判）

### 7.1 资产真相 + competitive map
- 资产 = **几百万原始编辑数据（未标注）+ 几百条人工标注 + 能自动标注的 rubric**。
- 关键：**rubric = 标注函数，建好后每条标注人工成本 → 0**。
- 竞争不是"谁人工 pair 多"（拼这个输，EditReward 20 万人标），而是 **(微缺陷保真度) × (标注成本/可扩展性)** 二维：

| | 微缺陷保真度 | 成本/可扩展性 |
|---|---|---|
| EditReward | 中（真人但粗维度、448² 看不见微缺陷） | 贵，封顶 20 万（人工预算锁死） |
| EditScore | 低（GPT-4.1 老师，微缺陷轴上瞎） | 便宜、可扩展 |
| **我们** | **高**（专家校准 rubric，ROI 级） | **便宜 + 可扩展（几百万）** |

→ 我们占**他们俩都够不到的角**：又准又便宜。这就是 framing §265 "两个轴反向移动 = less-is-more"：**打破了他们各自卡住的"便宜 XOR 看得见"权衡**。拼**高保真标签的产出规模**我们碾压（rubric 几百万 vs 人工 20 万 vs GPT-4.1 瞎标 7 万）。

### 7.2 两个必守约束
- **约束 1（防循环论证）**：先小样本验证、再规模标注，顺序不能反。链条：①几百条人工搭 rubric → ②在**几百条盲标专家 GT reversal band** 上验证 rubric 打败 baseline（主表）→ ③**验证通过后**才用 rubric 标几百万。几百万是**验证的下游产物，不是证据**。核心保真度主张**只需几百条**。
- **约束 2（蒸馏天花板）**：学生 ≤ 老师。rubric 标的几百万训出的学生**最多逼近 rubric 保真度，超不过**。几百万买的是**速度 + 覆盖**，不是"比 rubric 更准"。**rubric 始终是保真度天花板和 headline，学生是配角。**

---

## 8. 最小版 vs 加强版 Paper 1（松紧度）

- **最小版（最轻）**：rubric + 几百条盲标 reversal-band 评测集 + go/no-go。核心主张（rubric 打败 baseline）即成立。几百万不出场。
- **加强版（更有说服力，砍了不塌）**：+ 蒸馏学生（用 rubric 标的几百万训），拿下"同配方换老师打败 EditScore"那一行主表。用上数据量优势。
- **均不含**任何编辑模型训练（那是 Paper 2）。

---

## 9. 下一步 action items

1. **【最优先】** 部署 EditScore（Qwen3-VL-8B 单卡 + FastAPI 薄包），跑通打分。
2. 部署 EditReward（独立 conda 环境 + FastAPI 薄包）。
3. 框 reversal-band 子集 + 组织 2-3 位专家盲标（§3.4）。
4. 跑 go/no-go：算两个 baseline 在 band 上的漏检率（§3.3）。
5. 按 go/no-go 结果决策：收工去 Path A / 或坐实 Paper 1 + 拿到 motivation 数字。
6.（加强版，可选）验证 rubric 后，用它标几百万 → EditScore 配方蒸学生 → 补主表"换老师"行。

---

*（本文件为可执行计划。framing/理论见 `RUBRIC_SCORER_PAPER_FRAMING.md`；两论文拆分见 `docs/STRATEGIC_PLANNING_LOG.md`。核心命门 = §2.2 赢在 reversal band，§3 go/no-go 别看聚合只算 band 漏检率。范式对标见 §5，赢点=rubric+高保真数据不在训练配方见 §6，规模优势+两个顺序约束见 §7。）*
