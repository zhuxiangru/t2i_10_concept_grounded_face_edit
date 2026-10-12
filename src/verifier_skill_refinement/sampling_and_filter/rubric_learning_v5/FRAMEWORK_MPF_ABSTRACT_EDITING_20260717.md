# M/P/F 编辑评测框架与 abstract editing 扩展路线

**日期**: 2026-07-17  
**状态**: 理论签字, patch 设计已定, **暂不落地** — 等 v5 wrong18 稳定 96%+ 后再启动  
**关联**: `README.md` (v5 架构), `rounds/round3/HANDOFF_P6_4.md` (当前 P6.4 状态), `sop/dp*_mini.md` (现有 verdict schema)

---

## 0. TL;DR

- **理论**: 任何图像编辑指令把内容切成三个集合: **M (must-edit) / P (must-preserve) / F (free zone)**. F 不参与评测.
- **两大 regime**:
  - **Closed editing**: M/P 外延**可枚举且方案无关** (F 可任意大). 编辑前就能写死清单, judge 拿清单核对. 人脸编辑属此类.
  - **Abstract editing**: 存在**多套互斥的 M/P 划分** (F 无限). 评测必须**先反推模型选了哪套方案 (M_actual), 再检验方案内部一致**. Reason50K Story / RISEBench / 连环画属此类.
- **v5 现状**: 纯 closed editing 实现. DP1 = M 校验, DP3/DP4/DP5-DP10/DP13 = P 校验. `authorized` verdict 只覆盖 physical byproduct, 不覆盖叙事/语义授权.
- **v6 (或 v5 扩展章) 待做**: 加 `implicitly_authorized` verdict + `tolerance_mode` 聚合参数 + Stage 0 chosen-plan feasibility check. 详见 §7.
- **不早于 wrong18 打到 96%+ 才启动**, 避免打乱当前 P6.4 收敛节奏.

---

## 1. 问题起源

来源: 用户对 Reasoning-to-Edit / Reason50K + ReasonBrain (arXiv 2507.01908, v2 2025-09) 的 Story 域讨论.

Story 域特点:
- 指令是叙事型 (e.g. "让男孩开始跑起来去追公交"), 而非属性型
- **最终图像有多种可能**, 但存在唯一的:
  - 必改内容 (男孩姿态, 公交出现/位置)
  - 必不改内容 (男孩身份, 场景大地点)
- 存在一片**中间地带**: 表情、光线、影子方向、其他行人状态 — **可改可不改, 都合理**.

模型评测的核心问题:
- 主要看**该改的是否改了 (M) + 不该改的是否没改 (P)**
- 中间带 (F) 内容, **不评判**, 因为可行方案空间无限
- 但对不同任务, "F 的容忍度" 不一样: 严格属性编辑 (人脸) 容忍度极低, 故事/连环画容忍度高

如果我们的评测方法既**检测**了 F 内的变化, 又能**调阈值控制容忍度**, 那么同一 framework 稍改配置就能迁移到:
- Reason50K Story
- RISEBench (reasoning-based edit)
- 连环画/连续帧一致性 (comic panel continuity)

**用户的核心洞察**:
> 对指令的分解, 本质上就是"先识别模型所选方案, 再按方案核验"的实现. 它不是把整图打分拆细, 而是把评测从"对照固定清单"换成了"对照模型自选的清单". 这个过程把无法定义的开放任务转化为一个比对任务.

---

## 2. M/P/F 三分理论

### 2.1 集合定义

任何 (instruction, src_image) 对定义了三个不相交集合覆盖整幅图像:

| 集合 | 定义 | 评测行为 |
|---|---|---|
| **M (Must-edit)** | 必须发生变化的区域/属性. 不改 = fail (under-execution) | 检查是否改到位、方向对不对 |
| **P (Must-preserve)** | 必须保持不变的区域/属性. 改了 = fail (over-execution / scope violation) | 检查是否守住 |
| **F (Free zone)** | 中间带. 改与不改都可以 | **不参与评测** |

**关键原则**:
> 只要有约束 (不管是不是唯一约束, 不管是显式还是隐式), 都必须归到 M 或 P; F 只装真正无约束、方案空间可任意的部分.

**举例** (人脸, closed): 指令 "把发色改成金色"
- M = 头发区域, 发色 = 金色
- P = 面部身份, 五官, 肤色, 表情, 姿态, 背景, 服装, ...
- F = 头发的**具体金色色号** (香槟金 vs 铂金 vs 蜂蜜金 都算 M 满足) + 头发**微观飘散形态**

