# Verifier 提速实验定稿 (2026-08-05)

**结论一句话:没有任何"换引擎 / 换判法"方案能在速度/准确率上赢过 gpt-5.4 verifier。
提速这条路走到头。gpt-5.4 整条 verifier (~161s/case, acc 72.8%) 保持为定稿判分器。**

---

## ⚠️ 表格更正 (2026-08-06): 原表口径不一致, 见下方同口径表

原六引擎表混了两处不可比: (a) luna/gemini verifier 是 N=20 子集, 却跟 sol/gpt-5.4
的全量 N=92 并排比准确率; (b) gpt-5.4 基线 72.8% 是 A2 口径(固定ROI、跳Detector、消噪),
其他是走真实 Detector(带 ~40% 采样噪声)。两者不能并排下"谁强于谁"的结论。
以下**同口径表**(全部全量 92 + 走真实 Detector)为准。

### 同口径 verifier 对比 (全 92 + 真实 Detector, 唯一可比)

| 方案 | 中位耗时 | 对比 161s | 准确率 | 漏检率(FN) | 误拒率(FP) | 可评分 N |
|---|---|---|---|---|---|---|
| gpt-5.4 verifier (live 原生, 定稿) | ~161s | 1.0x | 70.7% | — | — | 92 |
| gpt-5.6-sol verifier | 128s | 1.3x | 68.2% | 25%(13) | 41%(15) | 88 |
| gpt-5.6-luna-max verifier | 90s | 1.8x | **52.3%** | **43%(22)** | **54%(20)** | 88 |

