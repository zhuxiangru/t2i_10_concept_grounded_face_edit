# 08：生成、审查和修复反向指令

## Review 模型统计

当前默认 review 组合为 `qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6-sol-getoken`。四模型校准结果和方向题统计见 [FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md](../../verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/docs/FORWARD_REVIEWER_MODEL_BENCHMARK_20261107.md)。

## 当前入口

[01_judge_and_fix_reverse.py](src/01_judge_and_fix_reverse.py) 读取 07/04 的 `04_loop_generate_until_pass` 输出，生成 `tgt → src` 的反向指令。

- 原图：`input_image_dir / record[image_key]`，默认字段为 `real_image_ref`。
- 目标图：`select_edited_image_info.best_qualified[0]` 对应的 `target_image_info.candidates` 图片。并列合格最优时取第一张，不读取 `best`，也不回退到旧选择字段。
- 正向指令：`forward_info.summary.instruction`。
- 输出：原记录加 `reverse_info`，保留生成结果、各轮审查和修改结果、模型交互。

整体组织：load → merge → filter 当前输入 → split 复用结果 → 主线程写 JSONL。单样本 `process_one_record()` 先生成一次，然后首次 review；未通过则 fix → review，直到通过或达到修改上限。沿用 06 的多模型独立审查、逐点严格多数投票和合并 note；每轮修改后重新运行全部 reviewer。

review、投票和 fix 沿用 06 的 grounding、present/grounded/workable、fail_reasons/fail_type 字段；反向固定审查点用 point 替代正向 category/subcategory。build_fix_prompt 展开综合诊断和票数；make_fix_verifier 校验修改字段并计算 changed。样本函数返回 reverse_info，审查历史保存在 judge_info.review_history，交互记录随结果保存。

[reverse_prompts.py](src/reverse_prompts.py) 放置生成、审查和修改提示词。图片顺序统一为 `[tgt, src]`，要求反向指令能独立用于 tgt，不引用不可见的原图，不机械否定正向指令。

审查按反向方向、图像依据、编辑覆盖、主体/空间指代、自足性、无关内容保持六项投票；每项严格多数通过，整体才通过。`judge_info.points` 保留投票分布与全部 note，`judge_info.model_votes` 保留各模型结果。任一模型请求失败标记运行错误，不作为反对票，也不减少投票分母。

默认模型的选择依据来自 06 的正向流程实测，尚未验证 08 的反向指令效果。

### 06 forward Judge：2026-11-09 定向 100 条复判

从历史 Sonnet/MiniMax 分歧集中按临时脚本确定性顺序取前 100 条，以相同原图、指令和 Judge prompt 复判。正式 MiniMax 的原有结果为通过 98、不通过 2；各模型与该正式结果的一致数 / 本轮通过数 / 不通过数如下：

| 模型 | 本轮通过 | 本轮不通过 | 与正式 MiniMax 一致 |
|---|---:|---:|---:|
| MiniMax-M3.1-Flash（正式结果） | 98 | 2 | 基线 |
| DeepSeek V4.1 Flash 1017 | 94 | 6 | 94/100（94%） |
| Qwen 3.8 Flash | 99 | 1 | 99/100（99%） |
| Gemini 3.8 Flash | 97 | 3 | 97/100（97%） |
| Gemini 4 Argon | 92 | 8 | 92/100（92%） |
| GPT-6-sol | 94 | 6 | 94/100（94%） |

这些是从正向模型原始分歧中定向抽取的样本，一致率不是人工准确率，也没有验证反向指令审查 prompt 的效果。MiniMax 正式结果保留。逐条图像、理由和数据见 06 的 [100 条对照页](../06_match_src_image_instruction/outputs/manual/sonnet_minimax_reaudit_20261109/rerun_disagreements_20261109/all_models_100_review.html)；完整限制见 06 README。

## 与新版 06/04 提示词的对应关系

08 的反向 source/input 是 07 选中的 `best_qualified` 图，反向 target/output 是自然原图；提示词中的 A′/A 沿用正向命名。两张图都已存在，生成、审查和修复只读取实际视觉状态，不想象另一张图或替代目标。全图审查同时覆盖要求修改的内容、未要求修改却发生变化的内容、背景/光照/风格/构图，以及本来一致而应保持不变的内容。清单遗漏通过 `other_issues` 报告，不能因空清单而跳过全图检查。

08 的 generate/review/fix 统一按一对实际图片判断单次复合编辑；只有文本明确规定顺序时才解释覆盖关系，不推断隐藏轮次。补充了正向起始状态检查、纯保持请求与已完成正向操作的区别、手与物体交互、自然躯干联动，以及不重复按分辨率或局部大小筛选图片的规则。

