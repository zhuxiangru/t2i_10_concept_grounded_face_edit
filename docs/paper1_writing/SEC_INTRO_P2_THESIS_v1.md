# Intro 第二段靶心句精修稿 — v1 (2026-07-31)

> 精修路线图第②步产出。上游: `OUTLINE_v2_20260731.md` §1 第 2 段。
> 状态: 候选措辞待用户拍板；引用清单待 citation-audit 核对格式。

---

## 1. 措辞的精度分析（为什么不能照原句直译）

原句（大纲 v1）：
> 两条路线共享隐含假设——缺陷信号是模型可及的，缺的只是数据或算力。

三个精度问题：

1. **"缺陷信号是模型可及/看得见的"是表征层断言。** 我们既证不了信号在
   encoder 里，也证不了不在（07-29 理论红线：零空间语言只能当假说）。把对手的
   隐含假设写成表征断言，等于替对手立了一个我们自己无法检验的靶子。
   **改法**：把假设降到"缺的是什么"这一层——失败是**规模**问题还是**种类**问题。
   规模假设有可检验推论（加量应当改善），RQ1/RQ2 恰好逐一测了这个推论。

2. **"数据或算力"太笼统。** 两条路线加的量不同：(a) 加的是**训练侧监督量**
   （偏好标注条数）；(b) 加的是**验证时计算量**（判据数、采样数、区域数）。
   笼统写"data or compute"会被追问"你测了训练算力 scaling 吗"（没测，也不必测）。
   句子里要把两个量分别点名。

3. **路线 (b) 不只是加量，还改结构（分解）。** LLM-as-a-Verifier 确实引入了
   sub-criteria 结构。所以 (b) 的假设更准确的表述是：**模型自己就能供给所需的
   结构**（自己列判据、自己定看哪里），不需要外部输入新的测量维度。这正好与
   我们的机制（专家供给维度）形成对仗，也正好被 RQ2(b)(c) 证伪。

综合：隐含假设的准确表述 =
> **失败是规模问题而非种类问题：缺的是监督量（路线 a）或验证时计算量（路线 b），
> 而不是一类模型自己不会执行的测量。**

## 2. 英文候选句（三版，推荐 A）

**Candidate A（推荐：三句，末句预告机制，与第 5/6 段衔接最顺）**

> These two routes share an implicit assumption: the verifier's failures are
> failures of scale, not of kind. If a defect goes undetected, the training
> route answers with more preference labels, and the verification route answers
> with more computation — finer decomposition, more samples. Neither route
> considers the case where the defect signal never reaches the score at all,
> because detecting it requires a measurement that the model, left to itself,
> does not perform.

中文对照：两条路线共享一个隐含假设——verifier 的失败是规模的失败，不是种类的
失败。缺陷漏检了，训练路线的回答是更多偏好标注，验证路线的回答是更多计算——
更细的分解、更多的采样。两条路线都没有考虑这种情形：缺陷信号根本没有进入分数，
因为检测它需要一类模型自己不会去执行的测量。

- 优点：末句 "a measurement that the model, left to itself, does not perform"
  把假设的否定形式说成**程序层**的事实（模型不裁剪 ROI、不做逐维检查），
  避开表征断言，同时为"专家供给维度"埋好接口。
- 无比喻、无造词，符合直白语言原则。

**Candidate B（紧凑两句，范围限定进句内）**

> Both routes rest on the same implicit assumption: the evidence needed to
> detect a defect is already available to the verifier, and what is missing is
> scale — supervision on the training side, computation at verification time.
> This paper tests that assumption on a class of defects where it fails:
> preservation micro-defects in human-centric image editing.

- 优点：第二句直接立范围（preservation 微缺陷 + human-centric），最防 overclaim。
- 缺点："evidence is already available to the verifier" 仍偏表征层，
  比 A 的程序层表述稍弱。

**Candidate C（最保守："可检验预言"式）**

> Both routes make the same testable prediction: increasing their respective
> resource — training labels for one, test-time computation for the other —
> improves detection across defect types. We evaluate this prediction on
> preservation micro-defects in human-centric image editing, and find that
> neither helps.

- 优点：完全不替对手陈述内部假设，只陈述其可检验推论，审稿最难攻击。
- 缺点：信息量最小，没有为机制段埋接口；"and find that neither helps"
  把 Fig 2 的结论提前泄出，第四段会重复。

**推荐 A**；若担心第二段还没立范围，可把 B 的第二句（范围句）接在 A 后面。

## 3. 写作注意事项（本段专用）

1. 假设写成规模假设，不写表征断言（理由见 §1.1）。表征层的话
   （全局编码淹没局部信号）留给第 5 段，且明确写成假说（hypothesis），
   用 crop-vs-global 对照和 MMVP/ActiveVision 当经验支撑。
