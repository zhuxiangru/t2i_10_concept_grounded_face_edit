# 新 DP 检查项的工具探索矩阵

**日期**：2026-09-13  
**阶段**：工具探索；不冻结 workflow，不产生新 DP 质量分。  
**相关报告**：[29 组阶段 0 预检](TOOL_COVERAGE_REPORT_20260913.md)、[真实工具验证与成本盘点](TOOL_VALIDATION_AND_ANNOTATION_COST_20260913.md)。

## 1. 当前要解决的问题

现在不先写固定串联流程，而是逐条问：一条具体检查项需要什么事实？哪个工具能提供事实？它在什么样本上有效？失败时能否明确返回 `unavailable`、`error` 或 `needs_review`？只有这些问题稳定后，才讨论如何把工具编排成 workflow。

新 DP 暂不打分。旧 DP 的 ROI、classifier、judge、validator 输出也只保留为 evidence，不能把旧 DP 聚合分数搬到 DP5、DP4、DP6、DP9 或 DP13。

## 2. 按“能观察到什么”组织工具

| 观察目标 | 工具 | 当前输出 | 已知效果 | 当前边界 |
|---|---|---|---|---|
| 文件是否可读、像素尺寸、宽高比 | `image_utils`、候选组 validator、PIL/OpenCV | 路径、解码状态、`width×height` | 29 组 290 张候选全部可读；当前 manifest 的 source 均为 1024×1024 | 只能证明规格事实，不能判断编辑质量 |
| 人物/人脸在画布中的相对大小 | `composition_scale` | 人脸/人体框、归一化宽高/面积、中心变化、检测支持字段 | 明确 zoom 的 `74725` 组 10/10 单框；`76403`、`70304` 都能测量但多检测框 | 最大框只是临时主框；多主体、帽子、遮挡、场景重绘必须人工绑定 |
| 源图局部与候选的统一缩放+平移对应 | `zoom_registration`（SIFT+受限 RANSAC） | 变换、源区域、有效重合、多内点和残差 | `76403` 10/10；`74725` 10/10；`70304` 8/10；适合明确 zoom/crop | 纹理不足或编辑覆盖特征时会 `unavailable`；局部内点不代表全图保护区都服从该变换 |
| 头部轻微旋转/倾斜的辅助几何对应 | `similarity_registration`（SIFT+RANSAC） | 允许旋转的尺度、角度、内点和残差 | 三个明确头部旋转/倾斜组共 30/30 得到假设 | 旋转只描述模型适配，不能证明任务授权，也不能直接转质量分；同一局部可能被编辑改变 |
| 面部五点对应（局部 zoom 或 similarity） | `face_landmark_registration`（YuNet） | 人脸框、五点、变换、每点残差、检测数 | `76403`、`70304` zoom 各 10/10；在小脸/遮挡组有 `face_not_detected` | 只解释检测到的人脸局部；多脸仍需绑定；残差是证据强度，不是分数 |
| 统一尺寸网格下的像素差异 | `blend_50` | 原图/候选 50% 叠图 | 非 zoom 任务可定位变化区域 | 明确 zoom/crop 时整幅错位是预期结果，不能用于该任务的局部保持或编辑判断 |
| 变化集中在哪里 | `difference_heatmap` | 每像素 RGB 差异的 HOT 图 | 非 zoom 任务可看大范围变化和背景扩散 | zoom/crop 时热区主要反映位移；不能用于该任务的局部判断 |
| 变亮/变暗方向 | `lightness_change` | Lab-L 有符号变化图 | 非 zoom 任务可辅助检查光照/肤色观察 | 未配准 zoom 会混入位置变化；不能用于 zoom 局部保持判断 |
| 色度变化幅度 | `chroma_change` | Lab a/b 变化幅度图 | 非 zoom 任务可显示色彩变化区域 | zoom/crop 时色差混入错位；不编码黄/红/蓝方向，也不能单独证明肤色偏色 |
| 边缘是否重合 | `canny_black`、`canny_overlay` | 源边缘红、候选边缘青、共同边缘白 | 非 zoom 任务可检查背景线条稳定性 | zoom/crop 时红/青分离主要来自合法位移；不能用于该任务的局部保持判断 |
| 用已确认变换查看局部重合 | `aligned_blend_50` | 目标画布上的配准 50% 叠图，有效重合区外保留候选 | `76403`、`70304` 的代表样本能把面部/衣物对应拉回同一位置 | 只接受对应图片、尺寸和模型匹配的 `estimated` 结果；不估计变换、不修复缺陷 |
| 结构/颜色客观信号 | `cv2_measure`、`similarity_metrics` | SSIM、RGB color distance、ORB match；可选 LPIPS | 适合作为“疑似变化”提示；已验证样本可运行 SSIM/ORB | 原始网格会把 zoom/crop 当作差异；阈值不能直接变成 pass/fail；LPIPS 当前未启用 |
| 图像风格提示 | `stylize_detect` | HSV 饱和度、Laplacian 方差、`is_stylized` | 可提示级联人脸检测可能不稳；代表性 scene-edit 样本触发 low-detail | 只是路由提示，不能证明图片是风格化，也不判断质量 |
| ROI 坐标和局部裁剪 | `cv2_crop`、`image_utils` | bbox 转换、带 padding 的 source/target crop | 适合把证据聚焦到一个检查项 | bbox 来自哪个对象仍需对象绑定；裁剪本身不产生语义结论 |
| ROI/检查项语义判断 | `mllm_roi_detect`、`mpf_classifier`、`mllm_crop_judge`、旧 DP judge | ROI、M/P/F、旧 verdict、文字观察和理由 | 理论上可以把“是否发生、是否授权、是否看不清”写成 evidence | 依赖 MLLM endpoint；2026-09-14 Astra 单调用返回 503（当前 key 分组无可用渠道）；在服务恢复或更换正确 channel 前，只能保留 executor error，不能运行批量或生成语义结论 |
| 指令解析与 expectation 辅助 | `instruction_scope_parser`、`roi_success_criteria` | 指令范围、局部成功条件 | 可用于将自然语言要求整理为待检查事实 | 同样依赖 MLLM；输出不能未经人工确认写入冻结清单 |
| ROI 转移、场景关系复核 | `roi_relocate`、`spatial_geometry_verifier` | 目标 ROI 位置、Canny/热力图辅助复核 | 可针对对象移动/场景替换提供证据路径 | 依赖 MLLM；空间证据必须排除“被编辑对象轮廓改变”造成的假位移 |
| 输出 schema 和路径完整性 | `candidate_group_validator`、`crop_judge_validator`、其他 schema validator | 字段、枚举、路径和对齐错误 | 可防止工具错误被当作判断结果 | validator 只检查格式和一致性，不判断图像是否满足要求 |

