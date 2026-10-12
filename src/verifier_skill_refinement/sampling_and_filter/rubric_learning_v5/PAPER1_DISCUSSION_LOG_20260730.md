# Paper1 选题 / 论文写法 / 贡献点 —— 完整讨论记录

> 记录时间: 2026-07-30
> 用途: 供用户重启上下文 + 独立思考。如实记录,不精简、不掺 assistant 个人偏好。
> 范围: 昨天(07-29)与今天(07-30)所有关于选题、论文怎么写、贡献点、下一步方案的讨论。
> 配套数据/脚本见文末"关键文件索引"。

---

## 0. 一句话现状

Paper1 定位为一篇 **data selection 论文(路线甲)**: 用一套 taxonomy-grounded 的分解式
rubric(现有的 v5 Detector→Classifier→Judge→min门控 pipeline)给 human-centric 图像编辑
样本判 pass/fail,筛出高质量数据;论证现有 reward 模型(EditReward/EditScore)在
preservation 微缺陷上有盲区,用我们筛的数据 SFT 编辑模型能提升。目前卡在:GT 治理刚理清、
补丁验证被 API 额度反复打断、band 主表样本量还小。

---

## 1. 路线之争: 甲 vs 乙 (核心决策,已定甲)

### 1.1 两条路线定义
- **甲 = data selection**: rubric 判 good/bad(二分类)→ 筛数据 → SFT 编辑模型。
  指标: 准确率/precision/recall/FP/FN + band 漏检率。**不需要** AUROC、不需要决策树排序、
  不需要训 reward model、不碰 RL。
- **乙 = reward model**: 蒸馏一个 reward model → 和 EditReward/EditScore 比 AUROC →
  给编辑模型当 RL/Best-of-N 信号。需要 AUROC、需要连续分数排序、需要训 model。

### 1.2 为什么选甲(用户拍板 + 理由)
- 甲工作量小得多: 避开 RL 不稳、reward hacking、决策树设计、训 model 的算力。
- 甲符合用户早已签字的 scope(记忆 project_paper1_scope_gonogo: "Paper1=纯scorer论文不碰editor RL")。
- 数据结构决定: 用户数据是 **pointwise(每指令1张生成图,240条全是x1,无pairwise配对结构)**,
  EditReward 的原生 pairwise 协议在此数据上无法跑 → 甲(pointwise判断)更契合。
- 乙是硬刚: EditReward 已是 ICLR 2026、TIGER-AI-Lab、20万人工标注、开源 data+model+bench。
  我们只有 360 条自标 GT,正面拼 reward model 必输。

### 1.3 甲的三支柱(用户确认的目标)
1. **数据标注 rubric + 流程**(方法: taxonomy 门控)
2. **高质量精标数据集**(产物: 筛出的干净数据)
3. **SFT 微调图像编辑模型的效果**(证明: 数据真的有用)

### 1.4 assistant 提的风险(用户未最终表态,供思考)
- 支柱3(SFT编辑模型)最重、最可能翻车: 要真训编辑模型(BAGEL/OmniGen2类) + 对照组
  (我们筛 vs EditReward筛 vs 随机,各训一个),是 3+ 次编辑模型训练,算力大。
- 建议分阶段: **阶段A(先做,轻)= 支柱1+2**(rubric 在 band 打败 baseline + 产出精标数据),
  这就能撑起论文核心主张(记忆 §199 "最小版 = rubric + 几百条盲标 band 评测集 + go/no-go");
  **阶段B(后做,重)= 支柱3**(SFT端到端)。即使B做不完,A已能投。

### 1.5 甲仍需 baseline 对比(不是不比 EditReward/EditScore,是换比法)
- 乙的比法: AUROC 排序能力。
- 甲的比法: (a) band 上的漏检率/误杀率; (b) 用我们筛的数据 vs 用 baseline 筛的数据,
  SFT 后谁的编辑模型更强。
- **band 漏检率是两条路线共同的主指标**(记忆 §86)。

---

## 2. framing / 标题 / 用词 (反复摇摆,最后收敛)

### 2.1 用户尝试过的几个 framing(assistant 逐个评估)
- **"模拟人类标注"**: ❌ 被否。EditReward 那类"human annotation simulation"指用模型逼近
  大规模人类偏好标注,我们只有 360 条自标,拼不过量,且我们做的是"结构化评分"不是"逼近标注"。
