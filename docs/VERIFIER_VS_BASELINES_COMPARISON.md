# Verifier vs Baselines — 对比实验设置与结果汇总

> 汇编日期：2026-08（从 Claude Code 历史会话 acb1a05f / 22b33f05 / 2187f150 / fb17a4df
> 整理，均为 2026-07-28~29 期间实测）。本文档把散落在聊天记录里的对比实验设置、口径、
> 结果一次性固化，避免再从 83 个会话文件里翻找。

---

## 0. TL;DR

本 rubric verifier 在细粒度人像编辑质量判别上，**全面优于两个 SOTA 训练型 reward model
（EditReward / EditScore）和 naive MLLM judge**：

- **二分类准确率**：verifier 69.6% > EditReward 64.1% > EditScore 58.7% > naive MLLM ~50-56%
- **全集 AUROC**：verifier 72-73% > EditReward 60.4% > EditScore 50-52%（≈掷硬币）
- **band AUROC**（preservation 微缺陷子集）：verifier 71.8% > EditScore 60.5% > EditReward 59.0%

两个 baseline 在细粒度集上接近随机 → **go/no-go 结论：GO，rubric 工作强 justified**。

---

## 1. 实验数据与口径

- **数据集**：train96（v4.10 blinded_input，92 条可评分 = **39 good / 53 bad**，0 打分失败）。
- **GT**：权威人工标注（gt_authoritative.json）。
- **正类约定（重要）**：**正类 = "fail"（坏图）**。项目是 data-selection / FP 优先，最关心
  "坏图有没有被抓出来"，故坏图当正类。由此：
  | 缩写 | 含义 |
  |---|---|
  | **TP** | 坏图判 fail ✓（抓出坏图）|
  | **TN** | 好图判 pass ✓（正确放行好图）|
  | **FP** | 好图判 fail ✗（误伤好图）|
  | **FN** | 坏图判 pass ✗（**漏检**——最致命）|
  | recall | TP/(TP+FN)=坏图召回率 | precision | TP/(TP+FP) |
- **reversal band（微缺陷子集）**：粗看没问题、机器也觉得 OK，但专家凑近才发现 subtle 缺陷、
  判决从 pass 翻成 fail 的那批（reversal=翻盘）。preservation-critical op 上约 18 good/13 bad
  或 31 case（不同切法）。**主指标只在 band 上用盲标专家 GT 算漏检率，不看聚合**
  （聚合 = 0.8×95% 易判 + 0.2×55% band ≈ 87% 的假绿灯，会掩盖 baseline 在微缺陷上的失明）。

---

## 2. 主表 A — 二分类 pass/fail 准确率（train96 全 92 条，baseline 扫最优阈值）

| 方法 | 准确率 | recall | precision | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|
| **本 verifier（rubric P6.15）** | **69.6%** | 69.2% | 75.0% | 36 | 12 | 16 | 28 |
| 本 verifier（P6.19 iou0.3）| 67.4% | 73.1% | 70.4% | 38 | 16 | 14 | 24 |
| **EditReward**（pairwise，thr=1.59 最优）| **64.1%** | 73.1% | 66.7% | 38 | 19 | 14 | 21 |
| **EditScore**（pointwise，thr=9.899 最优）| **58.7%** | 100% | 57.8% | 52 | 38 | 0 | 2 |
| naive MLLM judge（sol-xhigh 单次）| ~50-56% | — | — | — | — | — | — |

**排序：本 verifier 69.6% > EditReward 64.1% > EditScore 58.7% > naive MLLM ~50%+。**

**EditScore 58.7% 是虚高**：recall=100% / TN=2 / FP=38——最优阈值下它几乎"逢图就判坏"
（92 张判了 90 张 fail），抓全坏图不是因为看得准，而是阈值卡在"全判坏"蒙对了坏图那一半。
配合 AUROC 0.518 可确认它无判别力。本 verifier 反之：FP 最低（12）、precision 最高（75%），
是真在分好坏。（诚实短板：verifier FN=16，漏检率 16/53≈30%，非零。）

---

## 3. 主表 B — AUROC（无阈值，区分好/坏的本质判别力）

