# GIE 各子集来源与项目决定

记录日期：2026-11-03。

## 项目决定

本项目要求输入图是未经生图模型重生成的自然图像。根据本次来源核查，停止将 **HQ-Edit** 和 **UltraEdit** 子集作为本项目的自然输入图来源；不继续为这两个子集下载或处理图像。已有文件、清单和记录保留。

**不能把整个 GPT-Image-Edit-1.5M 简写为“所有输入图都是生图模型生成”。** 它由 HQ-Edit、UltraEdit、OmniEdit 三个来源组成，输入图出处不同。OmniEdit 原论文在数据集层面说明从 LAION-5B 与 OpenImagesV6 采集图像，但这不能证明每个任务的 SRC 都是自然原图：某些任务会生成 SRC，添加任务则把采集原图放在 TGT。

根据用户最终裁决，**OmniEdit 不再整体暂停，后续恢复存在自然图像和可能存在自然图像的五个子类：Object Removal、Object Addition、Object Replacement、Background Swap、Style Transfer。** 后两类必须保留来源证据的不确定性，纳入恢复范围不等于已认证为自然图像。

**Attribute Modification 与 Environment Modification 保持此前排除决定**：论文明确采用生成 SRC/TGT 的流程，不作为本项目的自然图像来源，不恢复这两个子类。HQ-Edit、UltraEdit 的停用决定不变。本次仅记录后续恢复范围，不代表已经启动下载。

## 当前恢复侧裁决（2026-11-04，优先于下文论文流程表）

| 审核类别 | 项目采用的自然原图侧 | 状态 |
|---|---|---|
| Object Addition | 原版 TGT | 用户审核确认。 |
| Object Removal | SRC | 用户审核确认。 |
| Style Transfer | SRC | 用户审核确认；不等于整类逐张均为自然照片。 |
| background_candidates | 原版 TGT | 用户结合新增对照图与评分说明确认；限已审核候选范围，官方 task 仍为 swap。 |
| Object Replacement | 原版 TGT | 用户人工审核确认，评分说明辅助支持；不再按论文构建流程直接取 SRC。 |
| Attribute / Environment Modification | 不恢复 | 继续排除。 |

`background_candidates` 不能直接等同于论文 Background Swap 独立流程，也不代表全部 `swap`。后续同类未审核记录仍需验证。源图字段表示发布样本的编辑输入，不必然表示生成数据时最初的采集原图。

## 证据与模型

| 来源 | 输入图来源 | 对自然原图要求的判断 |
|---|---|---|
| HQ-Edit | 原输入图由 **DALL·E 3** 生成；GIE 论文称约 50% 的输入图又用 **GPT-Image-1** 重生成。GIE 的生成拆分还从文本合成新输入图。 | 不符合。 |
| UltraEdit | 原论文的 free-form 与 region-based 流程用真实照片作 anchor，加噪后由 **SDXL-Turbo** 的 img2img 扩散流程生成成对数据的源图。真实照片参与引导，但交付的源图是模型生成结果。GIE 论文另称在适用时也重生成 UltraEdit 输入图。 | 不符合。 |
| OmniEdit | 原论文称训练图像从 **LAION-5B、OpenImagesV6** 采集；不同编辑任务也可能生成新的源图，例如反转移除任务得到的添加样本、部分 Prompt-to-Prompt 流程。GIE 对它主要重生成目标图、改写部分指令。 | 来源混合；未经逐条溯源，不能一概判为合成或自然原图。 |

这里的“真实照片作 anchor”不等于最终样本的输入图就是那张照片。若要改用 anchor 原图，必须重新建立原图、指令和目标图的配对并验收，不能直接替换现有源图路径。

## OmniEdit 论文构建流程裁决（历史依据；恢复侧以当前裁决为准）

以下 SRC/TGT 指 **原版 OmniEdit** 的 `src_img` / `edited_img`，证据等级针对论文对构建流程的说明，不代表逐张图片已完成溯源。不能把原版 TGT 的来源结论直接套用到 GIE 重新生成的 TGT。