- **"模拟人类操作/审查流程"**: ✅ 有金子,但词要改。我们不是"模拟标注结果",是"过程结构像
  人类专家的审查步骤(逐维度查)"。正确词 = **decompositional / structured expert-review
  protocol**,不是 imitation。
- **"active observation"(模仿 an exam for active observers 那篇当框架)**: ❌ 被否当框架,
  ✅ 可当 motivation 弹药。active observation 在原文有精确含义 = agent 主动决定"看哪里、
  获取什么新信息"(转头/凑近/换角度),考的是观察策略规划。**我们是被动观察**(看给定两张图,
  不能主动获取新信息),只是把观察任务**分解**(decomposition)。写"让MLLM主动观察"= overclaim,
  审稿人一击致命。正确用法: 引 exam 论文作为"前沿MLLM感知崩盘(Fable5 3.5% vs 人类96%)、
  加算力无用"的证据,支撑"整体打分靠不住 → 需要分解式审查"。
- **"reward model"(训一个)**: ❌ 被劝退(见 1.2)。
- **"pointwise EditScore 模仿 + 训reward + Best-of-N + 训BAGEL到Qwen-Image-Edit水平"**: ❌
  被劝退,这是焦虑驱动的 scope 爆炸,离护城河越来越远、离资源碾压的对手越来越近。

### 2.2 用词站不站得住的判断表(assistant 的核实)
| 词 | 站得住? | 说明 |
|---|---|---|
| taxonomy-grounded | ✅ 核心 | DP1-13 就是缺陷 taxonomy |
| decompositional / fine-grained scrutiny | ✅ 核心 | 逐维度拆开查 |
| **human-centric (image editing)** | ✅ 领域限定准确 | = 以人为主体的编辑(换脸/年龄/发型/服装/姿态),对应12类op。比"portrait"好(portrait偏肖像照范围窄)。**注: human-centric 指编辑领域,不是 human-annotated 标注方式** |
| data selection | ✅ 下游 | |
| hierarchical | ⚠️ 别用 | min门控是flat的,词典序还没实现 |
| atomic | ⚠️ 慎用 | 没理论支撑"原子性" |
| human-annotated | (不是标题词) | 指标注方式,和 human-centric 别混 |

### 2.3 候选标题(assistant 给,用户未最终定)
- 方向1(最稳,方法导向):
  *Taxonomy-Grounded Fine-Grained Scrutiny for Reliable Image-Editing Data Selection*
- 方向2(问题导向,assistant推荐):
  *Beyond Holistic Scoring: Fine-Grained Preservation Scrutiny for Human-Centric
  Image-Editing Data Selection*
- 方向3(发现导向,最有冲击,要数据撑):
  *Reward Models Are Blind to Preservation Defects in Human-Centric Image Editing:
  A Taxonomy-Grounded Rubric for Data Selection*
- **共识: 标题等主表数据定型再敲**。atomic/hierarchical 先别加(没做到)。human-centric/
  taxonomy-grounded/fine-grained/data selection 是坐实的主干。敢不敢用方向3的"Blind"取决于
  扩样本后差距够不够大。

### 2.4 护城河(用户明确)
- **唯一护城河 = human-centric image editing(人像编辑) + 细粒度 preservation 打分**。
- 数据已确认 100% 人像: 12类op(accessory/age_gender/body/clothing/face/hair/identity_swap/
  multi_person/other_human/pose_action/stylize_preserve_id/stylize_symbolic),每类20个=240。
  "指令无人像词"的仅3个,全是假警报(firefighter/Captain/soldier是人)。用户说后续还会加人像数据集,让人像更聚焦。

---

## 3. 方法机制的关键讨论

### 3.1 聚合 vs 门控 (自洽性命门)
- 用户担心: "我们攻击 baseline 搞聚合值,但我们最后也搞聚合值(min_score),会自打脸"。
- assistant 判断: 担心正确。区别不在"要不要聚合",在**聚合方式是否保留微缺陷否决权**:
  - baseline = 加权平均/单标量 → 微缺陷被平均稀释 → 淹没
  - 我们 = min门控/否决制 → 任一preservation维度硬违规就否决,微缺陷有一票否决权,不被平均掉
  - min_score 本身已是门控的退化形式(取最小=最差维度说了算=一票否决),但太粗(11档、大量并列)。