## 3. 三个代表样本的实际观察

本轮生成了三个 contact sheet（路径在 `/tmp/v7_tool_exploration_20260913/`）：

- `pico_sft_231245_v0_gen1_contact.jpg`：普通微笑任务。原坐标叠图显示嘴部和眼周变化；热力图、明暗图、色彩图能定位变化，但不能区分“授权表情变化”和“肤色漂移”。
- `pico_76403_attemptA_v0_gen2_contact.jpg`：微笑+放大+帽子。原坐标叠图几乎整幅错位；SIFT/YuNet 配准叠图把面部和帽子拉回相近位置，适合继续检查帽子接触、肤色和未授权面部属性。构图工具因多检测框仍需要绑定。
- `pico_70304_attemptA_v0_gen5_contact.jpg`：手臂+冬衣/帽子+场景替换+放大。原坐标差异主要来自大范围重绘；两种 zoom 配准能提供局部人脸对应，但构图检测的 gen5 临时框是离群值，不能自动使用。

三个样本的 `cv2_measure` 数值也说明原始指标不能直接评分：

| 样本 | full-image SSIM | color distance | ORB match ratio | 解释 |
|---|---:|---:|---:|---|
| `231245/gen1` | 0.859 | 0.032 | 0.412 | 微笑局部改变仍可能保持较高结构相似 |
| `76403/gen2` | 0.227 | 0.292 | 0.308 | zoom、帽子和滤镜共同导致全图差异，低 SSIM 不能说明保持失败 |
| `70304/gen5` | 0.444 | 0.173 | 0.240 | 场景/服装重绘与 zoom 混合，ORB 只能提示有少量对应 |

