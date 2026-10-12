# 5 大系统性问题汇总（2026-07-19，逐 op 分析完 train96 后）

**当前 baseline**: 61/92 = 66.3%（GT 修正 14 个 case pass→fail 后）

## 问题清单（按预期收益排序）

### 问题 2: DP4_preserve 缺"物理必然副作用豁免"【P0，收益最大】

**症状**: 加物件覆盖、移物件暴露、编辑边界融合都被判 violation。
**触发案例**（估算 8-10 个 FN 都受影响）:
- gie_076ca8cb（蝴蝶翅膀盖手臂/向日葵）
- gie_c01e3ad7（移手后台面清晰）
- gie_7294cbb（换手周围背景重构）
- gie_a38cfe24（加小孩后邻近人腾挪+水族箱重绘）
- gie_b640deb5（移人群后店铺暴露）← 极端
- gie_da22555b（移剪影后背景+watermark消失）← 极端
- gie_95ac76a0（改风格连带邻近舞者）
- pico_ecf5c44b（加钻但手指皮肤重绘）← 部分

**修法**: `sop/dp4_preserve_mini.md` 加"物理必然副作用豁免"节：
```
对于 add/remove/replace/style-change 类指令：
1) 目标物件的物理footprint（覆盖/遮挡/暴露/边界融合）→ authorized
2) 只是渲染质量微差、非语义 → no_change 或 authorized/plausible
3) 主动重绘不相关物件 → 保留 violation
```

**预期收益**: **+8-10 case**（大幅减少 FN）

---

### 问题 1: MLLM Judge 幻觉 zoom-in / 构图变化 【P0】

**症状**: DP6_spatial 反复报"主体尺度 15-25%变化"，肉眼看不出。
**根源**: Judge prompt 里**没传 bbox_1000 / 原图尺寸**（`mllm_crop_judge.py` line 88-104）。Judge 只看到孤立 crop patch 没有绝对参照。
**触发案例**:
- pico_79b6f76a（drummer subtle smile → zoom in 15-25% 幻觉）
- gie_f6553fe（主体缩小 15-25% 幻觉）
- gie_459191c（构图变紧 15-25% 幻觉，实际只是角度变了）
- pico_61a8ec4（Funko-Pop 头大身矮是风格特征，非 zoom-in）
- pico_a9fbec（主体放大 20-30%）

**修法**:
1. `tools/mllm_crop_judge.py::judge_crop()` 加 `bbox_1000` + `image_wh` 参数
2. Judge prompt 加：
```
ROI bbox in normalized (0-1000) coords: {bbox_1000}
Source image WxH: {W}x{H}, aspect ratio: {W:H}
Note: You see cropped patches with 30% padding around the ROI.
Do NOT estimate absolute scale/composition changes from these crops.
For scale/composition judgments, be conservative: if unsure, output
unverifiable rather than violation.
```
3. `sop/dp6_spatial_mini.md` 加"unverifiable 优先"提示

**预期收益**: **+3-5 case**

---

### 问题 3: sub-ROI dimension 强制拆分 【P1】

**症状**: face_edit / body_edit 里眼睛/嘴/皮肤 sub-ROI 加 [pose]/[style]/[content] 标签后 Judge 只看单维度，忽略跨维度综合信号。
**触发案例**:
- pico_79b6f76a（mouth [pose] 看不到表情）
- pico_b262（cookie tray [structure] vs [content] 分开却对同一变化各判一次）

**修法**: `tools/mpf_classifier.py` prompt 分层：
- **不细分维度的 op**（简单 op：clothing_edit / accessory_edit / hair_edit 部分）：sub-ROI **不加 dimension 标签**
- **需要细分维度的 op**（face_edit / stylize_preserve_id）：保留 dimension，但 Judge prompt 里加"dimension 是重点关注，不排他"

**预期收益**: **+1-2 case**

---

### 问题 4: DP3_scope 与 DP4_preserve 混淆【P1 半修】

**症状**: 非目标人物变化被 Detector 放进 DP4_preserve（应该 DP3_scope）。
**已修**: SOP 加了 abstract-transform ops 规则（identity_swap / age_gender）
**待修范围**:
- accessory_edit（pico_9f, gie_a094）
- multi_person_edit
- stylize_symbolic

**修法**: `sop/roi_detector.md` 属性保持原则节扩展 op 覆盖面

**预期收益**: **+1-2 case**

---

### 问题 5: Detector 漏检真违规 【P2 暂缓】

**症状**: pipeline 判 fail 是对的，但 ROI 没覆盖真正违规位置（TP 但理由错）。
**触发案例**:
- gie_4b（铠甲颜色/锈迹/胸甲漏检）
- gie_a6037d2（背景物件消失漏检）
- pico_d96b2a（空间语义"靠近"漏检）
- gie_452001bc（男人属性执行漏检）← 这是 FP 变 TP 的机会
- pico_344515（风格转换没做到漏检）

**修法**: Detector SOP 加更细粒度失败模式检查——**长期任务**，需要更多工程。

**预期收益**: **+2-3 case**（改 FP → TP，改 tier 但不改 binary 太多）

---

## 修复优先级建议

1. **问题 2**（DP4 物理副作用豁免）—— 最大收益，只改 mini-SOP 文件
2. **问题 1**（Judge crop context 幻觉）—— 改 judge_crop() 接口 + prompt
3. **问题 3**（sub-ROI dimension 拆分）—— 改 Classifier prompt
4. **问题 4**（DP3/DP4 混淆扩展）—— 改 Detector SOP
5. **问题 5**（Detector 漏检真违规）—— 暂缓

## 预期综合收益

- 保守: **+12 case** → 73/92 = 79.3%
- 乐观: **+18 case** → 79/92 = 85.9%

（v4.10 baseline 是 70.7%，超过就算真进步）

## 落盘策略

一次全部修 P0 + P1 → 跑一次 train96 fresh rerun 看真实数字（约 4-5h）。