| 类别 | 自然/采集图位置 | 证据等级与更严谨的结论 | 项目决定 |
|---|---|---|---|
| Object Removal（物体移除） | SRC | 明确。论文支持自然/图库原图在 SRC，移除结果在 TGT。 | 后续恢复 SRC。 |
| Object Addition（物体添加） | TGT | 明确。交换 Removal 的源图与结果：Removal 的结果在 SRC，原图库图在 TGT。 | 后续恢复原版 OmniEdit 的 TGT。 |
| Object Replacement / Object Swap（物体替换） | SRC | 明确。论文明确从 LAION、OpenImages 采样图像，并在其上执行物体替换。 | 后续恢复 SRC。 |
| Background Swap（背景替换） | 大概率 SRC | 合理推断，未明确来源。论文说明流程类似物体替换、使用反向掩码；仅间接支持 SRC 为自然原图，不能作为明确事实。 | 后续恢复候选 SRC，保留“来源推断、待核实”标记。 |
| Style Transfer（风格迁移） | 不确定 | 论文未说明来源。只能确认 x_src 是 CosXL-Edit 的输入，无法确认它是自然图；不支持“自然原图在 SRC”的确定判断。 | 后续恢复候选 SRC，保留“来源未知、待核实”标记。 |
| Attribute Modification（属性修改） | 不作为自然图来源 | 明确为生成 SRC。论文说明先从文本生成源图，再通过 P2P 生成编辑图。 | 保持排除，不恢复。 |
| Environment Modification（环境修改） | 不作为自然图来源 | 明确。论文说明用 P2P 生成原图与编辑图。 | 保持排除，不恢复。 |

此表取代此前将 Background Swap、Style Transfer 一并确定为“自然原图在 SRC”的宽泛判断。尤其不能因为论文使用了“source image / 输入图”一词，就认定该图是自然采集图。

## 后续恢复的适用边界

- 优先关联原版 OmniEdit 的 `omni_edit_id` 与官方 `task`，保留编辑类别和原始 SRC/TGT 角色。GIE 的 `original / rewrite / complex` 划分不等于 OmniEdit 的编辑任务分类。
- Object Addition 必须提取原版 `edited_img`；GIE 的 GPT-Image-1 编辑输出不能替代这一自然原图侧。已有只抽取原版 `src_img` 的下载器需要调整后才能覆盖本次恢复范围。
- Background Swap 与 Style Transfer 属于可能存在自然图像的候选范围，后续仍需核实来源，不自动纳入已确认的自然原图集合。
- 图库采集来源不等于逐张都是实拍照片；仍需排查插画、渲染图等。当前不认定“自然图像占一半或以上”，比例需要按明确统计口径核验。
- 从原版 TGT 采集图片用于本项目时，保留其原始角色；不能直接把它替换为现有编辑样本的 SRC 而沿用原指令和配对。

## 来源

