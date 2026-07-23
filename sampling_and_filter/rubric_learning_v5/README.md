# Rubric Learning v5 — 分层 MLLM + cv2 + Agent 决策架构

**背景**: v3 → v4.10 (14 阶段 SOP 迭代) 在 test 264 达 51.4% agreement, 跟 LLM
直接打分基线 (45-55%) 持平, 说明**架构瓶颈** — 主 agent 100 页 SOP + subagent
认知过载. v5 分层重构.

**归档**: v4 全套工作在 `../rubric_learning_archive/` (只读引用).
冷备: `../rubric_learning_snapshot_20260715_194707.tar.gz`.

---

## 架构

```
Phase A: ROI Detector (MLLM fresh call, 1 次)
  Input: src, tgt, instruction
  Output: [{label, hypothesis, dp_category, bbox_1000}, ...]

Phase B: cv2 Measurer (Python, 无 LLM)
  Input: ROI list + 原图
  Output: 每 ROI 的 src/tgt crop + SSIM/color_dist/ORB 数字

Phase C: Per-ROI Judge (MLLM fresh call, 每 ROI 1 次)
  Input: src crop + tgt crop + hypothesis + cv2 数字 + DP mini-SOP (~30 行)
  Output: {verdict: violation|authorized|no_change, certainty, reasoning}

Phase D: Aggregator (Agent 纯文本)
  Input: per-ROI verdicts
  Output: DP scores → min-of-DP → verdict → severity
```

**核心原则**:
- **Agent 纯文本工作** (决策 + 汇总 + 编排), 不看图不做视觉判断
- **MLLM 视觉工作** (fresh stateless 调用, 每次任务窄)
- **cv2 客观测量** (数字作辅助, 不做决策)
- **Tool 化** — 每个能力独立模块, 可单测可替换

---

## 目录结构

```
rubric_learning_v5/
├── sop/                            SOP 文档 (分层, 每个 ~30 行)
│   ├── orchestrator.md             Agent 主流程 SOP
│   ├── roi_detector.md             Phase A MLLM prompt
│   ├── dp1_execution_mini.md       判 target 变化 (指令执行)
│   ├── dp3_scope_mini.md           判 scope 违反 (指令范围外改动)
│   ├── dp4_preserve_mini.md        判 preserve 违反 (未提及区变化)
│   ├── dp7_world_knowledge_mini.md 判世界知识合理性
│   ├── dp8_stylize_mini.md         判 stylize scope
│   └── ...
│
├── tools/                          独立能力模块
│   ├── mllm_roi_detect.py          Phase A wrapper
│   ├── mllm_crop_judge.py          Phase C wrapper
│   ├── cv2_crop.py                 bbox_1000 → pixel crop
│   ├── cv2_measure.py              SSIM / color_dist / ORB
│   ├── image_utils.py              Read / 归一化 / bbox 转换
│   ├── stylize_detect.py           HSV sat + Laplacian variance
│   ├── schema_validator_legacy_v4.py   老 validator (待重构)
│   └── detect_reversed_pair.py     数据集清洗 (v4 遗产, 直接可用)
│
├── validators/                     结构校验器 (给 call_mllm_refine 用)
│   ├── roi_validator.py            Phase A 输出格式校验
│   ├── crop_judge_validator.py     Phase C 输出格式校验
│   └── final_verdict_validator.py  Phase D 输出格式校验
│
├── orchestrator/                   Agent Python 主流程
│   ├── judge_uid.py                单条 UID Phase A→D 编排
│   ├── aggregator.py               per-ROI verdicts → DP scores
│   └── append.py                   输出 JSONL append
│
├── scripts/                        运行入口
│   ├── run_smoke5b.py              5 条 smoke 验证
│   ├── run_wrong18.py              wrong18 复跑对比
│   └── run_test264.py              test 264 全量
│
├── rounds/                         v5 输出
│   └── round3/                     v5 判决结果
│
└── snapshots/                      v5.x fork 快照
```

---

## 坐标系统规约 (所有 MLLM 调用统一)

**格式**: `bbox = [x_min, y_min, x_max, y_max]`, 4 个**整数**.

**归一化范围**: `[0, 1000]` (不是 0-1 小数, 不是 pixel 绝对值).

**约束**:
- 图像左上角 = (0, 0), 右下角 = (1000, 1000)
- 不论原图 pixel 尺寸多少, 统一映射到 1000×1000
- `0 ≤ x_min < x_max ≤ 1000`
- `0 ≤ y_min < y_max ≤ 1000`
- bbox 最小 20×20 (2% 图像面积)

**Agent 后处理** (bbox_1000 → pixel):
```python
def bbox_1000_to_pixel(bbox_1000, image_w, image_h):
    return [
        int(bbox_1000[0] / 1000 * image_w),
        int(bbox_1000[1] / 1000 * image_h),
        int(bbox_1000[2] / 1000 * image_w),
        int(bbox_1000[3] / 1000 * image_h),
    ]
```

---

## 开发状态

- ✅ Piece 1: 项目骨架 (归档 + 冷备 + v5 目录 + README)
- ⏳ Piece 2: Tool 层 (cv2_crop / cv2_measure / mllm_roi_detect / mllm_crop_judge)
- ⏳ Piece 3: ROI Detector SOP + validator + 5 条 smoke recall 验证
- ⏳ Piece 4: 3 个高频 mini-SOP + Judge tool
- ⏳ Piece 5: Orchestrator + smoke5b 全流程走通
- ⏳ Piece 6: 补齐 mini-SOP + wrong18 复跑
- ⏳ Piece 7: test 264 复跑

---

## 复用自 v4 archive 的资产

**只读引用** (不复制):
- `../rubric_learning_archive/rounds/round2/annotations_updated.json` — 20 flip 后的最新 gt
- `../rubric_learning_archive/rounds/round2/user_decisions/` — 4 次 audit 决策 (56 条)
- `../rubric_learning_archive/rounds/round2/blinded_input_*.jsonl` — smoke/wrong18/test264 blinded input
- `../rubric_learning_archive/snapshots/v4_10/RULES_V4/*.md` — anchor examples (拆进对应 mini-SOP)
- `../rubric_learning_archive/JOURNEY_45_TO_100.md` — 完整迭代历史

**已拷贝** (作为起点/独立工具):
- `tools/detect_reversed_pair.py` — 数据集反转对检测 (v4 遗产, 独立可用)
- `tools/schema_validator_legacy_v4.py` — 老 validator (Piece 2 会重构拆分)

---

## v5 目标

- **test 264 agreement ≥ 70%** (v4.10 是 51.4%, 加 annotations_updated 后 v4.10 train96 74.4%)
- **strong_pass tier precision ≥ 90%** (可用于大规模过滤)
- **severe_fail tier precision ≥ 85%** (可用于自动 reject)
- SOP 文档总量 **减少 80%** (v4.10 2500 行 → v5 500 行)
- MLLM 单次调用 prompt token **减少 80%** (100 行 SOP → 30 行 mini-SOP)
