# v5 P6.5 Handoff — 换窗口跑 train96

**日期**: 2026-07-18
**目标**: 在新窗口后台跑 train96（96 case, P6.5 生产链），拿到"改 SOP 前"的 baseline 数字。跑完回来 review + 决定要不要改 SOP。

---

## 当前生产链 = P6.5

| 阶段 | 配置 |
|---|---|
| Phase A Detector | **N=3 独立采样 + union merge (bbox IoU>0.3)**（`rubric_learning_v5/tools/mllm_roi_detect.py`, DETECTOR_N_SAMPLES=3） |
| Loop 2 | **attribute-aware DP3_scope gap-check**（`parse_instance_scope` → 若 label 不覆盖 modified_attribute 则 append DP3_scope ROI） |
| Phase C Judge | 单次 call/ROI（无 vote） |
| Aggregator | P6.3 版（min in [5,6]+certain→moderate 等），`orchestrator/aggregator.py` |

**未采用**（都试过 wrong18 上零收益或净负）：
- Judge vote-N3（`apply_judgevote_n3.py`）
- Loop 1 reflection rejudge（`apply_loop1_rejudge.py`）
- offline majority/strict filter（`rescore_vote_majority.py`）

---

## wrong18 已确认的成绩

GT 已含用户 2026-07-17 更正（pico_3b37 → moderate_fail, pico_e777 → severe_fail）：

| variant | binary | tier exact | neigh |
|---|---|---|---|
| P6.3b (旧生产) | 15/18 = 83.3% | 10/18 = 55.6% | 15/18 = 83.3% |
| **P6.5 union (当前生产)** | **15/18 = 83.3%** | **11/18 = 61.1%** ← 新高 | 15/18 = 83.3% |

wrong18 剩下的 3 个 binary 错（gie_37cf, pico_8b68, gie_a38c）已确认为 **SOP 层的系统性问题**，不是采样噪声。用户已 review 并归纳为 5 类失败模式（见 `wrong18_review_20260718.md`）。

---

## 新窗口要做的事

### 1. 后台跑 train96

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit/sampling_and_filter
nohup python3 -m rubric_learning_v5.scripts.run_train96 > /tmp/run_train96.log 2>&1 &
```

**预估时间**: ~9-15h（wrong18 是 1.5h/18 case ≈ 5min/case；96 case 约 8-12h，Detector N=3 已并发化，Judge 是瓶颈）
**Resume 支持**: 有——`run_train96.py` 会跳过 jsonl 里已有 UID，Ctrl-C 断了直接再跑即可
**输入**: `rubric_learning_archive/rounds/round2/blinded_input_v4_10_train96.jsonl`（96 行）
**输出**: `rubric_learning_v5/rounds/round3/v5_train96.jsonl`

### 2. 跑完统计

用 `eval_wrong18_p6_4b.py` 类似的脚本对 train96 跑 binary / tier / neighbor。需要新写 `eval_train96.py`（复制 wrong18 版改路径），GT 从 `annotations_updated.json` 的 `manual_verdict` 字段读。

如果 train96 上有 quality-tier 标注文件，一并对比 tier；如果没有只对比 binary。

### 3. 报告给用户判断是否改 SOP

关键数字：
- **binary accuracy** —— 目标 ≥ 90% 认可为生产可用
- **op-wise breakdown**（哪几个 op 系统性错？stylize / face_edit / clothing_edit 分别多少）
- **失败 case 的 obs 关键词**（Judge 有没有普遍不提 orientation / geometry / attribute drift）

---

## wrong18 review 归纳（用户 2026-07-18 review 结论）

5 类失败模式（详见 `wrong18_review_20260718.md`）：

- **A. Judge 检查清单盲区** — pico_e777 (脸朝向), gie_e74f (轮辐几何)
- **B. Detector label 属性不足** — gie_37cf (牌子底色、字体宽度)
- **C. Detector 完全漏了远景/小物件** — pico_e777 (背景人物)
- **D. Detector 物体识别错** — gie_747c (football label 是手套；"Jets" 队名待核实)
- **E. verb-scan 假警报** — 87% 的 verb-scan gap 是误报

**Loop 3 verb 表方向已否决** —— 信号太弱（wrong18 上只 1 case 真救）。

**候选 SOP 补丁**（等 train96 数据回来再决定要不要做）:
- **A**: 给 DP4/DP5/DP7 mini-SOP 加"必查 attribute 维度"清单（orientation/gaze/tilt、轮辐/wheel radial 对称）
- **B**: Detector prompt 让 hypothesis 显式提及 attribute dimension（不只是 label 名词）
- **C**: 网格 sanity sweep（背景远景漏检）
- **D**: Detector "verify before naming object" 提示

---

## 关键文件路径

| 文件 | 用途 |
|---|---|
| `rubric_learning_v5/tools/mllm_roi_detect.py` | Detector（N=3 vote + Loop 2） |
| `rubric_learning_v5/tools/mllm_crop_judge.py` | Judge (`judge_crop` + `rejudge_reflection`) |
| `rubric_learning_v5/tools/instruction_scope_parser.py` | Loop 2 text LLM |
| `rubric_learning_v5/orchestrator/judge_uid.py` | 单 case 编排 |
| `rubric_learning_v5/orchestrator/aggregator.py` | Phase D 聚合 |
| `rubric_learning_v5/scripts/run_train96.py` | 96 case 驱动 (NEW) |
| `rubric_learning_v5/scripts/run_wrong18.py` | 18 case 驱动 |
| `rubric_learning_v5/scripts/eval_wrong18_p6_4b.py` | wrong18 eval (含 vote-support stats) |
| `rubric_learning_v5/rounds/round3/v5_wrong18.jsonl` | wrong18 最新结果 (P6.5) |
| `rubric_learning_v5/rounds/round3/wrong18_review_20260718.md` | 用户 review 归纳 |
| `rubric_learning_archive/rounds/round2/annotations_updated.json` | GT binary source |
| `rubric_learning_archive/rounds/round3/quality_tier_wrong18.json` | wrong18 tier GT（已含用户 07-17 更正） |

---

## 环境 / API

- Python 3.9 在 anaconda3；`llm_client/config.py` 有 API key（vectorengine.cn, GPT-5.4）
- 偶发 DNS/proxy 超时；`call_mllm_refine` 已带 max_web_retries=10 保护
- 可安全 Ctrl-C 中断，resume 靠 jsonl UID 去重

---

## 已完成 tasks 快照

- #1-#8, #10-#12, #14-#17 已 close（详见 TaskList 状态）
- 未做：train96 全跑 + eval + SOP 补丁决策

**建议新窗口首个 prompt**:
> 我要跑 train96 拿到 P6.5 baseline。读 `rubric_learning_v5/rounds/round3/HANDOFF_P6_5_TRAIN96.md`，然后启动 `run_train96.py` 后台跑。跑完写 eval 出 binary/tier 表。
