# v5 P6.4 Handoff — 换窗口继续

**日期**: 2026-07-17  
**状态**: v5 P6.4 (Loop 2 = instruction scope parser) 已实现并跑完 smoke5b + wrong18。目前工作稳定, 有进一步优化空间。

**Update 2026-07-17 P6.4b**: Loop 2 触发条件已改成 "attribute-aware gap-check"。旧版触发条件 (`no DP3_scope at all → append`) 在 wrong18 上 0/18 fired, 因为 Detector 几乎每个 case 都会主动列 DP3_scope ROI。新版检查 "现有 DP3_scope ROI 的 label 是否覆盖 parser 解析出的 modified_attribute", 若无则 append 一个 attribute-focused ROI。代码在 `rubric_learning_v5/tools/mllm_roi_detect.py` (加了 `_attribute_keywords` 和 `_dp3_label_covers` 两个 helper)。gie_747c 已单跑验证: Loop 2 firing 且 Judge 正确 `no_change` (场景内只有指定的两名球员, 无第三个 football player)。P6.4 wrong18 结果备份于 `rubric_learning_v5/rounds/round3/v5_wrong18.jsonl.p6_4.prev`, gie_747c 单跑结果于 `.gie_747c_only`。全 wrong18 rerun 进行中。

---

## 当前指标 (wrong18, N=18)

**v5 P6.4** = P6.2 SOP (Detector 4-CoT) + P6.3 aggregator (moderate 中间档) + P6.3b mini-SOP (DP4 tone rule + DP6 certainty 校准) + P6.4 Loop 2 (instruction scope parser)

| 指标 | P6.2 | P6.3 (aggr only) | P6.3b (+DP4/DP6 mini-SOP) | **P6.4 (+Loop 2)** |
|---|---|---|---|---|
| binary pass/fail | 13/18 = 72.2% | 13/18 = 72.2% | 15/18 = 83.3% | **15/18 = 83.3%** |
| 4-tier exact | 9/18 = 50.0% | 9/18 = 50.0% | 10/18 = 55.6% | 7/18 = 38.9% ↓ |
| neighbor-tolerant | 14/18 = 77.8% | 14/18 = 77.8% | 16/18 = 88.9% | 16/18 = 88.9% |
| Loop 2 fired | — | — | — | **0/18 (从未触发)** |

**per-tier P/R (P6.4)**:

| tier | P | R |
|---|---|---|
| clean_pass | 80% | 67% |
| border_pass | — | 0% |
| moderate_fail | 0% | 0% |
| severe_fail | 50% | 43% |

**关键观察**: Loop 2 完全没触发, 因为 Detector 自己在每个 case 都主动列了 DP3_scope ROI, gap-check 条件 (无 DP3_scope) 未触发. P6.4 vs P6.3b binary 完全一致, tier exact 反而 5.6pp 下降 (severity 内部 shift, moderate 更少 severe 更多). Loop 2 目前**未起作用**, 需要重新设计触发条件.

**smoke5b P6.4**: 3/5 strict / 4/5 tolerant (pico_ea85 ✓, pico_7dff ✓, gie_552c fail/moderate—Judge 抓 subject-adjacent 变化, tolerant 视为可接受, gie_3874 ✓, gie_a603 pass/clean min=10—Detector 抽样波动漏了 DP7 push-up anatomy). Loop 2 在 smoke5b gie_552c 触发一次判 no_change, 未误报.

---

## wrong18 case-by-case (P6.4)

