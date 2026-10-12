# 结构化指令（Structured Prompt）路线定稿对话记录 — 2026-08-06

> 本文档完整记录 2026-08-06 会话的全部讨论与决策，含：context-scaling 论文判读、
> Paper1+Paper2 合并定位的历史记录找回与落档、mask 通道否决、JSON 训练指令定稿。
> 相关记忆条目：`project_structured_prompt_planner_20260806`、`project_paper_merge_rlaif_decision_20260804`。
> 前置权威文档：`PAPER1_FOCUS_DIALOGUE_20260731.md`（已被本文档记录的合并决策取代）、
> `RUBRIC_AS_REWARD_DIFFERENTIATION.md`、`PAPER1_SCOPE_AND_GONOGO_PLAN.md`。

---

## 0. 最终结论速览（TL;DR）

1. **文章定位（2026-08-04 讨论，2026-08-06 正式落档）**：Paper1 + Paper2 合并为一篇
   RLAIF 系统论文。headline：*agentic、视觉 grounded、非补偿的 rubric verifier 当抗
   hack 的 reward 机制，把现成 editor（BAGEL）训得可测量地更好，并证明它打赢 naive
   judge reward（naive judge 对细粒度缺陷失明）*。取代 07-31 的 verifier-only 定位。
2. **mask 通道整体否决（2026-08-06）**：中转 API 不支持 mask 输入。bbox-当-mask、
   SAM 局部重绘、gpt-image-2 mask-edit 全部作废。
3. **结构化 JSON 的落点（2026-08-06 定稿）**：不喂闭源 gpt-image-2（探针取消），
   改为 **BAGEL SFT 的训练指令格式**。生成侧维持 NL + best-of-N + verifier 选好图；
   指令侧把原始指令 + verifier 判断依据合成高信息密度 JSON（hindsight instruction
   relabeling）；训练侧 (源图, JSON指令, 目标图) SFT，NL vs JSON 双臂当 ablation。
4. **理论依据**（context-scaling 论文，经用户更正后的准确读法）：JSON 收益的成立
   前提 = **模型在 SP 分布上训过**（Qwen-Image 是重训的，不是零样本）。所以正解是
   把 JSON 训进自家 editor，而不是赌闭源模型读得懂。

---

## 1. 起点：context-scaling 论文判读（2026-08-06 第一轮）

### 1.1 用户的原始提议

背景：之前在重生成策略上"打算采用全图重跑，放弃了改写 prompt"。用户重新考虑：
既然有 verifier，全图重跑可以有花样——参考 ByteDance Seed 的 context-scaling 文章
（https://heheyas.github.io/context-scaling/），把 prompt 改写成 JSON 结构化格式，
甚至加上 bbox。这些信息全是现成的：哪里该改、哪里不能改、颜色要如何、光线要如何，
都有 bbox 和拆解的指令。设想：把结构化 JSON 发给 gpt-image-2 做修改——planner
（结构化改写）+ executer（gpt-image-2）分工。用户自己也观察到"结构化的输出效果更好"。

### 1.2 论文内容摘要（Scaling Properties of Text Conditioning in Visual Generation, ByteDance Seed 2026）

- **核心论点**：caption 的**信息量**（不是长度）是 text-to-image 的第四个 scaling 轴
  （与模型、数据、算力并列）。拉长自然语言只是加同义改写，结构化 prompt 才稳定提升。
- **两个信息量度量**：GPG（Grounded Perplexity Gain，白盒，冻结 VLM judge 算 caption
  token 在图像揭示后的 log-likelihood 增益）；ED（Effective Detailness，黑盒，属性
  元组对 F0.5 打分，幻觉罚得比遗漏重）。二者 Spearman ρ=0.96。
- **Scaling law**：15 个受控训练配置下，收敛 diffusion MSE 随 GPG 线性下降
  （r=−0.984），随 ED 幂律下降（r=−0.971）。
- **质量分解**：Diffusability（caption 格式给的天花板）× Promptability（prompter
  够不够到天花板）。