- 论文可写: "现有reward输出无结构标量聚合分,preservation微缺陷在聚合中被稀释;我们是
  taxonomy-grounded 层级门控裁决,微缺陷在对应维度有否决权"。理论支撑 = 记忆
  project_rubric_theory_dialogue 的"门控不可被补偿型聚合模拟"。

### 3.2 决策树 / 词典序排序 (讨论了,结论=甲用不上,搁置)
- 起因: min_score相同的样本怎么再区分(算AUROC需要排序)。
- 三选项: ①固定优先级(词典序,DP1→DP4→...) ②分差最大维度先比 ③分差最小先比。
- assistant判断: 选项②(信息量最大)**违反传递性**(A>B>C但C>A循环),排不出稳定名次,AUROC算不了。
  选项③无意义。**只有①(固定优先级)保证传递性、可排序**。用户选了①。
- 用户关于"不断提升最低水平提高整体": min门控哲学上=短板决定成败,判定层面只看min自洽,保留。
- **但最终结论: 甲(data selection二分类)根本不需要排序,决策树是乙才需要的,过早优化,搁置。**
  用户认可先搁置决策树,集中把二分类判准。
- min门控"只看最低分"的原则用户认可(判定用),词典序只服务AUROC排序(甲用不上)。

### 3.3 Classifier 是否输出"改什么/留什么"内容清单 (用户提议,assistant给两难)
- 用户提议: Classifier分类同时提供 M/P/F 的具体内容(该改什么、该留什么、可改的、不可改的)。
- assistant判断: 方向对,能治FN的根,但有陷阱——**这本质是之前关掉的 sub-ROI 维度拆分
  (ENABLE_SUBROI_EXPANSION=False)**。记忆 project_p66_train96_result: P6.6 sub-ROI拆分导致
  73/96 case膨胀467个sub-ROI,FN大爆,train96掉到50%,已回退。
  - 用法A(危险,=旧sub-ROI): 每个内容变独立Judge调用 → 判断项爆炸 → 重蹈覆辙。
  - 用法B(安全): 内容清单**不产生新Judge调用**,只作为给Router/Judge的上下文,帮它们更准判
    已有ROI的violation该不该算。判断项数量不变,只是每个ROI带更丰富语义。
- 代价: 改Classifier输出schema + 改Router消费逻辑,牵动两模块,prompt更长。
- **决定: 先不动schema,先做"一句话补丁+只跑5个"探路**——如果一句话prompt能修好,就不用升级schema
  (避免过度工程)。探路进行中(被额度打断,见§6)。

---

## 4. 评测指标体系 (逐步厘清)

### 4.1 AUROC 是什么 / 和准确率的区别
- AUROC = 随机拿一真好图+一真坏图,打分器给好图分更高的概率。50%=瞎猜。不需要阈值(只看排序)。
- 准确率 = 某个阈值下判对的比例。依赖阈值。
- **两者不可直接比**(66%准确率 vs 60% AUROC 是两把尺子,相减无意义)。
- 用户记的"51%/61%"实为 baseline 的 **AUROC**: EditReward≈61%(pairwise高), EditScore≈51%(pointwise低)。

### 4.2 阈值难题(baseline需要,我们不需要)
- baseline是连续分,要转二分类必须定阈值,阈值难定。
- 我们的min门控是逐维度语义阈值,不需要手调全局阈值。
- 公平做法: 给baseline **扫所有阈值取最优**(sweep),即使最优它也差。已做,见§5。
- 用户纠结"没阈值不好比baseline",assistant澄清: **AUROC无需阈值**,已无阈值比过。阈值是假问题。

### 4.3 数据无 pairwise 结构的影响
- 240条每指令仅1张生成图,无"同指令多结果"配对 → EditReward原生pairwise跑不了。
- 好处: 审稿人"你没用EditReward原生pairwise"的反驳有硬回应(数据结构决定)。
- 用户新提议(§7): 每个case生成多张图,比"哪张好"(pairwise)——能给EditReward主场、GT更好标。
  但需**新生成图片**(要编辑模型+算力),且要保证配对有区分度。待定,需先确认有无现成多模型输出。