2. 不点名开战 LLM-as-a-Verifier。第二段只把它归入路线 (b) 的代表；
   反驳性递进（分解优于整体，但自助分解仍不够）放主表和 §5 讨论里用数字说。
3. 三条负臂在本段只预告不展开（第四段的事）。正文统一用描述性短语：
   self-ensembling / self-proposed criteria / self-refined granularity；
   "self-service" 只允许出现在标题。
4. 禁词照旧：不用 band（用 held-out test set / 测试集）、不用曲柄类比、
   不用 scaling law / self-evolving / active observation。

## 4. 支撑引用清单

分三组。状态列：✅=repo 已登记/已部署可直接引；🔶=常识性论文，投稿前需
citation-audit 核对题录（会议/年份/arXiv 号）。

### 4.1 路线 (a)：训练侧 scaling（"更多监督"假设的实例）

| # | 论文 | 在句子里的角色 | 状态 |
|---|---|---|---|
| 1 | **EditReward**（TIGER-AI-Lab, ICLR 2026） | 主实例：20 万人工偏好标注训编辑 reward model="更多人标→更好 verifier"；同时是主表 baseline；448² 输入分辨率是该假设失效的物理证据（微缺陷在输入端已被删除） | ✅ 已部署 |
| 2 | **EditScore** | 蒸馏训练的 pointwise 编辑 reward，路线 (a) 第二实例；其原生 `num_pass` 自集成同时是 RQ2(a) 的实验通道 | ✅ 已部署 |
| 3 | ImageReward (Xu et al., NeurIPS 2023) | 范式源头：收集人类偏好训 T2I reward model | 🔶 |
| 4 | PickScore / Pick-a-Pic (Kirstain et al., NeurIPS 2023) | 50 万+ 偏好，以规模为卖点 | 🔶 |
| 5 | HPS v2 (Wu et al., 2023) | 79.8 万偏好对，论文自述"迄今最大"——规模假设最直白的文本证据，可直接引其原话 | 🔶 |
| 6 | RichHF / RAHF (CVPR 2024) | 可选：细粒度人类反馈（热图+词级标注）支线——即使"更细标注"方向也仍在"加监督量"范式内，引它可堵"你们没看细粒度标注工作"的反驳 | 🔶 |

### 4.2 路线 (b)：验证时 scaling（"更多计算/模型自供结构"假设的实例）

| # | 论文 | 在句子里的角色 | 状态 |
|---|---|---|---|
| 7 | **LLM-as-a-Verifier** (arXiv:2607.05391) | 主实例：分解 sub-criteria 逐点验证优于整体打分；"模型自己列判据"= RQ2(b) 的模板；进主表当 baseline | ✅ repo 登记 |
| 8 | VIEScore (Ku et al., ACL 2024) | 整体 MLLM 打分代表（分解前的状态）；主表 baseline，消融链条起点 | 🔶 |
| 9 | Self-Consistency (Wang et al., ICLR 2023) | "多采样多数表决提升推理"——加采样信念的源头（在文本域成立，正因如此假设才有说服力） | 🔶 |
| 10 | LLM-as-a-Judge / MT-Bench (Zheng et al., NeurIPS 2023) | judge 范式确立文献，路线 (b) 的总背景 | 🔶 |
| 11 | Scaling test-time compute (Snell et al., 2024) | "验证/搜索时算力比参数更划算"的一般性主张；我们检验其在感知域的适用边界 | 🔶 |
| 12 | TIFA (Hu et al., ICCV 2023) | 视觉域分解路线先例：问题分解+VQA 验证 T2I 忠实度 | 🔶 |
| 13 | DSG (Cho et al., ICLR 2024) | 可选：结构化问题分解评测，与 TIFA 二选一或并引 | 🔶 |

### 4.3 反面旁证（规模假设在感知域可疑的独立证据）

| # | 论文 | 角色 | 状态 |
|---|---|---|---|
| 14 | **ActiveVision exam** (arXiv:2607.16165) | 前沿 MLLM 感知考试 3.5% vs 人类 96%，且加算力无改善——第二段末或第四段旁证引 | ✅ repo 登记 |
| 15 | Eyes Wide Shut / MMVP (Tong et al., CVPR 2024) | MLLM 系统性视觉盲区（CLIP-blind pairs）——感知侧假说（第 5 段）的经典支撑，可在第二段脚注前引 | 🔶 |

### 4.4 明确不进第二段的

SEED (arXiv:2607.14777)、Resource2Skill (arXiv:2606.29538)、GrowLoop/Ratchet：
属自进化路线，不是第二段的"两条路线"，放 Related Work 一段说清 +
RQ2(c) 讨论时引。混进第二段会把二分结构搅成三分，段落失焦。

---

## 5. 待办

- [ ] 用户拍板候选句 A/B/C（或 A+B 范围句）
- [ ] 🔶 条目投稿前跑 citation-audit 核对题录
- [ ] 定稿后合并回 OUTLINE_v3
