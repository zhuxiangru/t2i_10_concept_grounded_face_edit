# 07/03、07/04 辅助工具提及统计

扫描 105 个执行结果文件，读取文件大小合计 104.87 GB（十进制）。包含正式 JSONL、候选 checkpoint、resume、历史备份与临时输出；排除 pending 工作队列。逐行读取，不改写执行结果。

只统计模型输出，不统计提示词、文件路径、工具清单或出题文本。按样本 UID、目标图路径、输出内容去重；跨 03/04 的完全相同输出只算一次。历史评分不同版本保留，所以分母是去重后的评估版本，不是唯一图片数量。逐题统计还包含题目序号。

“候选评分版本”取候选 results 中最终保存的 visual_observation、reasoning 等字段；“审查回复”取 review_answers 的模型回复。工具名称与明确别名均匹配。同一单位提及多次只计一次；一个单位可提及多种工具。泛称 heatmap、auxiliary views 等无法唯一归属的名称不强行分配。

文件逐个按开始读取时的大小扫描；若有任务正在写文件，此报告是扫描期间的快照，并非所有进程的共同冻结时点。解析失败的行单独记录，通常为中断或正在写入的尾行。

去重后：40,170 个候选评分版本，1,049,374 条逐题评分，117,861 条审查回复。

| 工具 | 候选评分提及率 | 逐题评分提及率 | 审查回复提及率 |
|---|---:|---:|---:|
| 色度变化图 `chroma_change` | 39,872/40,170 (99.26%) | 207,414/1,049,374 (19.77%) | 100,373/117,861 (85.16%) |
| 亮度变化图 `overlay_brightness` | 39,182/40,170 (97.54%) | 193,280/1,049,374 (18.42%) | 78,938/117,861 (66.98%) |
| 边缘叠加图 `canny_overlay` | 12,080/40,170 (30.07%) | 21,033/1,049,374 (2.00%) | 4,335/117,861 (3.68%) |
| 差异热图 `diff_heatmap` | 5,332/40,170 (13.27%) | 8,332/1,049,374 (0.79%) | 1,616/117,861 (1.37%) |
| 源图/目标图混合图 `overlay_color` | 4,117/40,170 (10.25%) | 5,406/1,049,374 (0.52%) | 4,730/117,861 (4.01%) |
| 黑底边缘图 `canny_black` | 2,459/40,170 (6.12%) | 3,304/1,049,374 (0.31%) | 273/117,861 (0.23%) |

## 如何解释“有用”

这是模型引用证据的频率，不是工具带来的准确率提升。现有提示词针对肤色、颜色、亮度、光照明确要求检查 chroma_change 与 overlay_brightness；这会显著抬高它们的提及率。没有关闭工具的对照实验，不能由此认定哪种工具提高准确率最多，也不能仅因低频就删除工具。

记录中的代表性反馈（以下是具体案例，不是对所有使用情形的自动有效性标注）：

- 色度/亮度图：用于定位颜色、明暗变化；也有记录指出，身体移动导致背景大面积差异，无法据此隔离皮肤变化。
- 边缘叠加图：用红/青轮廓位移确认头部转动、手部移动及轮廓是否保留。
- 混合图：可辅助对齐比较，但审查明确纠正过把混合产生的双影当作目标图重影的错误。
- 差异热图：帮助定位变化区域；审查指出差异热图本身不足以证明边缘光晕或光照缺陷。
- 黑底边缘图：可辅助确认轮廓位移或细小饰物边缘；红/青分离不等于目标图存在双边缘。

提示词影响的实际证据：在 `img_action_upzQQF_5sB8_segment_0_frame_0_v0` 的答案审查中，模型明确指出："The answer discusses overlay_brightness and the original images, but it omits the required chroma_change assessment ..."。这说明高提及率不只是模型自由选择的结果，还包括审查对必检项的要求。

## 具体记录摘录

### 色度变化图

- UID：`img_action_ECVbneHmgag_segment_41_frame_0_v0`；题目：17；分数：8。
  > Chroma-change and brightness views are dominated by the large displaced background around the moved body, so they cannot isolate skin; the originals show no meaningful skin hue shift.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_fSItOK3a5zk_segment_6_frame_2_v0`；题目：1；分数：9。
  > The chroma/diff views highlight the gun-hand area, confirming that this region changed.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_pFrhgMzYjeU_segment_44_frame_0_v0`；题目：9；分数：4。
  > The chroma-change view shows the strongest magnitude signal around the eyes, though that palette indicates magnitude rather than hue or lighting direction; the brightness overlay confirms a strong local lightness increase at the eyes and immediate skin.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

### 亮度变化图

- UID：`img_action_ECVbneHmgag_segment_41_frame_0_v0`；题目：17；分数：8。
  > Chroma-change and brightness views are dominated by the large displaced background around the moved body, so they cannot isolate skin; the originals show no meaningful skin hue shift.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_pFrhgMzYjeU_segment_44_frame_0_v0`；题目：9；分数：4。
  > The chroma-change view shows the strongest magnitude signal around the eyes, though that palette indicates magnitude rather than hue or lighting direction; the brightness overlay confirms a strong local lightness increase at the eyes and immediate skin.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_pFrhgMzYjeU_segment_44_frame_0_v0`；题目：13；分数：7。
  > The brightness overlay shows a warm local rise over the eyes and periocular skin, and the originals confirm some lightening of the skin immediately around and below the eyes.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