---

## 5. 已有实测数据 (全部用权威GT重算, train96 N=92 除非注明)

### 5.1 全版本 二分类 指标 (正类=坏图fail)
| 版本 | acc | recall | prec | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|
| P6.5 | 64.1% | 92.3% | 62.3% | 48 | 29 | 4 | 11 |
| P6.7-pre | 63.0% | 90.4% | 61.8% | 47 | 29 | 5 | 11 |
| P6.9-pre | 65.2% | 75.0% | 67.2% | 39 | 19 | 13 | 21 |
| P6.11-pre | 68.9% | 72.0% | 72.0% | 36 | 14 | 14 | 26 (2 err) |
| P6.12-pre | 67.4% | 76.9% | 69.0% | 40 | 18 | 12 | 22 |
| **P6.15-pre(615b)** | **69.6%** | 69.2% | **75.0%** | 36 | **12** | 16 | 28 |
| P6.19 iou0.3(当前) | 67.4% | 73.1% | 70.4% | 38 | 16 | 14 | 24 |
| P6.19 iou0.6 | 65.2% | 82.7% | 65.2% | 43 | 23 | 9 | 17 |
- **P6.15 是聚合最优 + FP最低(12)+ precision最高(75%)**,按FP优先原则是历史最佳。
- 早期(P6.5/P6.7)高recall(90%+)低precision(FP29)=偏松; 后期逐步收紧FP到12-16但recall掉到70%。
- 当前iou0.3(67.4%)未超过P6.15(69.6%),即P6.16→现在这一大轮在train96聚合上净负。

### 5.2 全集三方法 二分类对比 (baseline扫最优阈值)
| 方法 | acc | recall | prec | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|
| rubric P6.15 | 69.6% | 69.2% | 75.0% | 36 | 12 | 16 | 28 |
| rubric iou0.3 | 67.4% | 73.1% | 70.4% | 38 | 16 | 14 | 24 |
| EditReward(pairwise) | 64.1% | 73.1% | 66.7% | 38 | 19 | 14 | 21 (thr=1.59最优) |
| EditScore(pointwise) | 58.7% | 100% | 57.8% | 52 | 38 | 0 | 2 (thr=9.899) |
- **EditScore 58.7%是"假的"**: recall=100% FN=0 TN=2 FP=38 = 几乎全判坏(40好图误杀38)才凑出的。
  密扫3准则(准确率/F1/平衡准确率)均验证: 平衡准确率最优仅47.8%,怎么调阈值都分不开。**不是阈值没调好**。

### 5.3 AUROC (同口径,无阈值)
| 方法 | 全集AUROC | band AUROC(preservation-op,31case) |
|---|---|---|
| rubric iou0.3 | 73.0% | 70.9% |
| rubric P6.15 | 72.2% | 71.8% |
| EditReward | 60.4% | 59.0% |
| EditScore | 50.3% | 60.5% |
- rubric ~72% vs baseline ~60%/50%,领先~12点。
- **注意: min_score只有0-10十一档,大量并列(算0.5),压低了我们的AUROC,真实排序能力可能更高**。

### 5.4 band 内 pass组 vs fail组 分数分布 (18好/13坏)
| 方法 | pass组均值(应高) | fail组均值(应低) | 好坏差 | fail组中位数 |
|---|---|---|---|---|
| EditReward | 1.54 | 1.33 | +0.22 | 1.40 |
| EditScore | 8.65 | 7.39 | +1.27 | **9.19(!)** |
| rubric P6.15 | 7.89 | 5.23 | +2.66 | 6.00 |
| rubric iou0.3 | 7.94 | 4.92 | +3.02 | 6.00 |
- **EditScore坏图中位数9.19≈好图9.20**: 一半以上坏图给9分+,微缺陷完全没看见。核弹级证据。
- 我们好坏差是baseline的2-13倍。可做论文Figure(小提琴/箱线图: 好坏分布重叠 vs 分开)。
- **诚实**: 我们fail组范围[0,10],有坏图也给高分(漏检尾巴),对应clean_pass档37%是漏检。band里我们也有漏检,非完美。