- **结构化 schema（含 bbox）**：全局 intent、scene 块、逐元素条目（显式 bbox、深度、
  材质、姿态）、元素间 relationships（引用 bbox）、photography 块。六级嵌套 L5–L10
  逐组恢复字段，GPG 112→210，loss 0.4466→0.4370。**ablation：scene background 最重要
  （删掉损失 42 GPG nats），bbox 第二**。
- **Schema 构造**：五专家冻结栈——Seed-VL（语义）、Sapiens（133 姿态关键点）、
  DepthAnything V2（深度）、SAM 2.1（mask/遮挡）+ reconciling VLM。
- **Prompter 训练**：SFT on SP 分布 → 图像 grounded CoT 冷启动 → verifier 门控的
  on-policy 自蒸馏 RFT。结构分 4.9→7.6。
- **Agentic refine–render–judge 循环**：按 judge 批评改写命名字段，~4 轮饱和；
  训过的 prompter 平均 ~2.3 轮到 PASS。
- **关键对照**：同预算下用自然语言 caption 重训几乎无提升（GeoMean 36.5 vs 36.1），
  换结构化接口跳到 72.5——**增益来自接口本身**。
- 测试模型：backbone Qwen-Image / BAGEL；prompter Qwen3.5 家族 0.8B→397B
  （GenEval++ 46.4%→86.8%）；baseline 含 GPT-Image-1、FLUX.1 Dev、Emu3.5 等。
  最终系统 GenEval 0.94、DPG 90.71、WISE 0.89。

### 1.3 第一轮判读结论（后被 §4 部分修正）

- **"直接拿论文工具改图"不可行**：论文的编辑 = 改 JSON 字段后从 JSON **重画整图**。
  对真实源图（pico 等真人照片），从提取的 JSON 重画整图必丢身份和 must-preserve
  区域的像素保真——JSON 再详尽也不是像素。人脸编辑里身份就是最大的 must-preserve，
  此路直接排除。
- **用户方案与论文不同且更适合我们**：源图不丢，JSON 当**编辑指令**发给编辑模型，
  保真靠源图像素，JSON 只负责"哪里改、怎么改、哪里不许动"。planner/executer 分工
  与论文 prompter + backbone 同构。
- **我们的优势**：JSON 字段零成本现成——Detector bbox、Classifier 的 M/P/F 拆解、
  verifier 逐 DP 诊断（颜色/光线要求）。论文靠五个专家模型造的信息，我们 pipeline
  本来就吐。refine–render–judge 循环我们也有对应物（gen→verify 闭环的逐 DP 诊断）。
- **用户"结构化输出效果更好"的经验被论文定量化了**：起作用的是信息量非长度。
- **第一轮遗留风险点**（当时的表述）：gpt-image-2 是否遵循文本里的 bbox 坐标未验证；
  当时提出 mask 通道兜底 + 三臂探针（NL / JSON / JSON+mask）——**这两条后来都被推翻**，
  见 §3、§5。
- **定位**：数据收集阶段提升生成质量的工具，不进论文 claim。NL vs 结构化的失败重试
  配对顺手构成 DPO 偏好数据。

---

## 2. 历史记录找回：Paper1+Paper2 合并定位（2026-08-04 讨论的落档）

### 2.1 找回过程

用户指出：最近一次关于文章选题的讨论（提到 SAM 的那次）重新确定了文章定位
（Paper1+Paper2 结合），但好像没记录下来。搜索确认：讨论发生在 **2026-08-04 下午**
（transcript `24f2f40f-bc52-41e9-a19f-90e940b82e48`，本地 Claude 会话记录）。
注意该讨论提到的是 **SAM**（做 mask 局部重绘），不是 SAM3。当时会话结尾明确说
"等你正式拍板才改 scope 记忆"，随后话题转去数据收集，拍板环节漏掉——这就是没
记录的原因。用户 2026-08-06 查询此记录即视为正式拍板，已落档。

### 2.2 讨论完整脉络（2026-08-04）

**触发**：
- 外部讨论批评："没有直接产品，有效性不好说；作为数据筛选工具，无法从数据质量
  角度说明。"