### 边缘叠加图

- UID：`img_action_R1CCclQJn7Q_segment_25_frame_0_v0`；题目：1；分数：10。
  > The canny overlay supports a real relocation of the hand outline rather than a duplicate.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_g2TYNGFFQ3I_segment_26_frame_0_v0`；题目：1；分数：8。
  > The canny overlay confirms the face/mouth/jaw edges moved (red vs cyan offsets) while surrounding edges stay white.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_aSkAROiSLXI_segment_12_frame_0_v0`；题目：13；分数：7。
  > Edge overlays show non-coincident (red vs cyan) contours along the brows and mouth, confirming a real facial-configuration change beyond a uniform shift.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

### 差异热图

- UID：`img_action_sLvby8O5xEk_segment_30_frame_10_v0`；题目：1；分数：9。
  > The chroma-change and diff-heatmap views light up only over this object/hand area, confirming that the object's presented face is what changed.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_paEc-Yv8t0g_segment_5_frame_0_v0`；题目：15；分数：7。
  > However, in the target's top-right corner there is a new small glowing orange light/lamplight that is not present (or not lit) in the source; the diff heatmap and edge views (cyan-only arc at top right) confirm this target-only element.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_kdf5tyUHnvE_segment_4_frame_4_v0`；题目：20；分数：9。
  > The diff_heatmap is essentially dark outside the moved head/veil region, supporting that the background and clothing brightness are close to the source.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

### 源图/目标图混合图

- UID：`img_action_omkSttqbEhA_segment_24_frame_0_v0`；题目：21；分数：9。
  > Target (original, not the blend view): the same bowl is held at chest height with a single continuous glass rim and body outline; the loose film flap above the upper-left rim and the supporting fingers at the lower-left are separate, legitimate features, not second copies of the rim.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_omkSttqbEhA_segment_24_frame_0_v0`；题目：24；分数：9。
  > The earlier 'impossible overlap' was read from the blended view and is not supported by the target original.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_xU18ic1Y1BQ_segment_16_frame_0_v0`；题目：1；分数：9。
  > The canny overlays confirm the rotation by showing offset (red vs cyan) edges across the nose, mouth, jaw and around the near ear, and the blend view shows the face displaced toward the left relative to the source.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

### 黑底边缘图

- UID：`img_action_LqAzpJthtIY_segment_2_frame_0_v0`；题目：1；分数：8。
  > The canny_overlay/canny_black views show red (source) and cyan (target) head outlines offset in opposite directions on the left and right of the hair and face, confirming the rotation.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_IF_kl-KmFYo_segment_2_frame_0_v0`；题目：17；分数：9。
  > The canny_black and canny_overlay views show a small circular red/cyan outline at exactly this lobe location on both sides, confirming the hoop is present and essentially coincident.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

- UID：`img_action_jOy_9x9UTQk_segment_11_frame_0_v0`；题目：2；分数：4.5。
  > The canny overlay/edges-on-black views corroborate displaced, doubled contours across the lower face and jaw, and the blended view shows a ghosted mouth/chin silhouette.
  文件：`outputs/03_judge_and_select_best/imgedit/imgedit/action/hc_labeled.jsonl`

## 仅按精确工具标识符匹配（敏感性检查）

| 工具 | 候选评分提及率 | 逐题评分提及率 | 审查回复提及率 |
|---|---:|---:|---:|
| chroma_change | 31.61% | 4.53% | 17.36% |
| overlay_brightness | 34.16% | 4.97% | 20.30% |
| canny_overlay | 3.58% | 0.21% | 0.11% |
| diff_heatmap | 2.64% | 0.18% | 0.15% |
| overlay_color | 0.75% | 0.03% | 0.12% |
| canny_black | 4.69% | 0.25% | 0.18% |

## 03/04 所在文件分组

同一输出可能同时存于 03 和 04，所以以下两组不是互斥的“新增调用”，不能相加。

| 工具 | 03 候选评分 | 04 候选评分 |
|---|---:|---:|
| chroma_change | 31,033/31,265 (99.26%) | 16,431/16,551 (99.27%) |
| overlay_brightness | 30,518/31,265 (97.61%) | 16,125/16,551 (97.43%) |
| canny_overlay | 9,865/31,265 (31.55%) | 5,274/16,551 (31.87%) |
| diff_heatmap | 4,369/31,265 (13.97%) | 2,655/16,551 (16.04%) |
| overlay_color | 3,416/31,265 (10.93%) | 1,670/16,551 (10.09%) |
| canny_black | 2,002/31,265 (6.40%) | 1,226/16,551 (7.41%) |

完整分组计数见 frequencies.csv；文件清单、跳过的坏行数和别名字典见 statistics.json；更多原文见 examples.json。
无效 JSON 行合计：0。