### 5.5 分档准确率 (severity tier)
| 档位 | P6.15 | iou0.3 | iou0.6 |
|---|---|---|---|
| clean_pass(判pass) | 63.6% | 63.2% | 65.4% |
| moderate(合并pass+fail) | 70.0% | 56.0% | 54.8% |
| severe_fail | 83.3% | 82.8% | 74.3% |
- **severe_fail档最可信(83%)**: 说"严重失败"时八成真坏。
- **clean_pass档最不可信(63%)**: 说"干净"时37%其实是坏图漏检(FN重灾区,=Paper1关心的reversal-band)。
- **moderate档 P6.15(70%)碾压iou0.3(56%)**: 是P6.15优于iou0.3的主因,iou0.3中度地带误杀更多好图。

### 5.6 per-op 准确率 P6.15 vs iou0.3 (各8样本)
| op | P6.15 | iou0.3 | 谁优 |
|---|---|---|---|
| hair_edit | 100% | 71% | P6.15 +29 |
| accessory_edit | 88% | 50% | P6.15 +38 |
| age_gender | 75% | 50% | P6.15 +25 |
| body_edit | 62% | 50% | P6.15 |
| stylize_symbolic | 71% | 57% | P6.15 |
| identity_swap | 75% | 75% | = |
| stylize_preserve_id | 62% | 62% | = |
| face_edit | 57% | 71% | iou0.3 |
| clothing_edit | 71% | 86% | iou0.3 |
| multi_person_edit | 62% | 88% | iou0.3 +26 |
| other_human | 50% | 62% | iou0.3 |
| pose_action | 62% | 88% | iou0.3 +26 |
- **分工模式**: P6.15强在"局部/单主体精细编辑"(accessory/hair/age_gender/body/stylize_symbolic),
  因为重装Detector(tier1/2分层+DP4全覆盖标注+重定位)精准圈preserve区; iou0.3强在
  "多主体/全局/姿态"(multi_person/pose/clothing/face/other_human),因为精简版在多主体不会被
  tier分层/重定位框乱。
- **诚实**: 每op仅8样本,±1case=±12.5%波动,不稳。需扩样本(见§6.3)。

### 5.7 P6.15 vs iou0.3 结构差异
| 维度 | P6.15 | iou0.3(当前) |
|---|---|---|
| Detector SOP | 541行(tier1/2分层+relocation+DP4全覆盖标注) | 255行(P6.11精简,tier/relocation全删) |
| tier2重定位 | 有(5处调用) | 无 |
| Classifier prompt | 旧(含sub-ROI多维度段) | 新(删sub-ROI + 加目标物覆盖规则 + 加style-vs-identity规则) |
| N采样/IoU | N=3/0.3 | N=3/0.3(相同) |
- 注: "iou0.3"命名只是说它现用0.3,不是和P6.15的区别; 真正区别是重装 vs 精简Detector。
- **iou0.3那批train96结果是Classifier补丁前跑的,不含补丁**。公平比需补丁版重跑。

---

## 6. 错误归因 + 补丁 (支柱1的优化)

### 6.1 FP(误杀好图)归因 — 16个 (iou0.3, 权威GT)
- 构成: **DP4_preserve/P + certain violation = 10个(主犯)**; DP3_scope/P=2; DP1/M=2; DP4/M=1; DP5/M=1。
- 主犯根因: **不是Judge过严,是Classifier把"目标编辑必然波及的区域"误标成P**。
  例 gie_076ca8(用户确认): 指令"加翅膀",翅膀覆盖的向日葵田被标P → Judge在"该保留"前提下
  如实判violation → 误杀。Judge视觉观察100%对,判分逻辑因上游标签错而错。
- 细分3类病(非一个病):
  1. 目标物必然覆盖区被标P(翅膀盖花田/全息盖衬衫/新增设备) — 补丁1命中
  2. deep-transform/stylize/zoom整体变换该动主体/背景却判violation(变性别→天空/1940复古→脸/zoom→眼睛)
  3. 可能真violation(新增标牌/subtle smile改躯干) — 不该修
- min_score=6判fail的机制: aggregator derive_verdict: min∈[5,6]+**有certain violation→fail/moderate**;
  无certain→border-pass。所以单个DP4背景块certain violation(扣4分,10→6)就触发fail。

