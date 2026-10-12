# 29 组工具预检报告（阶段 0）

**日期**：2026-09-13  
**状态**：已完成；只记录工具证据，不产生新架构分数  
**输入**：`rubric_learning_v7/data/candidate_groups_all.jsonl`  
**输出原则**：工具状态和旧 DP verdict 都是 evidence；不写入新架构 `score`、`severity`、`confidence` 或 H/E/P。

## 1. 路由规则

本轮按 instruction 明确触发来路由工具：

- `composition_scale`、SIFT `zoom_registration`、YuNet `zoom`：只用于明确写出 `Zoom in`、放大、镜头靠近或裁切造成的整体构图变化的 3 组：`pico_74725_attemptB_v0`、`pico_76403_attemptA_v0`、`pico_70304_attemptA_v0`。
- SIFT `similarity_registration`、YuNet `similarity`：只用于明确要求头部倾斜或旋转的 3 组：`pico_sft_232482_v0`、`pico_sft_237277_v0`、`pico_sft_245385_v0`。旋转参数只说明几何模型支持，不说明任务授权。
- 其余 23 组不运行缩放或旋转配准；“prominent”“composition”“head-and-shoulders”等词本身不构成 zoom 触发。
- 每个 group 的 DP13 事实均读取 source/candidate 解码尺寸；尺寸差异是文件规格 evidence，不自动成为质量分。

## 2. 总体覆盖

29 个 source/instruction 组、290 张候选图全部可读。所有 source 为 `1024×1024`；候选中共有 36 张与 source 尺寸不同，主要为 `1254×1254`，另有一组出现 `1287×1222`。这只是规格事实。

本轮实际执行 150 个确定性工具任务：3 组 × 10 张 ×（构图 + SIFT zoom + YuNet zoom）和 3 组 × 10 张 ×（SIFT similarity + YuNet similarity）。

## 3. 29 组路由与状态汇总

| group | 候选数 | 构图工具 | YuNet | SIFT zoom | SIFT similarity | DP13 可读性 |
|---|---:|---|---|---|---|---|
| `pico_sft_229964_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（5 张尺寸不同） |
| `pico_sft_72705_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_237014_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_231245_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_236537_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_232482_v0` | 10 | 未运行 | yunet_similarity={'estimated': 10} | 未运行 | estimated=10 | yes（2 张尺寸不同） |
| `pico_sft_232252_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_233472_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_sft_19301_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（3 张尺寸不同） |
| `pico_sft_77682_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（0 张尺寸不同） |
| `pico_sft_237480_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（3 张尺寸不同） |
| `pico_sft_237277_v0` | 10 | 未运行 | yunet_similarity={'unavailable': 10} | 未运行 | estimated=10 | yes（1 张尺寸不同） |
| `pico_sft_245385_v0` | 10 | 未运行 | yunet_similarity={'estimated': 6, 'unavailable': 4} | 未运行 | estimated=10 | yes（2 张尺寸不同） |
| `pico_sft_206205_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_pref_47760_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（2 张尺寸不同） |
| `pico_pref_49863_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_18873_attemptA_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_74725_attemptB_v0` | 10 | estimated=10 | yunet_zoom={'unavailable': 10} | estimated=10 | 未运行 | yes（0 张尺寸不同） |
| `pico_38863_attemptB_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（3 张尺寸不同） |
| `pico_74725_attemptB_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_76403_attemptA_v0` | 10 | estimated=10 | yunet_zoom={'estimated': 10} | estimated=10 | 未运行 | yes（0 张尺寸不同） |
| `pico_18873_attemptA_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_38863_attemptB_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（0 张尺寸不同） |
| `pico_5376_attemptA_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（0 张尺寸不同） |
| `pico_5376_attemptA_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_70304_attemptA_v0` | 10 | estimated=10 | yunet_zoom={'estimated': 10} | unavailable=2, estimated=8 | 未运行 | yes（0 张尺寸不同） |
| `pico_30383_attemptB_v0` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_76403_attemptA_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |
| `pico_70304_attemptA_v0_turn0-1` | 10 | 未运行 | 未运行 | 未运行 | 未运行 | yes（1 张尺寸不同） |

状态解释：`estimated` 是工具给出的几何假设；`unavailable` 是证据不足或模型未检出；`needs_subject_binding` 表示检测到多个主体，必须人工绑定；这些状态均不等于 pass/fail。

## 3.1 用户复核后的 zoom 证据规则

用户已复核三个代表 contact sheet，并确认：对明确 zoom/crop 指令，原坐标的 50% 叠图、差异热力图、明暗变化、色彩变化、Canny 黑底和 Canny 叠原图都不能用于局部保持或编辑质量判断；这些图的整体错位主要反映合法 zoom。该类判断只看人工确认的 `aligned_sift_zoom`、`aligned_yunet_zoom`，以及明确允许旋转时的 `aligned_*_similarity`。`composition_scale` 只保留为人物占画布比例的几何事实。

本次复核的 contact sheet 为：

- `/tmp/v7_tool_exploration_20260913/pico_sft_231245_v0_gen1_contact.jpg`
- `/tmp/v7_tool_exploration_20260913/pico_76403_attemptA_v0_gen2_contact.jpg`
- `/tmp/v7_tool_exploration_20260913/pico_70304_attemptA_v0_gen5_contact.jpg`