- 用户博士后导师判断：**纯 verifier 论文投不中，顶多碰上不专业审稿人才 borderline**。

**定位翻转过程**：
1. 用户先提"verifier 进编辑 agent 闭环"（planner + executer + verifier + SAM mask
   局部重绘 + 多轮，每次都在第一次生成图上编辑避免分布偏移，mask 周围拼回原图并
   处理硬边缘）。
2. 第一轮回应：拆开"verifier 驱动循环"（好，回应批评一）和"自造编辑栈"（陷阱：
   组件稀释 verifier 主角地位、接缝伪影是审稿 bait）。建议薄循环：executer 用现成
   editor 黑盒，verifier-guided best-of-N。
3. 讨论合并选项时的初始判断：BAGEL 还没训（SFT/RL 都是计划），合并 = 把 Paper1
   押在不存在的 RL 结果上，是方差最大的路 → 推"Paper1 独立 + 测试期 best-of-N
   薄循环"。
4. **导师的判断进来后结论翻转**：如果 verifier-only 本来就发不出去，"两篇分开保护
   Paper1"的防火墙就没有保护对象。前提一变，合并从"最高风险"变成"verifier 唯一
   能落地的载体"。
5. 合并不是稀释 verifier，反而给它最强框架：RLAIF 做生成式编辑的中心难题是
   **reward hacking**——naive VLM judge 当 reward 会被 policy 钻空子。verifier 的
   三样东西（VLM 在 reversal-band 微缺陷上失明、非补偿 min 聚合、专家门控
   refinement）**正好是"为什么我们的 reward 不会被 hack、能抓细粒度缺陷"的答案**。
   失明 finding 从孤立评测结论升级为 reward 设计的动机。

**新定位（正式）**：Paper1+Paper2 合并为一篇 RLAIF 系统论文。headline 一句话：

> 一个 agentic、视觉 grounded、非补偿的 rubric verifier，当 reward 机制，把一个
> 现成 editor（BAGEL）训得可测量地更好；并证明这套复杂 verifier 比 naive judge
> reward 强——因为 naive judge 在细粒度缺陷上失明。

这一句同时接住三方压力：导师（不是纯 verifier，是能训出更好 editor 的 reward
系统）、外部批评（有产品形态、效果可见）、RaR family（agentic + 多模态 + 离线，
见 `RUBRIC_AS_REWARD_DIFFERENTIATION.md`）。

**最小可辩护脊柱**（降险顺序，防 scope 膨胀）：
1. verifier（已有）；
2. SFT BAGEL（先拿到能用的 policy）；
3. **best-of-N 探针**：verifier 选 N 选 1，几天出结果。跑通 = reward 信号够好、
   支撑上 RL；跑不动 = RL 之前止损。同时是论文 baseline/ablation（RL 应打败或以
   更低推理成本追平 best-of-N）；
4. RL。

即使 RL 卡住，手里还有"SFT + verifier 筛选"垫底。DPO / 蒸馏 RM + GRPO 是扩展非
必要件。技术澄清：**DPO 不需要 reward model；需要 RM 的是 GRPO**（DPO 的 reward
是隐式的，别把 DPO 当 GRPO 前置搭进流水线）。

**同场衍生的配套决策**（各自已入 memory）：
- rubric-as-reward 谱系区分（名字被 RaR family 占，五篇全文本域；我们的差异 =
  agentic pipeline + 多模态 + 非补偿 grounded + 离线；related work 必引必区分
  RaR 原篇 + Chasing the Tail）；
- verifier = 离线数据引擎（慢只杀在线 reward 不杀方法；abstain 特性天生只配离线）；
- 失败样本 = DPO 负例不是浪费（10 张过 1 张对造 DPO pair 接近理想；FN 污染 →
  只用重度失败当 lose）；
- 级联预筛是成本根（generation 便宜、verifier 贵，砍"对明显烂图跑完整 verifier"）；
- 别写成数据集论文（规模拼不过 pico-banana-400k，丢掉最强资产）；
- verifier 对拼接伪影失明（它查编辑合规，不查接缝/inpaint 痕迹——当时的缓解方案
  是用原生 mask-edit + harmonization 抽检，**该方案现已随 mask 通道一起作废**，
  但"verifier 对拼接伪影失明"这个事实本身仍然成立且重要）。

