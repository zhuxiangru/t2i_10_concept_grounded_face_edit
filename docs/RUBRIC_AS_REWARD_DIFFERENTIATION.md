# Rubric-as-Reward Family — Differentiation Inventory

创建 2026-08-03。用途:合并稿(agentic rubric-as-reward for image editing)的
related work / differentiation 依据。红线 = 显式引用并区分 RaR family,否则被一句
"这不就是 rubric as reward 换个域"打成增量工作。

⚠️ 验证状态:下表关于**对手内部机制**的判断(rubric 形态、聚合方式、是否 grounded)
多数来自 arXiv abstract / 搜索摘要,**尚未逐篇读全文**。写正文前必须读原文确认标注
"[待核]" 的格子,尤其 RaR 原篇和 Chasing the Tail。模态(全文本 vs 我多模态)这一维
是确定的。

---

## The Family(全部落在 LLM 文本域)

| 简称 | arXiv | 一句话 |
|---|---|---|
| **RaR** (Rubrics as Rewards) | 2507.17746 | on-policy RL,用 rubric 反馈把 RLVR 扩到不可验证域;医学/科学域;专门对比多种"rubric→reward 聚合"策略;让小 judge 模型更贴人类偏好 |
| **Rubric Anchors** | 2508.12790 | RL with Rubric Anchors,RLVR 范式下用 rubric 当锚 |
| **Chasing the Tail** | 2509.21500 | Effective Rubric-based Reward Modeling;主打 rubric reward **缓解 reward over-optimization(抗 hack)**;LLM post-training |
| **Scalable Synthetic Rubric** | 2510.07743 | 合成 rubric 的可扩展生成,服务 reward modeling & alignment |
| **Alternating RL Rubric-RM** | 2602.01511 | 交替式 RL 做 rubric-based reward modeling,非可验证域 post-training |

---

## Differentiation Matrix

维度按"能把我和 family 拉开"排序。◆ = 我的做法,○ = family 典型做法。

| 维度 | RaR family(○,[待核]) | 本工作(◆) |
|---|---|---|
| **模态** | 纯文本(医学/科学 QA、通用对齐) | **多模态图像编辑**(视觉证据) |
| **rubric 形态** | rubric = 一段文字准则塞给 judge LLM,静态 prompt | rubric = **可执行的 agentic pipeline**(Detector 框 ROI→Router 分流→逐 ROI Judge 取证→聚合→Arbiter 仲裁) |
| **grounding** | 文本判断,无空间定位 | **视觉 grounded**:检测器定位 ROI、工具取证、局部核验 |
| **聚合方式** | 多为加权/平均等**补偿型**聚合(RaR 专门研究聚合策略) | **非补偿 min**(一处硬缺陷即否),配 certainty/violation 派生 verdict |
| **reward 使用** | 多为**在线 RL reward**(GRPO/PPO 循环内) | **离线数据引擎**(best-of-N 拒绝采样 SFT / 造 DPO pair / 蒸馏快 RM);慢→离线并行化解 |
| **不完整信息处理** | 未见 abstain 机制[待核] | **信息不完整则 abstain、整 case 不打分**(离线丢样本,不污染训练信号) |
| **抗 hack 论点** | Chasing the Tail 占了"rubric 缓解 over-optimization" | 走**它没走的路**:离线使用(策略无法在梯度中钻空)+ 非补偿 + grounded 核验 |

---

## 我的一段话定位(related work 用)

Rubric-as-reward 已在文本域被验证可行(RaR 2507.17746;Chasing the Tail 2509.21500
进一步证明其抗 reward over-optimization)。**本工作把该范式带到多模态图像编辑,并把
rubric 从"喂给 judge 的静态评分文本"升级为一条可执行、视觉 grounded 的 agentic 验证
流程**:检测器定位、逐 ROI 取证、非补偿 min 聚合、授权仲裁。与文本域 family 的补偿型、
单模型单次判断不同,本方法在细粒度视觉缺陷上更抗 hack,并以离线数据引擎(而非在线
reward)形态驱动编辑器训练。

---

## 红线 / Must-do

1. **必引 + 必区分**:至少 RaR(2507.17746)+ Chasing the Tail(2509.21500)。
   前者是范式命名者,后者占了抗-hack 卖点。
2. **姿态**:不是"我提出 rubric as reward",是"该范式已被验证,我扩到新模态 + 新形态"。
3. **抗-hack 别正面撞 Chasing the Tail**:改打"agentic + grounded + 离线"这条它们没走的路。
4. **写正文前读全文**:确认上表 [待核] 格子(尤其对手 rubric 是否真为单次文本判断、
   聚合是否真为补偿型)。abstract 级别的区分会被审稿人戳穿。