### 6.2 FN(漏检坏图)归因 — 14个
- 构成: **无violation(Detector漏框 或 Judge判no_change)=9个(主犯)**; 有violation但被override/skip放过=5个。
- 主犯9个: tone/identity微缺陷,Detector漏框或Judge看不出。**补prompt难修,需CV diff/SAM那类感知增强**。
- 次犯5个(assistant一度误判为"override太宽",实为): **Classifier把该保留细节误标M → Router
  skipped_mismatch跳过**。这5个都是 DP4_preserve+mpf=M+routed=skipped_mismatch:
  - 被误扔的violation ROI: cartoon eye/chest pocket and pen/hair and bindi/bangles/outer wall
  - 全是整体变换op(stylize_symbolic/stylize_preserve_id/multi_person): Classifier见"整图要风格化(M)"
    就把局部细节也标M,没意识到"风格可变但内容/身份要保留"。
  - Router规则(mpf_router.py:20): PRESERVE桶(DP4/DP3)+M → skipped_mismatch(该改的东西不能用
    该保留标准挑violation,合理规则,但前提是Classifier标对)。
  - **FP和FN同源**: 都是Classifier的M/P划分不准,方向相反(FP把P错成M?不,FP是把该改覆盖区错标P;
    FN是把该留细节错标M)。M/P这条线往任何一边推都按下葫芦浮起瓢。

### 6.3 已做/在做的补丁
- **补丁1 "目标物覆盖规则"** (已加, mpf_classifier.py): "指令add/place/overlay/insert新物体X,
  X必然占据/覆盖的区域是授权副作用,标F不标P; 仅限X物理必占区,其他背景仍P"。
  - 旧GT下10个FP离线验证修好4个(076ca8翅膀/678d63全息/6f4f77设备/35deec复古),0弄坏。
  - **未在train96全量跑过,且10个FP是旧GT挑的,需权威GT重验**。
- **补丁2 "style-vs-identity规则"** (已加, mpf_classifier.py): "整图风格转换(comic/anime/LEGO/
  vintage/relief)时,STYLE是M但局部细节(眼/脸/发/首饰/佩戴物/文字)的CONTENT&IDENTITY默认仍P,
  即使指令没明说preserve identity; 可用新风格重渲染,但存在/形状/数量/位置/身份要保留"。
  - 目的: 修§6.2那5个FN(眼睛/首饰从M→P → Router不skip → violation进分 → 判fail)。
  - **探路(只跑5个FN)被API额度403打断,作废**。但残缺数据显示标签在往对方向变:
    pico_3b37bc的eyes从M→P、robe pocket标P且judge=violation routed=fail(正是要的)。方向对,未证实最终verdict。

### 6.4 修不了的 / 待大改
- 9个FN(tone/identity微缺陷Detector漏框) — 需CV diff/SAM感知增强(用户可搭SAM服务,api调用,和DINO搭配)。
  assistant判断: 用户看过后认为"没有例子非要SAM才能判对"(gie_e9332f9/gie_37cf6e/gie_2b5ef384都不需要SAM),此路暂缓。
- Classifier M/P根本模糊 → 可能需恢复某种"维度拆分"(style-M+identity-P),但要避开旧sub-ROI的FN爆炸坑(用法B)。

---

## 7. 用户提出的新评测方案 (待定,需确认前提)

### 7.1 "同case生成多张图,比哪张好" (pairwise评测)
- 用户提议: train96每个case生成多张图,看打分工具能否区分哪张好哪张坏;用户人工标pairwise GT。
- assistant判断: 好处 = 绕开阈值(排序不需阈值)+ 给EditReward原生pairwise主场(公平)+ GT更好标
  (相对判断比绝对判断稳)+ 天然对应data selection下游(同case多候选挑最好)。
- **前提(未满足)**: 现在每case只1张生成图,需**新生成**。要确认: ①用什么模型生成(BAGEL/OmniGen2/
  Qwen-Image-Edit) ②每case生成几张(N=2~4) ③怎么保证配对有区分度(同模型多seed区分度低; 跨模型/
  跨质量档区分明显但显不出细粒度优势; 最有价值是"质量接近但有微缺陷差异"的配对,最难造最难标)
  ④标注量(96×N)。