反向终点固定为实际原图。06/04 可为已完成的正向操作构造另一种合理状态；08 不沿用这个权限，也不凭 taxonomy 补造编辑。没有真实差异时可生成明确的保持指令和空清单；仍有差异时不能用保持或条件句掩盖遗漏。背景、色调、裁剪等实际变化仍纳入反向审查。

左右判断先看实际姿态、朝向和镜像；缺少括号映射本身不判失败，有实质歧义或错误才失败。生成和修改仍要求明确参考系。方向以实际原图的终点为准，不机械反转左右；例如从向左看恢复到直视镜头，不等于改为向右看。fix 保留代码多数票确定的纠错任务，同时独立复核审查中的方位证据，并记录不同判断。

## 过滤和结果

沿用 07 的人物、尺寸、美学和 taxonomy 过滤条件。正向 `forward_verdict` 必须为 `pass`，`loop_edited_image_info.final_status` 和 `select_edited_image_info.status` 都必须为 `accepted`，且必须有可定位的 `best_qualified` 目标图（代码使用 `accepted`，不是 `accept`）。不满足条件的记录原样输出。

## 06/07/08 美学阈值数量统计（2026-11-17）

为记录 07/08 上游规模，本统计从当前 06/04 `outputs/04_judge_and_fix_forward/**/hc_labeled.jsonl` 逐条应用 07/01 过滤逻辑。除 CLIP 与人像美学分外，仍要求人体可见区域检查通过、人像、短边 ≥512、taxonomy 分类通过、forward verdict 为 pass；分数按大于等于阈值计算。

当前 06 已按 CLIP ≥5 筛选，所以现有产物的 `4/7` 与 `5/7` 计数相同。要纳入 CLIP 4～5 的记录，需放宽并重跑 06。每格为 CLIP/人像美学阈值的符合条数：

### 数据集汇总矩阵：包含 gpt-image-edit-1.5m

| 数据集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| Pico | 293 | 605 | 605 | 1,341 |
| imgedit | 11,859 | 34,904 | 34,904 | 64,361 |
| omniedit_original | 14,046 | 15,273 | 15,273 | 17,085 |
| gpt-image-edit-1.5m | 15,342 | 15,342 | 15,342 | 15,386 |
| **合计** | **41,540** | **66,124** | **66,124** | **98,173** |

### 数据集汇总矩阵：不包含 gpt-image-edit-1.5m

| 数据集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| Pico | 293 | 605 | 605 | 1,341 |
| imgedit | 11,859 | 34,904 | 34,904 | 64,361 |
| omniedit_original | 14,046 | 15,273 | 15,273 | 17,085 |
| **合计** | **26,198** | **50,782** | **50,782** | **82,787** |

### 各数据集子集明细

| 数据集 / 子集 | 5.5/7 | 5/7 | 4/7 | 5/6 |
|---|---:|---:|---:|---:|
| gpt-image-edit-1.5m / omniedit/complex | 870 | 870 | 870 | 887 |
| gpt-image-edit-1.5m / omniedit/original | 14,151 | 14,151 | 14,151 | 14,173 |
| gpt-image-edit-1.5m / omniedit/rewrite | 311 | 311 | 311 | 315 |
| gpt-image-edit-1.5m / ultraedit | 10 | 10 | 10 | 11 |
| **gpt-image-edit-1.5m 小计** | **15,342** | **15,342** | **15,342** | **15,386** |
| imgedit / action | 2,810 | 22,326 | 22,326 | 48,142 |
| imgedit / add | 784 | 1,024 | 1,024 | 1,230 |
| imgedit / adjust_canny | 5,487 | 7,751 | 7,751 | 10,363 |
| imgedit / background | 0 | 0 | 0 | 0 |
| imgedit / content_memory | 120 | 165 | 165 | 178 |
| imgedit / content_understanding | 119 | 160 | 160 | 184 |
| imgedit / hybrid | 202 | 279 | 279 | 358 |
| imgedit / remove | 667 | 907 | 907 | 1,114 |
| imgedit / replace | 1,212 | 1,709 | 1,709 | 2,118 |
| imgedit / style_transfer | 0 | 0 | 0 | 0 |
| imgedit / version_backtracking | 458 | 583 | 583 | 674 |
| **imgedit 小计** | **11,859** | **34,904** | **34,904** | **64,361** |
| omniedit_original / complex | 2,070 | 2,259 | 2,259 | 2,505 |
| omniedit_original / original | 11,318 | 12,284 | 12,284 | 13,755 |
| omniedit_original / rewrite | 658 | 730 | 730 | 825 |
| **omniedit_original 小计** | **14,046** | **15,273** | **15,273** | **17,085** |
| Pico / multi-turn | 103 | 207 | 207 | 428 |
| Pico / preference | 23 | 66 | 66 | 176 |
| Pico / sft | 167 | 332 | 332 | 737 |
| **Pico 小计** | **293** | **605** | **605** | **1,341** |
| **合计（含 gpt-image-edit-1.5m）** | **41,540** | **66,124** | **66,124** | **98,173** |
| **合计（不含 gpt-image-edit-1.5m）** | **26,198** | **50,782** | **50,782** | **82,787** |