该规则扩展到所有 instruction 中表达整体放大、镜头靠近、close-up、crop 或 reframe 的任务，
而不只适用于上述三个 group。原坐标六图可以留在工具验证包中，但不得作为这些任务的局部
source-target 比较输入；没有 aligned 支持时保持 `unavailable`/`needs_review`。

## 4. 触发 zoom 的三组详细结果

### 4.1 `pico_74725_attemptB_v0`（zoom in further / tight crop）

构图工具每张均为单源脸框与单目标脸框，状态 `estimated/pending`；宽高比例约 `0.82–1.16`，面积比例约 `0.58–1.34`。SIFT zoom 10/10 为 `estimated`，尺度约 `0.97–1.13`，内点中位残差约 `1.46–2.75 px`。YuNet zoom 10/10 为 `unavailable/face_not_detected`，因此不能依赖 YuNet 补充。

结论：该组适合用构图框和 SIFT zoom 作为候选区域 evidence；不应把构图比例直接转成“放大合格”。

### 4.2 `pico_76403_attemptA_v0`（Zoom in on her face）

构图工具 10/10 `estimated`，但 source 每次有 2 个脸框、target 有 1–5 个脸框，均为 `needs_subject_binding`；临时主框的宽高比例约 `1.70–1.93`，面积比例约 `2.91–3.73`。SIFT zoom 10/10 `estimated`，尺度约 `1.74–1.93`。YuNet zoom 10/10 `estimated`，尺度约 `1.73–1.89`，但中位残差约 `2.5–6.3 px`，仍需人工检查五点是否绑定到同一人物。

结论：SIFT 与 YuNet 对整体放大有一致支持；构图检测框存在多主体/误检风险，不能单独作为对象绑定结论。

### 4.3 `pico_70304_attemptA_v0`（Zoom in on upper body and face）

构图工具 10/10 `estimated`，source 每次有 2 个检测框、target 有 1–9 个检测框，均为 `needs_subject_binding`；临时主框宽高比例约 `1.53–3.15`（gen5 为明显离群），面积比例约 `2.34–13.35`。SIFT zoom 8/10 `estimated`，2/10 `unavailable/no_supported_model`；成功尺度约 `1.66–2.12`。YuNet zoom 10/10 `estimated`，尺度约 `1.66–2.11`，但残差约 `1.84–9.68 px`。

结论：YuNet 在该复合任务上比 SIFT 覆盖更完整；构图框数量和 gen5 离群值说明必须保留主体绑定复核，不能使用最大框自动判定。

## 5. 旋转/倾斜三组详细结果

| group | instruction | SIFT similarity | YuNet similarity | 解释 |
|---|---|---|---|---|
| `pico_sft_232482_v0` | 头部倾斜 | estimated=10/10, scale 1.00–1.22, rot -0.13°–0.00° | estimated=10/10, scale 0.97–1.28, rot -9.86°–10.64° | similarity 只为辅助几何 evidence；不转成授权或质量分 |
| `pico_sft_237277_v0` | 头部旋转 | estimated=10/10, scale 1.00–1.23, rot -0.37°–0.10° | estimated=0/10 | similarity 只为辅助几何 evidence；不转成授权或质量分 |
| `pico_sft_245385_v0` | 头部倾斜 | estimated=10/10, scale 0.99–1.28, rot -1.00°–1.99° | estimated=6/10, scale 0.99–1.42, rot -7.65°–-0.37° | similarity 只为辅助几何 evidence；不转成授权或质量分 |

SIFT 在三组共 30/30 给出几何假设；YuNet 在 `232482` 为 10/10 estimated，在 `237277` 为 0/10（目标脸未检出），在 `245385` 为 6/10 estimated、4/10 unavailable。这个差异说明 YuNet 是补充证据路径，不是必经硬门。

## 6. 对新架构的直接结论

1. 本轮不能给 29 组“新架构质量分”。可以给的是每个候选的客观 evidence：文件尺寸、检测框、尺度比例、配准尺度/旋转、内点与残差、工具状态。
2. 旧 DP 的 classifier、ROI、judge、validator 若运行，其 verdict 也只作为 evidence，必须带原始 DP、ROI、调用状态和理由；不能把旧 DP 聚合分数搬到 DP5/DP4/DP6/DP9/DP13。
3. 预检暴露的最关键边界是“工具估计成功 ≠ 对象已绑定”：`76403`、`70304` 的多检测框必须在人工 A 轮确认目标人物；`composition_scale` 的最大框不能自动当作目标。
4. `zoom` 任务的局部主证据是 `aligned_sift_zoom`/`aligned_yunet_zoom`；`composition_scale` 只提供画面占比事实；原坐标六种共享图不参与该局部判断，similarity 只在明确头部倾斜/旋转时使用其对齐叠图作辅助。
5. 推荐下一步：非 zoom 组才生成六种原坐标共享证据；zoom 组生成 aligned zoom（明确授权旋转时再生成 aligned similarity），并把本报告中标为 `needs_subject_binding`、`unavailable` 或离群的候选优先交给人工；人工只填新检查项的 `pass/fail/unknown/needs_review` 与理由，不填分数。

## 7. 可复核数据

阶段 0 的逐候选精简结果保存在本轮临时文件 `/tmp/v7_stage0_precheck.json`，包含每个工具的 status、reason_code、review_status 和几何支持摘要；没有写入数据集或配置。