### 2.3 落档动作

- 新 memory：`project_paper_merge_rlaif_decision_20260804.md`，标记**取代**
  `project_paper1_focus_decision_20260731`（verifier-only）；
- 旧条目在 MEMORY.md 索引中加"⚠️已被取代"警告。

---

## 3. mask 通道整体否决（2026-08-06 用户确认）

**事实**：我们走的中转 API **不支持 mask 输入**。

**因此作废的整条线**（均出自 08-04 讨论）：
- bbox 当矩形 mask（外扩几像素 → 矩形 mask → mask-edit 重绘 → verifier 复检）；
- SAM 精细 mask（原本作为"bbox 圈进背景出问题时"的升级选项）；
- gpt-image-2 原生 mask-edit（原本作为避免手工拼接接缝的方案）；
- "verifier + SAM mask 局部重绘"整个方案——**经验证已否掉**。

**影响**：
- 结构化 JSON 成为唯一可测的定位手段；bbox 只能以文本形式进 prompt，无硬约束兜底。
- 验证设计从三臂（NL / JSON / JSON+mask）缩成两臂（NL vs JSON）。副作用是实验更
  干净：测的就是纯粹"结构化文本有没有用"，没有"增益其实来自 mask"的混淆解释。
- 风险升高：gpt-image-2 对文本 bbox 的遵循度从"值得探针"变成"路线命门"（此风险
  随 §5 的定稿而解除——不再依赖闭源模型读 JSON）。
- 当时提出的退路：bbox 翻译成自然语言空间描述（"左眼区域"、"嘴唇及周围皮肤"），
  语义定位比数字坐标更贴编辑模型训练分布，可当零成本第三 prompt 变体。

---

## 4. 关键事实更正：Qwen-Image 是重训的，不是零样本（用户更正）

### 4.1 原判读的偏差

第一轮判读曾表述为"Qwen-Image 是冻结 backbone，没做微调，零样本吃 JSON"。**这不准确。**

### 4.2 用户给出的准确读法

- **Diffuser（Qwen-Image backbone）不是冻结的**：最终系统（GenEval 0.94）中，
  作者用大量 **图像 + 结构化 JSON 标注** 对 Qwen-Image 的扩散模型部分做了微调/重训
  （参见论文 Table 2："Matched NL + Qwen-Image" vs "Ours (Qwen-Image)" 的对比）。
- **zero-shot 指的是哪部分**：论文 §3.1 / 图 3 的**探针实验**——在预训好的
  Qwen-Image 上输入同一内容的不同形式（NL vs SP），证实结构化 JSON 含更多可被
  模型恢复的信息。这是信息量论证，不是最终系统。
- **能力分解**：Diffusability × Promptability 中，Diffuser 端是训出来的。

### 4.3 修正后的结论

- **Qwen-Image：确定支持且极其适合**——但前提是模型在 SP 分布上**训过**，且输入是
  规范的高信息密度 JSON。
- **gpt-image-2：未知，且极可能无法直接解析显式坐标**。闭源 API 内部有 prompt
  改写/upsampling 黑盒；对 `<box 28 564 464 786>` 这类数字坐标，大概率当纯文本
  拼接，甚至可能反作用（渲染成图上文字干扰）。
- **推论**：**JSON 收益的成立前提 = 模型在 SP 分布上训过。** 这直接导出 §5 的定稿
  方向——别赌闭源模型零样本懂 JSON，把 JSON 训进自家 editor。

---

## 5. 定稿：JSON 作为 BAGEL SFT 训练指令格式（2026-08-06 最终方向）

### 5.1 用户提议与四条拍板

用户提议：微调 BAGEL 时，训练数据的指令也用 JSON 格式构造，JSON 可参照论文的
schema 合成。随后逐条拍板：