这是 07/08 上游符合筛选条件的记录数，不是 07 生成/选中的目标图数，也不是 08 最终 `reverse_verdict=pass` 的数量。

`reverse_info.summary` 包含：

| 字段 | 含义 |
|---|---|
| `instruction` | 最后一版反向指令 |
| `reverse_verdict` | `pass` 审查通过；`fail` 达到修改上限仍未通过 |
| `fix_attempts` | 已完成的修改次数 |
| `overwritten_steps` / `dropped` | 沿用 06 的修改记录字段 |
| `reason` | 最终结算说明；失败诊断另见 final_fail_reasons |

**训练数据只接收 `summary.reverse_verdict == "pass"` 的结果，并同时满足当前上游过滤条件。** 保存失败记录是为了追溯，不代表指令合格。

07 达到补图累计上限仍未选中时会写入 `pipeline_drop`。08 会保留这类记录用于追溯，但跳过反向指令生成。

`max_fix_retries=0` 仍生成并审查一次。模型客户端重试耗尽的异常由主线程记录，原记录仍写出，其他记录继续处理；没有新增 reverse_info 的记录留待续跑。

续跑先筛选当前输入，不符合条件的 case 原样输出，即使同 uid 有旧 reverse 结果也不复用。合格输入只有在目标图、原图字段和正向指令匹配时才复用完整 reverse_info；复用时保留当前输入的其他字段。

## 运行

[scripts/run.sh](scripts/run.sh) 默认读取 07/04 输出，其他试验目录可修改脚本顶部的 `input_dir`。支持 pico、gie、imgedit 和独立的 omniedit_original（original/rewrite/complex/all），目录结构与 07 一致。阈值沿用 07 的 512/5.5/7；06/04 默认是 512/5/6。review 使用三模型多数票，fix 默认 deepseek-v4.1-flash，最多修改 5 次；`MAX_FIX_RETRIES` 也兼容 06 的 `MAX_FIX_TRIES`。模型配置可通过同名环境变量覆盖。
```bash
bash /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction/scripts/run.sh pico sft
bash /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction/scripts/run.sh gie all
```

上述命令会真实调用模型。[scripts/run_online.sh](scripts/run_online.sh) 保持空白。

查看参数不会调用模型：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction
python -m src.01_judge_and_fix_reverse --help
```

以下示例会真实调用模型；生成默认 `deepseek-v4.1-flash`，审查默认 `qwen3.8-flash,MiniMax-M3.1-Flash,gpt-6-sol-getoken`，修改默认 `deepseek-v4.1-flash`，分别通过 `--generator_engine`、`--review_models`、`--fix_model` 覆盖：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction
python -m src.01_judge_and_fix_reverse \
    --input_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/outputs/04_loop_generate_until_pass/pico-banana-400k/pico/sft/hc_labeled.jsonl \
    --input_image_dir /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images \
    --output_file /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/08_generate_reverse_instruction/outputs/judge_and_fix_reverse/pico-banana-400k/pico/sft/hc_labeled.jsonl \
    --min_short_side 1024 \
    --min_aesthetic_clip 5.5 \
    --min_aesthetic_portrait 6 \
    --max_fix_retries 3 \
    --workers 1
```

`workers` 控制样本并发；每条样本独立记录交互，主线程写输出文件。客户端放在本目录的 `src/llm_client/`，沿用 06 的实现和配置，通过相对导入使用。与 06 一样，从模块目录以 `python -m src.01_judge_and_fix_reverse` 启动。

## 历史代码

- [old_03_verify_on_target.py](_archive/legacy_07/src/old_03_verify_on_target.py) 和 [verify_prompts.py](_archive/legacy_07/src/verify_prompts.py)：复核已有反向指令的旧流程，保留原代码，不作为新入口。
- [preview_pairs.py](_archive/legacy_07/src/preview_pairs.py) 和 [preview.sh](_archive/legacy_07/scripts/preview.sh)：旧格式训练对预览，尚未接入新 `reverse_info`。
- [instruction_direction.md](_archive/legacy_07/docs/instruction_direction.md)：历史正反向指令说明，其中旧字段不代表当前输出。
- [_archive/legacy_07](_archive/legacy_07/)：迁入的其他旧代码与文档。

上述旧文件已统一移入 `_archive/legacy_07/`，保留原文用于追溯。历史命令、导入位置和输出路径可能失效，不作为当前运行入口。新流程不依赖这些文件。