**举例** (Story, abstract): 指令 "让男孩开始跑起来去追公交"
- M_min (显式) = 男孩姿态 (静→跑), 公交车 (未出现/远处→显著)
- P (显式) = 男孩身份, 场景大地点
- F 候选 = 表情 (平静/焦急/兴奋)、光线时间感、影子方向变化、其他行人状态、天气、街景细节 ...

Story 例子里, F 候选巨大, 模型可以选任意子集提升为它自己的 M (从而这些属性在**它的方案里**必须变), 也可以选任意子集留在 F. 不同选择对应不同的合理方案.

### 2.2 Closed vs Abstract 判定

| 维度 | Closed editing | Abstract editing |
|---|---|---|
| M/P 外延 | 唯一, 方案无关 | 多套, 方案相关 |
| F 大小 | 有限或狭窄 | 无限或巨大 |
| 编辑前是否可写死清单 | ✓ | ✗ |
| Judge 策略 | 对照固定清单 | 先反推方案, 再核验 |
| 例子 | 人脸属性编辑, 换帽子/换衣服/换发色 | Story-driven edit, reasoning edit, comic continuity |
| 项目对应 | v5 主战场 | v6 (或 v5 扩展章) |

**同一指令模板在不同上下文可能落在不同 regime**:
- "让他笑" 在人脸库上 = closed (M = 嘴角+眼角, P = 其他)
- "让场景更快乐" 在 Story 库上 = abstract (M 可以选表情, 或选光线, 或选人物增减, ...)

判定信号 (轻量启发):
- 指令含叙事/因果/推理动词 ("because", "so that", "开始...去...") → 倾向 abstract
- 指令是纯属性/名词修改 → 倾向 closed
- 精确判定需要一次 text-only LLM call (类似现有 `tools/instruction_scope_parser.py`)

### 2.3 Abstract editing 的两段式评测

Abstract editing 无法对照固定清单. 评测必须:

**Stage 1: 反推模型所选方案**
- 输入: instruction, src, tgt (以及可选的 model chain-of-thought)
- 输出: M_actual, P_actual (模型实际选择的清单)
- 手段: MLLM 结构化解析 tgt 相对 src 的变化, 分类为"有意/无意", "叙事相关/无关"

**Stage 2: 按方案核验**
- 检验 M_actual 是否改到位 → 用现有 DP1 类逻辑
- 检验 P_actual 是否守住 → 用现有 DP4 类逻辑
- 额外: 检验 M_actual 是否**满足指令的最小要求** (见 §3 M_min/M_max)

**这实质上是把"开放性评测"转化为"闭合比对"**: 模型给出方案 (等价于自己写了一份 M/P 清单), judge 检查方案内部一致性. F 内的变化因不进 M_actual, 也不进 P_actual, 自然不参与评测.

---

## 3. M_min / M_max 双界 refinement

**问题**: §2.3 Stage 1 若纯粹反推, 会给模型"作弊空间" — 它可以只改天气就声称"我选的方案就是天气变化", 从而绕过"跑步追公交"的实质约束.

**解**: 即使 F 无限大, M 也不是任意的.

- **M_min**: 指令**显式约束**的部分. 任何合理方案必含.
- **M_max**: 所有合理方案的**并集上界**. M_actual 不应超出.
- 模型自选 M_actual ∈ [M_min, M_max]

### 3.1 Stage 0: chosen-plan feasibility check

在 Stage 1 之前加一步:
1. 解析 M_min (指令显式约束, text-only LLM call)
2. 检查 tgt 是否覆盖 M_min 的所有约束
3. 若 M_actual ⊄ M_min → **直接 fail**, 跳过 per-ROI Judge

**例** (Story "跑步追公交"):
- M_min = {男孩姿态 (静→跑), 公交车 (存在)}
- 若 tgt 只改了天气, 男孩仍站着 → M_min 未覆盖 → fail (under-execution)

**例** (Closed "改发色为金色"):
- M_min = {头发, 颜色 = 金色}
- 若 tgt 头发未变 → fail (等价于 v5 DP1 no_change verdict)
- 若 tgt 头发变金色 + 眼睛也变了 → Stage 0 通过, Stage 1/2 处理眼睛这个 P violation

Stage 0 让 closed 和 abstract 走同一入口: closed 是 M_min = M_max = M 的 degenerate case.

### 3.2 M_max 的作用

M_max 上界防止模型"过度编辑":
- 例 "让场景更快乐" 在 Story 上, 一个合理 M_max 是{表情, 光线, 天气, 少量场景元素调整}
- 若模型改了地点、人物身份、时代 → 超出 M_max → fail (over-execution beyond authorized)

M_max 由 (instruction, src) 二元决定, 需一次结构化 LLM 推理.

---

## 4. Physical byproduct vs intentional M-choice 边界