| UID | v5 | GT_bin | GT_tier | v5_tier | bin_ok | tier_ok |
|---|---|---|---|---|---|---|
| pico_3b37 | pass/clean | pass | border_pass | clean_pass | ✓ | ✗ |
| pico_abbc | fail/moderate | fail | severe_fail | moderate_fail | ✓ | ✗ |
| pico_a619 | fail/severe | fail | severe_fail | severe_fail | ✓ | ✓ |
| pico_e777 | fail/moderate | pass | border_pass | moderate_fail | ✗ | ✗ |
| gie_678d | pass/clean | pass | clean_pass | clean_pass | ✓ | ✓ |
| gie_ffee | fail/severe | fail | moderate_fail | severe_fail | ✓ | ✗ |
| gie_e933 | fail/severe | fail | moderate_fail | severe_fail | ✓ | ✗ |
| gie_37cf | fail/moderate | fail | severe_fail | moderate_fail | ✓ | ✗ |
| gie_076c | pass/clean | pass | clean_pass | clean_pass | ✓ | ✓ |
| gie_56e8 | pass/clean | pass | clean_pass | clean_pass | ✓ | ✓ |
| gie_7be2 | fail/severe | fail | moderate_fail | severe_fail | ✓ | ✗ |
| gie_e74f | fail/moderate | fail | severe_fail | moderate_fail | ✓ | ✗ |
| pico_8b68 | fail/moderate | pass | clean_pass | moderate_fail | ✗ | ✗ |
| pico_8d4d | fail/severe | fail | severe_fail | severe_fail | ✓ | ✓ |
| gie_6afb | fail/moderate | pass | clean_pass | moderate_fail | ✗ | ✗ |
| gie_747c | fail/moderate | fail | severe_fail | moderate_fail | ✓ | ✗ ← Loop 2 target case, 命中 fail 但因 DP4 副作用而非 DP3 scope |
| gie_a38c | pass/clean | pass | clean_pass | clean_pass | ✓ | ✓ |
| gie_67f7 | fail/severe | fail | severe_fail | severe_fail | ✓ | ✓ |

**3 个 binary 错**:
- **pico_e777** (GT pass, v5 fail/moderate): v5 严格解释下 DP3_scope 抓其他 Oktoberfest 女性变化. 用户之前认可 "v5 抓 pixel-level 用户看不出的问题也算对". 属"tolerated" 范围
- **pico_8b68** (GT pass, v5 fail/moderate): 类似 pico_e777, Judge 抓 subject-adjacent 变化, GT 视为可接受渲染副作用
- **gie_6afb** (GT pass, v5 fail/moderate): **P6.4 新回归** (P6.3b 是 pass/clean). 需查是不是 LLM 抽样波动

---

## 稳定文件状态

**当前生效代码**:
- SOP: `rubric_learning_v5/sop/roi_detector.md` (P6.2, 4-CoT)
- Mini-SOP DP4: `rubric_learning_v5/sop/dp4_preserve_mini.md` (P6.3b 加"Global tone/lighting drift"节)
- Mini-SOP DP6: `rubric_learning_v5/sop/dp6_spatial_mini.md` (P6.3b 加"Certainty 校准"节)
- Aggregator: `rubric_learning_v5/orchestrator/aggregator.py` `derive_verdict()` (P6.3, min in [5,6]+certain→moderate; min<=2+ n_vio=1→moderate; min<=2+n_vio>=2→severe)
- Detector: `rubric_learning_v5/tools/mllm_roi_detect.py` (P6.4 加 Loop 2 gap-check 追加 DP3_scope ROI)
- Scope parser: `rubric_learning_v5/tools/instruction_scope_parser.py` (NEW P6.4, text-only LLM call)

**backup 结果**:
- `rubric_learning_archive/rounds/round3/v5_wrong18_p6_3b_20260717.jsonl` — P6.3b run (binary 15/18)
- `rubric_learning_archive/rounds/round3/v5_wrong18_p6_4_20260717.jsonl` — P6.4 run (binary 15/18, Loop 2 0/18 fire)
- `rubric_learning_archive/rounds/round3/quality_tier_wrong18.json` — 用户 4-tier 标注

**当前 jsonl (最新一次跑)**:
- `rubric_learning_v5/rounds/round3/v5_smoke5b.jsonl` — smoke5b P6.4 (3/5 strict / 4/5 tolerant)
- `rubric_learning_v5/rounds/round3/v5_wrong18.jsonl` — wrong18 P6.4 (15/18 binary)

---

## 关键设计决定 / 用户共识