结论: **gpt-5.4 (70.7%) 与 sol (68.2%) 只差 2.5 点, 在 Detector ~40% 噪声内, 不构成
"5.4 强于 sol"的可信结论 — 两者约等。** luna-max (52.3%) 则明显更差 (漏检 43% + 误拒 54%
双高), 这是超出噪声的真差距 — luna-max 当 verifier 引擎不行 (印证 "luna 单当 Detector
掉到 64.1%" 的旧发现, max 档更糟)。gpt-5.4 保持定稿判分器。

### 仅供参考 (N=20 子集, 不可与上表并排)

| 方案 | 中位耗时 | 准确率 | FN | FP | N |
|---|---|---|---|---|---|
| gpt-5.6-luna verifier | 128s | 65% | 2 | 5 | **20 (子集)** |
| gemini-3.6-flash verifier | 63s | 65% | 6 | 1 | **20 (子集)** |

### 一次性判官 (naive, 无 Detector, 全量 92)

| 方案 | 中位耗时 | 准确率 | 漏检率 | 误拒率 |
|---|---|---|---|---|
| gpt-5.6-sol-xhigh 一次性 | 42s | 64.1% | 25.5% | 51.4% |
| gpt-5.6-luna N=3 平均 | 24s | 56.5% | 69.1% | 5.4% |

判读纪律: **速度是干净信号**; 准确率单跑带 Detector ~40% 采样噪声,
几点以内的差是噪声, 只有大差距和 error-shape 有意义。

### ★ verifier 机制增益的关键疑点 (2026-08-06, 待 luna-max 三件套补完)

用户质疑: sol verifier(68.2%) vs sol-xhigh 裸判(64.1%) 只差 4 点, verifier 不值。
核实发现更尖锐: **两者漏检率完全相同(都 25.5%)**, verifier 那 4 点全来自"少误拒"
(51.4%→40.5%), 在"放过坏编辑"这个命根指标上一点没赚。但该对比有 confound
(verifier=sol, 裸判=sol-**xhigh** 更强档)。故正跑 **luna-max 同引擎三件套**
(verifier / 一次性 / N=3) 消 confound, 干净回答 "ROI verifier 能否把漏检压到裸判之下"。
### ★ luna-max 同引擎三件套结果 (2026-08-06, confound 已消)

| luna-max 模式 | 中位耗时 | 准确率 | 漏检率(FN) | 误拒率(FP) | N |
|---|---|---|---|---|---|
| verifier (全 pipeline) | 90s | 52.3% | **43%(22)** | 54%(20) | 88 |
| 一次性裸判 (1 call) | 16s | 50.0% | **75%(41)** | 14%(5) | 92 |
| N=3 平均 | 18s | 52.0% | **74%(40)** | 11%(4) | 91 |

**关键结论: 同引擎下 ROI verifier 确实把漏检压下来了 (43% vs 裸判 74-75%, 砍约 30 点)。**
这与 sol 组相反 (sol verifier 没压下漏检) — 说明 "verifier 不值" 的印象部分是被
sol(verifier) vs sol-xhigh(裸判) 的档位 confound 骗的: 裸判用了更强的 xhigh 档抹平差距;
同档比, verifier 的 ROI 机制真在抓裸判漏掉的坏编辑。

两大 caveat:
1. **luna-max 当引擎整体就烂** — verifier 43% 漏检虽比裸判好, 绝对值仍远高于
   gpt-5.4/sol verifier 的 ~25%。三种模式 acc 全在 50-52%。luna-max 配不上 verifier。
2. **N=3 对 luna-max 几乎无用** (74% vs 一次性 75%) — 再次印证: 平均只压随机抖动,
   治不了系统性失明。

综合定论: verifier 机制本身有价值 (同引擎砍漏检 ~30 点), 但价值高度依赖引擎质量。
gpt-5.4 (漏检 ~25%) 仍是定稿判分器; luna/luna-max/gemini/sol 换引擎均不划算。

---

## 为什么每个都不行

- **全 pipeline 三个 (sol/luna/gemini)**: 要么慢 (sol 1.3x 且 acc 掉 4.6 点),
  要么快但漏检翻倍 (gemini 2.6x / 漏检 ×)。luna 全 pipeline 漏检最低 (FN2) 但只 1.3x。
- **一次性判官两个 (sol-xhigh / luna-N3)**: 快是真快 (3.8x/6.7x),但全图一眼看不见细粒度
  缺陷 → 漏检 25.5% / 69.1%。按 FP 优先原则直接出局。
- **N=3 平均机制**: 只压随机抖动 (train96: 均值极差 1.5, 17% case 极差≥3),治不了系统性失明
  (luna 一致自信漏检, 平均反而抹掉偶尔看见的那次低分)。机制本身好, 该用在 Detector 层
  (对上 Detector N=3 采样 35% 不稳的 TODO), 不该拿来替 verifier。

## 瓶颈定位 (JUDGE_WORKERS=16 探针, sol)

单 case 阶段耗时: Detector(phase_a) 47-85s | Classifier 27-42s | Judge+Arbiter 25-48s。
- JUDGE_WORKERS=16 已让 Judge 成为最小段 → **并发杠杆用尽**。
- 瓶颈在 Detector/Classifier 的**单次调用固有延迟**, 三段串行数据依赖不能重叠, 加并发不再变快。
- 根因是引擎单次调用慢, 不是并发度。

## 还没碰的两条提速路 (都不免费, 待定)

1. **级联预筛**: 便宜判官只在 fail 端短路 (判fail直接采纳 / 判pass升级verifier兜底)。
   离线估算约省 65% verifier 调用、漏检 25.5%→12.7%, 但误拒累加。
   数据发现: sol 判 fail 时 **DP4_preserve 最准 (77%)**, 非DP4 才是误拒重灾区 (52%)。
2. **砍 Detector 的 N / 重试**: Detector 是单 case 最大头, 但 N=3 是为抗噪 (单次 35% 不稳),
   砍了伤稳定性, 必须用抗噪评测验证, 不能单次全量对比。

## 附带修复

- `llm_client.py`: gpt-5.6-sol 系列不支持 `top_p` (报错伪装成 429, 靠重试硬撞拖慢单 case,
  曾见 402s 异常值)。已加 `_supports_top_p()` 门控, sol 家族 (含 -xhigh/-max) 不发 top_p。
  本次 sol 全量的速度数带此 bug 噪声 (8 次 top_p 429); 下次跑 sol 干净。

## 结果文件登记 (round3/, 永不删)

- `engine_speed_gpt-5.6-sol.jsonl` — sol 全 pipeline 全量
- `engine_speed_gpt-5.6-luna.jsonl` / `engine_speed_gemini-3.6-flash.jsonl` — N=20 子集
- `naive_judge_gpt-5.6-sol-xhigh.jsonl` — sol-xhigh 一次性判官全量
- `naive_judge_vote_gpt-5.6-luna_n3.jsonl` — luna N=3 平均判官全量
- 脚本: `scripts/run_engine_speed_test.py`, `scripts/run_naive_judge_baseline.py`,
  `scripts/run_naive_judge_vote.py`