1. **论文的五专家合成栈没开源** → 反正不需要：我们的 pipeline 就是合成器。
2. **训练数据的 bbox 可以来自目标图（hindsight）**：LLM prompt enhancer / planner
   本来就能从源图+指令**猜测/想象**在哪里加减什么（人脸编辑区域位置基本可预测）。
   推理时看不到结果图没关系，训练时用真值只是让 (指令, 目标图) 对齐更干净。
3. **JSON-SFT 对合并稿是净增强**：同意。
4. **gpt-image-2 JSON 探针取消**：不测闭源模型 JSON 适配度。后续用这个 schema 把
   输入指令 + verifier 的判断依据改写成结构化的、信息密度更高的指令。**生成的图
   结果怎么样不重要——最后选个好图就行**；verifier 产生的判断依据也都可以合成
   结构化指令。

### 5.2 定稿后的完整数据流

```
[生成侧 — 不变]
  gpt-image-2 吃 NL 指令 → best-of-N 候选 → verifier 判分选好图
  （生成质量波动无所谓，选出来的才进训练集）

[指令侧 — 新]
  对选中的 (源图, 目标图) 对：
  原始 NL 指令 + verifier 判断依据（过了哪些 DP、bbox 在哪、颜色/光线如何合规、
  M/P/F 各是什么）→ 合成一条结构化 JSON 指令
  = hindsight instruction relabeling：指令被改写成精确描述"选中那张图实际做了什么"

[训练侧]
  (源图, JSON 指令, 目标图) SFT BAGEL
  ablation：NL 指令臂 vs JSON 指令臂；可双格式混训保 NL 兜底

[推理期]
  planner（LLM）把用户 NL → JSON（= 论文 prompter 角色），喂给训好的 BAGEL
```

### 5.3 为什么这条路在逻辑上强

- 论文的核心证据正是"同模型同图同预算，SP 训 vs NL 训 = 72.5 vs 36.5"——
  **JSON 的收益是'训出来的接口'，不是'读得懂的格式'**。把 JSON 训进 BAGEL，
  正是论文结论的正确用法；喂给闭源模型才是误用。
- relabel 后的 JSON 把论文说的 GPG（信息量）拉满：每个字段都是 verifier 验证过
  与目标图一致的信息，**零幻觉**（论文的 ED 度量恰好幻觉罚得最重）。
- 我们的字段来源比论文的五专家栈更好：是**编辑语义**的（哪里改/哪里保持），
  不是全图描述；且全部零成本现成。借论文的只是 schema 设计原则（每个条件轴一个
  可寻址槽位、信息量优先）。

### 5.4 对合并稿的意义

- "SFT BAGEL" 从纯手段多了一层可写的东西：NL vs JSON 双臂就是现成 ablation。
  若 JSON 臂显著更好 = **把论文的 structured conditioning 结论首次带进
  instruction editing 域**——是 method 里 editor 侧的贡献点，不与 verifier-as-reward
  headline 冲突。
- verifier 的角色加厚：同一个 verifier，既当 **reward**（选图）又当 **annotator**
  （判断依据 → 训练指令原材料）。判断依据从"筛选副产物"升级为"训练信号"。
- 全程**离线**，与 "verifier=离线数据引擎" 约束（2026-08-03）完全自洽。

### 5.5 gpt-image-2 的角色收缩

仍是造 SFT 目标图的生成器（verifier 筛过的合格图当 target），但给它的 prompt
维持 NL，不再强求 JSON。给 gpt-image-2 NL、给 BAGEL 训 JSON，两边解耦。

### 5.6 挂起的注意事项（非阻塞，训练时再管）

- **推理期 planner 的 bbox 会比训练时 hindsight bbox 糙**（位置偏差、框不准）。
  若 BAGEL 对 bbox 字段过度敏感，糙 bbox 可能误导。便宜解法：训练时对 bbox 轻微
  扰动（抖动几像素），让模型把 bbox 当软提示非硬坐标。
- **verifier 对拼接伪影失明**的事实仍成立（虽然 mask 拼接方案已作废，但若未来
  数据来源含任何 inpaint/合成痕迹的图，接受前仍需补人眼/harmonization 抽检）。