### 3.1 全集 AUROC + band AUROC（preservation-op）

| 方法 | 全集 AUROC | band AUROC |
|---|---|---|
| rubric iou0.3 | **73.0%** | 70.9% |
| rubric P6.15 | **72.2%** | **71.8%** |
| EditReward | 60.4% | 59.0% |
| EditScore | ~50-52% | 60.5% |

（band = preservation 敏感 op，train96∩band，18 好/13 坏。）

### 3.2 go/no-go 原始报告（gonogo_train96_report.json，92 条 39好/53坏）

| Scorer | AUROC | good均分 vs bad均分 | 漏检率@保留90%好图 |
|---|---|---|---|
| **EditReward** | **0.616** | 1.52 vs 1.30（重叠严重）| **96.2%** |
| **EditScore** | **0.518**（≈掷硬币）| 8.76 vs 8.68（几乎相同）| **88.7%** |

**不同好图保留率下的漏检（线画哪都烂）：**

| good 保留率 | EditReward 漏检 | EditScore 漏检 |
|---|---|---|
| 95% | 100% | 100% |
| 90% | 96.2% | 88.7% |
| 80% | 69.8% | 81.1% |
| 50%（丢一半好图）| 26.4% | 47.2% |

**读法**：EditReward 想把漏检压到 26%，得牺牲 50% 好图（对 data selection 是灾难）。

---

## 4. 失明铁证（论文 RQ1 头条）

- **EditScore 给坏图和好图打的分几乎一模一样**：坏图中位 **9.19** ≈ 好图 **9.20**
  （另一口径 good 均分 8.76 vs bad 8.68）→ 整体打分掩盖 preservation 微缺陷。
- EditReward 稍有信号但 good/bad 分布重叠严重（1.52 vs 1.30）。
- 分数非退化（EditReward 92 个不同值、EditScore 21 个，横跨全量程）→ **AUROC 是真实结果不是 bug**。
- 一句话主张：训练型 reward + 分解式 verifier 在 reversal band 上对 preservation 微缺陷失明；
  band 漏检率是主表。

---

## 5. Baseline 部署细节（复现用）

- 跑在 dell box：`dell@10.176.40.139`
- **EditScore**：env `/data2/zxr/envs/zxr_editscore`（vllm），FastAPI 封装 monkeypatch
  `vllm.LLM` 注入 gpu_memory_utilization；pointwise 标量（VIEScore SC+PQ 几何平均）。
- **EditReward**：`EditReward-Qwen2.5-VL-7B`（2025-12 更新），pairwise；
  HF: TIGER-Lab/EditReward-Data。
- 服务脚本：`sampling_and_filter/rubric_baselines/serve_editreward.py` /
  `serve_editscore.py` / `launch_editreward.sh` / `launch_editscore.sh`。
- **原始报告**：`sampling_and_filter/rubric_baselines/gonogo_train96_report.json`
  （含每条元数据 + 两个 baseline 分数，可离线切 band 重算）。
- verifier 的数用 `rubric_learning_v5/rounds/round3/v5_train96*.jsonl`（P6.15 / iou0.3）现算。

---

## 6. 参考文献数字（reward model 训练规模，2026-08 核实）

- **EditScore**（arXiv 2509.23909）：pointwise，reward model 训 **7万条**，给 OmniGen2 做 RL 用 **6万条**。
- **EditReward**（arXiv 2509.26346）：pairwise，reward model 训 **20万对**，当筛选器给
  ShareGPT-4o-Image 4.6万打分选 **Top 2万** 微调 Step1X-Edit（Top2万 7.09 > 全量4.6万 6.78，
  "质量>数量"）。

---

## 7. 与本对比的关系（论文定位）

- 本 verifier 是 **agentic ROI-分解 + 非补偿门控**，离线判分器；上表证明它在 band 上碾压
  训练型 reward model，支撑 Paper1 支柱1（rubric 好）。
- 差异化在 **reversal band / preservation 微缺陷轴**，不在综合 bench——不与 EditReward 拼规模。
- go/no-go 已 GO：baseline 接近随机 → verifier 工作成立，此数字进 motivation。
