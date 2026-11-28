# 06 指令修复后，临时重跑 07/01～03

> 已停止使用：检查发现当前正式 07/01～04 尚无 imgedit 输出，这 463 条无需单独补跑。
> 按用户要求，已停止临时任务，确认无残留运行进程。后续直接通过正常批量流程读取最新 06/04。
> 此前已开始部分 01 模型请求；临时产物未合并到正式输出，未进入 02 图片生成。

只处理最终清单中的 **463 条指令已改变且当前 06/04 为 pass 的样本**。
`manifest.jsonl` 已复制到本目录，不再依赖 06 的临时目录。输入记录从正式
`06_match_src_image_instruction/outputs/04_judge_and_fix_forward/` 读取，逐条核对指令版本和 pass。

生产脚本不做修改。临时输入清除旧 `question_generation_info`、`target_image_info`、
`select_edited_image_info`、`reverse_info`、`reuse_info`，重新出题、生成候选、回答和选图。
06 的完整历史随输入保留。新图片也写在本目录下，避免扫描到旧指令的生成图片。

从 `C_image_processing` 目录执行：

```bash
# 提取并冻结输入、检查 463 条原图存在、输出待执行命令；不调用模型
python 07_generate_tgt_image/manual/sonnet_reaudit_20261109/run.py prepare

# 检查三个入口的环境和导入；不调用模型
python 07_generate_tgt_image/manual/sonnet_reaudit_20261109/run.py check

# 按子集顺序执行 01 → 02 → 03，会调用模型
python 07_generate_tgt_image/manual/sonnet_reaudit_20261109/run.py run
```

可使用 `--python /path/to/python` 指定已安装 07 依赖的 Python。
当前默认 `/environment/miniconda3/bin/python` 已安装 `opencv-python-headless==4.11.0.86`，
保留 `numpy==1.26.4`，三个入口的 `check` 均已通过。
脚本不自动安装依赖；失败详情在 `work/logs/check_*.log`。

默认参数与当前生产 `07_generate_tgt_image/scripts/run.sh` 一致：

- 出题／回答：`gemini-3.8-flash`；题目／答案审查：`gemini-4-argon`，最多修改 3 次。
- 每条生成 6 张；图片模型池为生产脚本中的 GPT Image 模型池。
- workers=6，可用 `--workers` 修改；短边 512、CLIP 美感 5.5、人像美感 6。
- 选图 Q≥6、C≥7；沿用各阶段生产筛选规则。

## 断点续跑

重复相同 `run` 命令即可。临时输出使用生产阶段自己的完成判定、逐条写入和恢复机制；
已完成题目、图片和评估会复用，未完成的继续处理。每次启动重新核对正式 06 的输入；
如指令或输入发生变化会停止，不能在原工作目录混用新旧进度。

```bash
# 只跑某一子集
python 07_generate_tgt_image/manual/sonnet_reaudit_20261109/run.py run --subset action

# 只重试 03，需先存在本次的 01、02 输出
python 07_generate_tgt_image/manual/sonnet_reaudit_20261109/run.py run --stages 03
```

同时启动同一个工作目录会被锁阻止。需要全新运行时，可指定本临时目录下的新目录：
`--work-dir 07_generate_tgt_image/manual/sonnet_reaudit_20261109/work_v2`。

## 输出与后续处理

- `work/inputs/<subset>/hc_labeled.jsonl`：本次冻结的 06 输入。
- `work/01_generate_questions/<subset>/hc_labeled.jsonl`：新题目。
- `work/02_collect_and_generate_candidates/<subset>/hc_labeled.jsonl`：新候选。
- `work/03_judge_and_select_best/<subset>/hc_labeled.jsonl`：新回答和选图结果。
- `work/generated_images/`、`work/auxiliary/`：新生成图和辅助图。
- `work/commands.json`：完整执行命令；`work/summary.json`：输出条数和状态统计。
- `work/logs/<subset>_<stage>.log`：各阶段日志，续跑追加。

阶段命令正常退出不代表每条都成功，须检查 `summary.json` 中的 error/missing、
候选不足和未选中状态。此脚本仅运行 01、02、03；不执行 04 循环补图，也不自动
合并正式 07 输出。后续合并必须按 UID 核对当前 06 指令，且保留这些图片路径。
在完成合并、保存生成图和所需审计资料前，不要删除本临时目录。

## 本次验证

已执行 `prepare`：action 447 条、add 15 条、adjust_canny 1 条，共 463 条。
已核对 UID 不重复、指令与最终清单一致、06 verdict 为 pass、原图存在、旧字段已清除，
并静态核对所有执行参数均为当前生产入口支持的参数。
安装兼容版本 OpenCV 后，`check` 中 01、02、03 三个入口均检查通过。
本次仅检查导入和命令入口，尚未实际调用模型或生成图片。