1. [GPT-Image-Edit-1.5M 论文](https://arxiv.org/html/2507.21033)：§3.2 *Input Image Regeneration* 明确指出 HQ-Edit 原输入图来自 DALL·E 3，约 50% 用 GPT-Image-1 重生成；附录 A.1、A.4 分别说明 UltraEdit 的重生成和 HQ-Edit 的两个拆分。
2. [UltraEdit 论文](https://arxiv.org/html/2407.05282)：§2 的 Stage II/III 描述真实照片 anchor、加噪 img2img 生成源图；同节说明扩散主干为 SDXL-Turbo。
3. [OmniEdit 论文](https://arxiv.org/html/2411.07199)：§5 *Omni-Edit Training Dataset* 说明 LAION-5B、OpenImagesV6 图像来源；附录 A.1.1–A.1.3 分别描述物体替换、移除、添加，A.1.4–A.1.5 描述属性和环境修改的生成流程，A.1.6 说明背景替换流程，A.1.7 仅说明 Style Transfer 使用 CosXL-Edit 处理输入图，未明确输入图来源。
4. [OmniEdit-Filtered-1.2M 官方数据集](https://huggingface.co/datasets/TIGER-Lab/OmniEdit-Filtered-1.2M)：提供 `omni_edit_id`、`task`、`src_img`、`edited_img` 等字段，可用于按任务与图片角色恢复。

本地 `scripts/run_download_images.sh` 和 `scripts/run_hf_tar.sh` 此前已经将 HQ-Edit 排除，并注明 DALL·E 3 来源；本文件补充各来源的论文证据和当前项目决定。停用不等于自动停止已经启动的下载进程，执行层面的状态应另行核对。


## 2026-11-04 样本复核补充：发布方向仍需核实

用户目视确认：Addition 的 TGT、Removal 的 SRC 符合自然图候选判断；Attribute Modification、Environment Modification 继续排除。Style Transfer 疑似 SRC 为原图；Replacement 与背景候选疑似 TGT 为原图，需更多样本。此前表格中的 Replacement SRC 判断仅代表论文构建流程，**暂不据此确定发布版应恢复哪一侧**。

实际发布元数据出现方向冲突：`task_obj_swap_rand_mask_7447` 的指令为黄外套换红衬衫，但 `sc_reasoning` 描述红衬衫换黄外套；`task_obj_swap_rand_mask_849539` 的指令为贝壳换黑包，但评分说明称原来的黑包被替换成贝壳；`task_obj_swap_joint_mask_480178` 的指令为日落换多云天空，但评分说明描述反向变化。这支持发布过程可能反转配对与指令的假设，也可能涉及评分说明错误，尚未验证具体生成/发布代码或逐图来源。

首轮 `background_candidates` 是从官方 `task=swap` 中人工选出的背景/场景候选，不能等同于论文 Background Swap 专家流程。其证据不能直接推翻或证实独立 Background Swap 的来源。必须区分论文构建方向、发布字段 SRC/TGT 方向和图片的真实来源。

新增样本保存在 `../../omniedit/outputs/expanded_review/`，保留官方 task、指令、评分说明与审核组；样本图的写实外观不作为来源证明。

用户后续目视裁决：Style Transfer 的 SRC 确认为自然图像候选，后续按 SRC 恢复；这是项目人工审核决定，不能改写为论文已明确证明该类全部 SRC 为自然照片。Background Swap 与 Object Replacement 仍待更多样本确认，暂不确定恢复侧。


## background_candidates 审核确认及上游方向问题

用户确认新增背景候选的自然原图侧为 **TGT / edited_img**；项目将该结论作为已审核候选的取图规则。发布指令与评分说明的方向冲突记录为上游数据一致性问题（用户判断为数据集 bug），但具体根因尚未通过上游生成、反转或发布代码证实。可能存在配对与指令反转后，评分说明仍沿用反转前方向的情况；不能仅凭这一现象断言图片字段一定填错。

本轮证据示例：

- `task_obj_swap_rand_mask_710457`：发布指令为玻璃地板换瓷砖地板；评分说明为瓷砖地板成功换成玻璃地板。
- `task_obj_swap_rand_mask_703437`：发布指令为极光换多云天空；评分说明为天空成功添加极光。
- `task_obj_swap_joint_mask_340632`：发布指令为花田换湖泊；评分说明为湖泊换成花田。

证据保存在 `omniedit/outputs/swap_review_more/manifest.jsonl`（路径相对项目根目录）。保留原始字段、图片和评分说明，不直接对上游 SRC/TGT 做交换；另存人工审核的取图侧，防止破坏编辑指令配对。


## Object Replacement 人工审核确认

用户已人工验证：Object Replacement 的自然原图取 **原版 TGT / edited_img**，评分说明辅助支持这一方向。此项为当前项目裁决，取代此前“待定”和直接按论文取 SRC 的恢复建议。本轮 50 对样本逐条取图决定保存于 `omniedit/outputs/swap_review_more/replacement_provenance_decisions.jsonl`（相对项目根目录）。

指令与评分说明的方向不一致继续记录为上游数据一致性问题（用户判断为数据集 bug）。人工审核确认取图侧，并不等于已定位 bug 的代码根因，也不证明全部未审核的 swap 样本都是自然照片。保留发布版原始 SRC/TGT 和指令，不自动交换字段；恢复时另行选择 edited_img。

当前项目采用的自然原图侧：Addition → TGT；Removal → SRC；Style Transfer → SRC；已审核背景候选 → TGT；Object Replacement → TGT。Attribute Modification、Environment Modification 继续排除。背景候选仍不等同于已确认的论文独立 Background Swap 类。