- 生成端点状态：2026-08-05 记录 image API 全端点 500（上游挂）；跑生成前先确认恢复。

### 5.7 补充：结构化程度是梯度，轻结构零样本可用（2026-08-06 用户一手经验）

用户在三家图像编辑模型（gpt-image-2、qwen-image-edit、stepfun-imageedit）上的
实测经验：**prompt 写成 YAML 格式、字段值仍是自然语言、只是组织结构化——效果确实
好于纯自然语言扩充。**

这把 §4 的结论精细化为一个**梯度**，而不是二元开关：

| 结构化程度 | 零样本是否有效 | 依据 |
|---|---|---|
| 纯 NL 扩写 | 基线（论文证明加长≈无效） | context-scaling 论文 matched-NL 对照 |
| **YAML 式结构化 NL**（字段化组织，值是自然语言） | **有效**，跨三家 editor 成立 | 用户一手实测 |
| 全 JSON + 数字 bbox 坐标 | 需要模型在该分布上训过 | 论文 Table 2（Qwen-Image 重训）；闭源模型大概率不解析坐标 |

即：**轻结构零样本可用，重结构（数字坐标）才需要训。** 闭源模型吃不下的不是
"结构"，是"数字坐标这类超出训练分布的符号"。

**对方案的两处影响**：

1. **生成侧 prompt 可升级为 YAML 式结构化 NL**（不再是纯 NL）。这与"生成质量
   不重要、选出来就行"不矛盾——升级不是为了单张质量，是为了 **best-of-N 通过率**：
   通过率↑ → 每个合格样本烧掉的 verifier 调用数↓，直接降低数据采集成本（呼应
   08-04 的"级联预筛是成本根"判断，这是从生成端把同一个成本再砍一刀）。
2. **BAGEL SFT 的 ablation 可从两臂扩为三档**：NL / YAML-NL / JSON+bbox。
   若三档单调递增，就把论文的"信息量-质量"梯度关系搬进了 instruction editing 域，
   证据链比两臂对比更完整；若 YAML-NL 与 JSON+bbox 持平，还能反过来说明"编辑任务
   中坐标信息的边际价值"，两个结果都有内容可写。


---

## 6. 决策变更台账（本轮全部签字项）

| # | 决策 | 状态 | 取代/作废对象 |
|---|------|------|--------------|
| 1 | Paper1+Paper2 合并为 RLAIF 系统论文 | ✅ 08-04 讨论、08-06 正式落档 | 取代 07-31 verifier-only 定位 |
| 2 | 脊柱：verifier → SFT BAGEL → best-of-N 探针 → RL | ✅ 定稿 | — |
| 3 | mask 通道（bbox-mask / SAM / mask-edit）整体否决 | ✅ 08-06 用户确认（中转不支持） | 作废 08-04 的局部重绘方案 |
| 4 | Qwen-Image 判读更正：SP 重训非零样本 | ✅ 08-06 用户更正 | 修正 08-06 第一轮判读 |
| 5 | gpt-image-2 JSON 探针取消 | ✅ 08-06 拍板 | 作废 08-06 第一轮的探针计划 |
| 6 | JSON = BAGEL SFT 训练指令格式（hindsight relabeling） | ✅ 08-06 定稿 | — |
| 7 | 训练 bbox 可用目标图真值（planner 推理期能猜） | ✅ 08-06 拍板 | 放宽 08-06 第一轮的"不许泄漏"约束 |
| 8 | 生成侧维持 NL + best-of-N + verifier 选图 | ✅ 08-06 定稿 | — |
| 9 | 结构化梯度：YAML 式结构化 NL 零样本有效（三家 editor 实测）；生成侧 prompt 可升 YAML-NL；SFT ablation 扩三档 | ✅ 08-06 用户经验补充 | 细化 #8（生成侧 prompt 从纯 NL 升级） |

---

*记录者：Claude (Fable 5)，2026-08-06。原始对话散落于本项目 Claude 会话 transcript
（合并讨论：`24f2f40f`，2026-08-04；本轮：2026-08-05/06 会话）。*