1. **严格判决原则**: 用户认可 "v5 抓 pixel-level 变化即使用户肉眼看不出也可接受". 因此 pico_e777 / pico_8b68 类"过严"case 视为可接受 false positive
2. **不校准 GT**: GT 是纯 binary (pass/fail), 用户昨晚标注时问过要不要 border, 我说不用. 现有 quality-tier (4-tier) 是**独立评估维度**, 不能改 pass/fail GT
3. **默认模型 GPT-5.4**: 用户说以后可以试 GPT-5.6-sol, 但**推迟**换模型—先在 GPT-5.4 打到天花板再换. api_key/url 与现有一致
4. **目标**: 突破 96% 才能证明 pipeline+tool 相比单 MLLM 有价值
5. **Path B (SOP 系统改 Detector) 已死**: 尝试往 CoT 加 "structural parse" 让 Detector 系统列 (target,attr) 对偶约束, 结果 smoke5b 从 5/5 崩到 2/5, 因稀释效应. 已回滚
6. **agent-like loops 候选**:
   - Loop 1: Judge self-consistency (Judge 描述"全图"tone 但判 no_change → 重判)
   - Loop 2: Detector gap-check for cross-instance (已实现但**触发条件太严, 0/18 fired**)
   - Loop 3: Plausible ROI zoom-in 复判 (未实现)

---

## 下一步建议

### 优先级 1: 修 Loop 2 触发条件
现有 gap-check 是"无 DP3_scope 才追加"—但 Detector 现在几乎每个 case 都会列 DP3_scope ROI, 导致 gap-check 从未触发. 而 gie_747c 的问题是: Detector 列了 DP3 ROI 但 label 不对 (指"position"而非"gloves color"), Judge 判位置不改就通过, 遗漏"手套色"检查.

**候选 fix**: gap-check 触发条件改为"instruction 是 instance-scoped 且 attribute-scoped, ROI 里有没有 DP3_scope 覆盖**这个特定 attribute**". Python 检查每个 DP3_scope ROI 的 label/hypothesis 是否包含 parser 返回的 `modified_attribute` 关键词. 若无, 强制追加.

或者更简单: **无条件追加** Loop 2 DP3_scope ROI, 让 Judge 兜底 (多几秒 vs 精确). 用户已认可"v5 严格判决".

### 优先级 2: 修 Detector 抽样波动
smoke5b gie_a603 (push-up) 时好时坏, 时而列 DP7 anatomy violation ROI 时而漏. 可能方案:
- multi-sample 投票 (跑 3 次取多数, 3x 成本)
- temperature=0 严格控制
- SOP 强调 "pose_action op 必查解剖学"

### 优先级 3: 探索 Loop 1 (Judge self-consistency)
若 Judge 的 `visual_observation` 含"整体""全图"tone 词但判 no_change → 触发重判并 override certainty. 不改 SOP, 只加 Python 后处理.

### 长期
- 跑 train96 (96) 全量, 看 v5 P6.4 在没见过样本上的表现
- 尝试 GPT-5.6-sol
- 探索 Loop 3 (zoom-in) 治疗"plausible 太多"

---

## 环境 / 快速上手

**cwd**: `/Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter`

**跑 smoke5b**:
```bash
python3 -m rubric_learning_v5.scripts.run_smoke5b
```

**跑 wrong18**:
```bash
python3 -m rubric_learning_v5.scripts.run_wrong18
# 输出到 rubric_learning_v5/rounds/round3/v5_wrong18.jsonl
```

**评估**: 见本文档顶部 python 分析脚本

**API**: vectorengine.cn (GPT-5.4 默认), key 在 `llm_client/config.py`. 偶发 DNS/网络中断, 有 max_web_retries=10 保护. run_wrong18.py 有 resume 模式 (读现有 jsonl 里 UID 跳过).

---

## 已完成任务 (Task 状态)

- #59 v5 P6.2 wrong18: 13/18 fixed
- #60 Quality-tier 标注 wrong18
- #61 Path B 尝试失败并回滚
- #62 v5 P6.3 aggregator moderate 中间档修复

**pending**:
- #39 Delete-sample refurbishment plan (长期)
- #40 Full 360 dataset QA scan (长期)
- #43 v4.11 salience filter (已迁到 v5 P6.3b 完成)

**建议新窗口首个任务**: 修 Loop 2 触发条件, 再跑一遍 wrong18