- **状态**: 方向获assistant认可,但从"离线算指标"升级成"重新生成+重新标注"的工程,启动前需定上述4点。
  现有band主表(72 vs 60)不丢,新方案是"锦上添花的更公平pairwise评测"。

---

## 8. GT 治理 (今天理清的重大问题)

### 8.1 问题
- GT散落9个annotations快照+decisions日志,历次修改没统一落地。07-23的annotations_updated.json
  从旧版重生成,**丢失07-15的一批人工修正**(pico_61a8ec4等)。两版32个id冲突,20个在train96,
  影响约19个case对错判定 → 之前所有准确率数字都可能拿错GT算的。
- 用户原话: "每次你都说记住了。但是显然你没记住啊,你都给我丢了"。

### 8.2 解法 (已落地)
- 建 **gt_registry/gt_authoritative.json** (360uid,每个取标注历史最后确认)。
  - 314无冲突(9快照历史一致)自动采纳 + 46冲突用户看图逐个裁定(gt_conflict_review.html带图带按钮,
    导出gt_conflict_decisions.json: 21pass/21fail/4delete)。
- **gt_loader.py** 统一加载器,所有脚本从这读。
- **改GT强制流程(哪怕改1个)**: ①更新gt_authoritative.json ②追加history/log ③跑
  recompute_all_versions重算v1至今所有版本指标存metrics_snapshots/。
- 权威GT: binary 353(169pass/184fail) + skip3 + delete4 = 360。

### 8.3 相关教训(已记忆)
- gt_registry_authority.md, snapshot_must_include_results.md(P6.1-P6.17快照只存代码没存结果是疏漏,
  历史指标只能靠散落备份反推且不全)。

---

## 9. API 额度问题 (反复阻塞,必须解决)

- gpt-5.6-sol/gpt-5.4 走 vectorengine.cn。多次撞 **429(限流)** 和 **403(user quota not enough 额度耗尽)**。
- 用户充值过一次,但跑train96(135case)+补跑又耗尽。§6.3的5个FN探路再次被403打断作废。
- **CASE_WORKERS=3 + N=3** 已从"内层fan-out串行"改过(fan-out 5组×3炸过socket "No buffer space")。
- **待用户充值后重跑5个FN探路** → 确认补丁2是否修好 → 再决定全量。
- assistant建议流程: 批量跑前先查剩余额度/估算消耗,避免半途403浪费。

---

## 10. 下一步方案清单 (供用户思考,未排优先级定论)

1. **[等额度] 重跑5个FN探路** — 验证补丁2(style-vs-identity)是否修好那5个漏检,有无副作用(FP反弹)。
2. **补丁版跑train96全量** — 用补丁1+2版本,和P6.15/无补丁iou0.3三方对比,看净收益(FP降没降/FN涨没涨)。
   看能否同时拿到P6.15(局部编辑)和iou0.3(多主体)的优势。
3. **扩样本** — train96只8/op不稳,合并test264(每op+12→20)。前提: test264上跑当前版本(约261有效GT)。
   不用新标注。
4. **框band + band主表** — 已用方案2(preservation敏感op: face/age_gender/identity_swap/
   stylize_preserve_id,全集78个37fail/41pass平衡)。可进一步筛"微缺陷核"(baseline打高分但GT=fail)
   看差距是否从12点拉大到20-30点。
5. **[大改,谨慎] Classifier输出改/留清单(用法B)** — 若一句话补丁不够,升级schema给ROI带
   preserve_aspects/change_aspects,改Router消费逻辑。避开旧sub-ROI坑。
6. **[阶段B,重] SFT编辑模型端到端** — 我们筛 vs baseline筛 vs 随机,各训一个比效果。算力大,A成立后再做。
7. **[待定] 同case多图pairwise评测** — 见§7,需先定生成模型/张数/区分度/标注量。
8. **决策树/AUROC连续分** — 甲搁置,乙才需要。
9. **P6.15 vs iou0.3 主力选型** — P6.15聚合更优且局部编辑强,iou0.3多主体强+含补丁潜力。补丁版train96出来再定。
10. **标题敲定** — 等主表数据定型。方向2工作标题: "Beyond Holistic Scoring: Fine-Grained
    Preservation Scrutiny for Human-Centric Image-Editing Data Selection"。