Abstract editing 反推方案时的**核心难点**.

- **Physical byproduct**: 执行 M 的必然后果, 属**授权**但不属于 M_actual (语义上不算模型有意的选择)
  - 例: 换帽子必然带出额头/发际线变化
  - v5 现有窄化处理: `dp4_preserve_mini.md` "Target-adjacent 副产品" 节
- **Intentional M-choice**: 模型有意把某属性提入 M_actual (因为它认为这是方案一部分)
  - 例: 男孩从走→跑, 模型让表情从平静→焦急 (叙事一致性有意选择)

**v5 现状**: DP4 副产品节是 closed 场景下的窄化实现. 判决规则是 "ROI ≥ 30% 面积是 modify target 本身 → authorized". 这在 closed 里够用, 因为副产品都紧邻 target.

**v6 扩展的坑**: Abstract editing 里, 表情变化可能远离几何 target (男孩腿姿变化, 但表情在脸上). 沿用 v5 副产品节的几何邻接规则会把 intentional M-choice 误判为 byproduct 或反之.

**建议方案** (未定):
- 保留 v5 DP4 副产品节处理**几何邻接副产品**
- 新增语义级判决: 若一个 ROI 变化与 M_min 存在**叙事因果**关联 (需 LLM 推理), 判为 intentional M-choice, 走 §7 的 `implicitly_authorized` verdict
- 若 ROI 变化与 M_min 无叙事因果关联, 也不在几何邻接内 → 走 P 违反 (原 DP4 violation)

---

## 5. 相关同期工作

（未读原文, 仅按用户描述判断; 落地前需正式检索）

- **Reason50K + ReasonBrain** (arXiv 2507.01908, v2 2025-09):
  - Story 域是他们的招牌
  - 定位是 method 侧 (让模型能 reason 出授权变化)
  - **术语避让**: 不用 "reasoning edit" 招牌 term, 走 "closed / abstract editing" 或 "causal / typed-ontology" 语言 (与 OGEF ICLR 2027 的 G3 title 一致)
- **RISEBench**: reasoning-based edit benchmark, abstract editing 的评测数据集
- **连环画/comic continuity**: 属 abstract editing 特殊场景, 有"跨帧一致性" 附加约束

**差异化定位**:
- 他们做 method (让模型学会 reasoning-edit)
- 我们做 evaluation framework (给出可迁移的评测机制)
- ICLR 2027 卖点 = **同一 framework + 阈值切换即可跨任务迁移**, 这是 framework paper 的强 evidence

---

## 6. v5 现状: 纯 closed editing 实现

| 组件 | 文件 | 对应角色 |
|---|---|---|
| Detector | `sop/roi_detector.md` | 生成 ROI 清单, 隐式假设 M/P 唯一 |
| DP1 Judge | `sop/dp1_execution_mini.md` | M 校验 |
| DP3 Judge | `sop/dp3_scope_mini.md` | P 校验 (跨 instance) |
| DP4 Judge | `sop/dp4_preserve_mini.md` | P 校验 (未提及区) + physical byproduct 窄化 |
| DP5-10, DP13 | `sop/dp*_mini.md` | P 校验 (细分维度) |
| Aggregator | `orchestrator/aggregator.py` | 4 档 verdict → DP scores → tier |

**verdict 4 档语义** (`aggregator.py`):
- `authorized`: physical byproduct only (被 `dp4_preserve_mini.md:15-20` 明文标 "罕见")
- `violation`: P 违反或 M 执行错方向
- `no_change`: DP1 意味 under-execution; 其他 DP 意味守住
- `unverifiable`: 判不了

**Gap**:
- v5 无 verdict 表达 "M_actual 内 F 属性变化" (即叙事/语义授权)
- v5 聚合器无 `tolerance_mode` 参数, 严格程度写死
- v5 无 Stage 0 feasibility check (依赖 DP1 no_change 兜底, 但只判 target 区不改, 判不了"改了但改错方向的整体"情况)

**wrong18 里的中间地带 case**:
- `pico_e777` (GT pass, v5 fail/moderate): DP3_scope 抓其他 Oktoberfest 女性微变
- `pico_8b68` (GT pass, v5 fail/moderate): subject-adjacent 微变
- `gie_6afb` (GT pass, v5 fail/moderate): P6.4 新回归, 类似原因

这三条被 HANDOFF_P6_4 标为 "tolerated FP" — 本质就是模型改了 F 内属性, v5 无法表达"这是 F 内变化不扣分", 只能整体判违反. 若引入 abstract editing 扩展, 这三条可用 `implicitly_authorized` verdict 消化.

---

## 7. Deferred patch: 最小改动方案