## 4. 目前最值得继续验证的工具问题

1. **对象绑定**：`76403` 和 `70304` 的构图检测有多个框；要验证的是人工能否用 `feature_support`、YuNet 五点和原图快速选中目标人物，而不是最大框是否“看起来合理”。
2. **弱匹配**：`70304` 的 SIFT 有 2 个不可用候选，YuNet 仍可给出局部假设；需要人工判断这种局部支持是否足够做某一条检查项的证据。
3. **几何与语义分离**：zoom 配准能说明“哪里可能是同一局部”，不能说明裁切是否按指令执行，也不能说明面部属性保持。
4. **差异图方向性**：明暗图可以辅助“变亮/变暗”，色彩图只能说明色度幅度；肤色偏黄仍要看原图/候选或额外方向性测量。
5. **旧 DP MLLM 工具**：需要换到可用的 engine 后，选 1–3 个候选测试 ROI、M/P/F 和旧 verdict 能否准确描述原子检查项；在服务不可用前不批量运行。
6. **不可用状态**：检查页面和记录结构是否能把 `unavailable`、`error`、`needs_review` 清楚地显示为 evidence 状态，不填任何数值质量分。

## 5. 暂定的探索顺序（可随样本调整，不是固定 workflow）

对每个边界案例，先从检查项需求反推证据，不从“有哪些工具”反推检查项：

1. 写清这一条检查项要观察的对象、属性、基准和允许变化。
2. 先跑便宜且无语义的事实工具：文件尺寸、检测框、必要时风格提示。
3. 如果 instruction 明确要求 zoom/crop，再试 `composition_scale` 和 zoom 配准；如果明确头部旋转/倾斜，再把 similarity 作为辅助。
4. 非 zoom 任务才把六种原坐标共享图送入比较；zoom/crop 任务跳过这些图的局部判断，直接使用人工确认的 aligned zoom（必要时使用授权的 aligned similarity）。
5. 由可用的旧 DP 工具/MLLM-VQA/人工对同一检查项给出状态和理由；工具失败保留失败状态。
6. 对照人工观察：工具是否找到正确对象、是否帮助定位、是否引入误导；只在这里修订检查项边界或执行方式。
7. 累积少量边界样本后，再决定是否把这条证据路径写入可复用 workflow。

这个顺序目前只是实验记录模板。对明确 zoom/crop 的局部判断，第 4 步的原坐标六图应跳过，直接使用人工确认的 aligned zoom；只有明确允许旋转时才使用 aligned similarity。它不定义新 DP 总分、H/E/P 阈值、候选排序或固定调用次数。

## 6. 当前结论

- 现有确定性工具已经足够开始少量 evidence 试点；它们能定位、对齐和描述变化，但不能替代原子检查项的语义判断。
- `zoom` 证据的主路径应继续使用构图占比 + zoom 对齐；`similarity` 只做明确旋转/倾斜任务的辅助。
- 旧 DP 的 MLLM 工具在架构上可以复用为执行器，但当前服务配置阻断了真实试跑；这属于执行器可用性问题，不能解释成检查项失败。
- 下一批不需要 350 条。优先人工核对三个 contact sheet 中的对应关系，以及 `76403`/`70304` 多框和弱匹配候选，然后再决定是否为 12 张首批候选生成完整共享证据包。