---

## 11. 关键文件索引

### 数据/GT
- 权威GT: `rubric_learning_v5/gt_registry/gt_authoritative.json` + `gt_loader.py`
- GT变更历史: `gt_registry/history/`; 指标存档: `gt_registry/metrics_snapshots/`
- GT冲突裁定: `~/Downloads/gt_conflict_decisions.json` (46个); 无冲突: `/tmp/gt_no_conflict.json` (314)
- 原始标注: `rubric_learning_archive/rounds/round2/annotations_updated.json` (旧,含op/instruction/causes)
- 输入: `blinded_input_v4_10_train96.jsonl`(92) / `_test264.jsonl`(261有效)

### baseline
- 部署: EditReward(卡0/端口8101) + EditScore(Qwen3-VL-8B,卡3/端口8102), on 10.176.40.139
- 报告: `rubric_baselines/gonogo_train96_report.json` (旧GT跑,分数可复用)
- manifest: `rubric_baselines/manifest_train96.jsonl`
- 转发: `ssh -L 8101:localhost:8101 -L 8102:localhost:8102 -N dell@10.176.40.139`

### pipeline 版本结果 (train96)
- P6.15: `rounds/round3/v5_train96.jsonl.pre_p615b`
- iou0.3: `/tmp/iou_train96/v5_train96_iou0.3.jsonl`; iou0.6: `.._iou0.6.jsonl`
- 各历史版本: `rounds/round3/v5_train96.jsonl.{p6_5.bak,pre_p611,pre_p612,...}`

### 分析脚本 (rubric_learning_v5/scripts/)
- `version_metrics_table.py` 全版本二分类表 | `pipeline_auroc.py` AUROC
- `compare_three_methods.py` 三方法二分类(baseline扫阈值) | `severity_breakdown.py` 分档
- `attribute_errors.py` FP/FN归因 | `gen_error_review_html.py` / `gen_fn_explain_html.py` 错误讲解HTML
- `probe_fn5.py` 5个FN补丁探路 | `recompute_all_versions.py` GT变更后全版本重算

### 讲解HTML (rounds/round3/)
- `error_review_iou03.html` FP/FN错例带图 | `fn5_explain.html` 5个FN四工序讲解带图
- `gt_conflict_review.html` GT冲突带图带选择按钮

### 补丁位置
- `tools/mpf_classifier.py`: 补丁1(目标物覆盖规则) + 补丁2(style-vs-identity规则)
- 当前配置: Detector/Judge/Classifier 全 gpt-5.4; N=3; IoU=0.3; DP_GROUPS已回退; relocate已删

---

## 12. 关键决策的"用户原话"存档 (避免assistant转述失真)

- "先确定阈值然后比较三个方法" / "一个agent方法和两个MLLM方法比较,是否公平?"
- "我们唯一的护城河只有人像编辑+细粒度打分了" / "human-centric的意思是图像编辑的类型。human-centric image editing"
- "我本来想把路线甲,写成如何做才能模拟人类标注?毕竟我们整个过程,真的是模拟人类操作啊"
- "所以我们可以说我们的打分机制是hirechical或者有个taxonomy。是吧?"
- "决策树只是用于判断都超过了min,平手的情况" / "我选选项1"
- "如果我的下游验证是用这套方法选出TF的高质量样本来SFT微调模型...那么就不用AUROC,只看min和准确率"
  "如果...产出一个reward model,那么我就需要AUROC" "我可以选择两方面的baseline对比"
- "我们进行甲。目标是1)数据标注rubric以及流程 2)高质量精标数据集 3)SFT微调图像编辑模型的效果"
- "如果classifier分类的同时,也需要提供要M或者P的内容,会好一些吗?...模型觉得要改什么?要保留什么?
  可以改的是什么?不可以改的是什么?"
- "MLLM不会主动观察,我们尝试一套方法让模型主动去观察,我们以editing为场景做这件事" +
  "我们模仿an exam for active observers这篇文章去写整体的框架"(→assistant建议当motivation不当框架)
- "gie(nonpico)不全是人像"是assistant臆断,用户纠正: "我用LLM筛选过只要人像...后续我会再增加一些人像的数据集"