**触发条件**: v5 wrong18 稳定 96%+ 且用户签字启动.

### 7.1 组件 A: Detector CoT 扩展

文件: `sop/roi_detector.md`

- Step 1 的 "Implicit constraints" 节现在只列必不改约束. 扩展为**两个子节**:
  - `must_not_change`: 现有 implicit_constraints (P)
  - `implicitly_authorized`: 指令上下文**合理授权可变**的属性 (F ∩ M_max, 模型可能选进 M_actual)
- Step 2 ROI schema 加字段 `implicit_auth_candidate: true/false`
- Detector 对每个 ROI 明确标注是否属候选授权带

### 7.2 组件 B: verdict schema 加一档

文件: `sop/dp*_mini.md`, `validators/crop_judge_validator.py`

- 新 verdict: `implicitly_authorized`
- 含义: 变化落在 M_max 内、不在 M_min 内, 模型自选进 M_actual 的合理选项
- 与现有 `authorized` (physical byproduct) 语义分开
- Judge 判决规则:
  - ROI 变化 + `implicit_auth_candidate=true` + 叙事因果关联 M_min → `implicitly_authorized`
  - ROI 变化 + `implicit_auth_candidate=true` + 无叙事因果 → 走原 violation 逻辑
  - ROI 变化 + `implicit_auth_candidate=false` → 走原逻辑

### 7.3 组件 C: Aggregator tolerance_mode

文件: `orchestrator/aggregator.py`

新加参数 `tolerance_mode: Literal["strict", "moderate", "narrative"] = "strict"`.

`implicitly_authorized` 扣分权重:

| tolerance_mode | 场景 | 权重 |
|---|---|---|
| `strict` | 人脸/身份保持任务 | 视同 violation (1.0) |
| `moderate` | RISEBench, 一般 reasoning edit | 部分扣分 (-1 到 -2) |
| `narrative` | Story, comic 连贯性 | 视同 authorized (0.0) |

其他 verdict 权重保持不变.

### 7.4 组件 D: Stage 0 feasibility check

新文件: `tools/mllm_min_constraint_parser.py` (text-only + src image), `orchestrator/feasibility_check.py`

流程:
1. `parse_min_constraint(instruction, src)` → M_min structured list
2. `check_tgt_covers(tgt, M_min)` → bool + missing list
3. 若不覆盖 → 直接产出 fail/severe verdict, 记录 `stage0_fail=True`, 跳过后续 Phase A-D

Closed 情况下 M_min ≈ 现有 DP1 target 区, 兼容原流程 (Stage 0 通过 → 走 v5 原有 Phase A-D).

### 7.5 术语规约

- 用 "closed editing / abstract editing" 或 "causal / typed-ontology" 语言
- 避开 "reasoning edit" (ReasonBrain 招牌 term)
- 保持与 OGEF ICLR 2027 G3 title 一致 (`project_ogef_v3_gates_signed.md`)

---

## 8. 验证路径 / 论文价值

一次成本低但强的 generality 证据:

1. 在 RISEBench 或 Story 子集 (~20-50 case) 上跑 smoke
2. 展示 "同 framework + 阈值切换" 即可迁移
3. 报告:
   - Closed regime (人脸 wrong18/test264) agreement
   - Moderate regime (RISEBench 子集) agreement
   - Narrative regime (Story 子集) agreement
4. 消融: 移除 `tolerance_mode`, 全走 strict → 展示三个任务的 agreement 崩塌

这个实验是 ICLR 2027 framework generality 章节的强 evidence, 且成本可控.

---

## 9. 何时启动 / 风险

**启动信号** (缺一不可):
- v5 wrong18 binary agreement ≥ 96% 稳定
- 用户签字启动 abstract editing 扩展
- P6.4+ 收敛已定 (Detector 抽样波动修复, aggregator 稳定)

**风险 (若现在动)**:
- 打乱 P6.4 收敛节奏 (wrong18 15/18 → 4-tier 55.6%→38.9% 已是稳定性信号, `HANDOFF_P6_4.md`)
- verdict schema 扩展需重新校准所有 mini-SOP anchor examples
- 有分散主线注意力风险

**不主动推进**, 等以下任一信号:
- 用户主动询问 "abstract editing / Story / RISEBench 支持"
- v5 wrong18 打到 96%+, 主动询问是否启动
- ICLR 2027 论文写作阶段, framework generality 章节需要扩展 evidence

---

## 10. 变更记录

- 2026-07-17: 初稿. 理论骨架 (§2) 用户提出, M_min/M_max 双界 (§3) Claude 补充签字, patch 设计 (§7) Claude 提议. 归档为 "记录不落地" 状态.
