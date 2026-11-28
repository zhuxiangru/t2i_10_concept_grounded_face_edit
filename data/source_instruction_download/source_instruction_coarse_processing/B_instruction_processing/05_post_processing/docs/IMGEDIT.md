# ImgEdit B/05

在本阶段目录运行 `bash scripts/run_imgedit.sh run`，或仅重算恢复的 Add 子集：
`bash scripts/run_imgedit.sh run add`。默认前台校验，
`WORKERS=16` 控制本地图片校验并发。脚本头部包含输入、输出和参数说明。
不下载、复制或删除图片，不调用模型，不改动 B/04 原始文件。

输入以 B/04 全部子集的 `hc_labeled.jsonl` 为准，只选择
`label.is_human_centric == true` 且有有效自然图的记录。Add 选目标图，
其他子集选源图。按 UID 检查唯一性，按原子集输出到
`outputs/00_resolve_local_path/imgedit/imgedit/<subset>/hc_labeled.jsonl`。
缺图组的记录同样保留，不以下载阶段的 `outputs/records/` 作为输入范围。

保留每个 B/04 字段，新增：

- `local_images`：复用下载器的路径映射，实际可用的路径相对 ImgEdit `outputs/`，其他缺图为 `null`。
- `real_image_ref`：**Add 子集使用目标图**，精确映射为
  `local_images.tgt_image_ref[0]`（即 `target_images/.../result.png`，
  对应原记录的 `tgt_image_ref[0]`）；其他子集使用
  `local_images.src_image_ref`（即 `source_images/.../original.png`）。
  路径相对 ImgEdit `outputs/`。
  被选中的自然图无效时不输出该记录，衔接 Pico 的 C/05 拼接逻辑。
- `local_image_status`：是否完整及不可用图片的原相对路径、原因。

单轮的源图、目标图分别位于下载模块的 `outputs/source_images/` 和
`outputs/target_images/`。多轮使用原始 `source_info.raw.data` 中每轮的输入、
输出顺序，写入 `local_images.turns`；中间图和最终图也保持对应关系。
空上下文轮次仍是空数组；缺失的单张图片为数组中的 `null`，不缩短数组。
原始 `instructions`、图片引用和 source_info 保留不变。

检查下载计划、needs 快照、回执和中间配对清单哈希；已有图片检查文件大小、
SHA-256、Pillow 格式识别和尺寸。缺图日志列出的图片保持 `null`，即使该位置
存在无回执证明的旧文件也不采用。不会以 `result_0.png` 替代 `result_1.png`。
文件哈希与回执一致表示字节完整性；图片检查不包括完整像素解码或语义质量筛选。

所有子集处理完后，重新读取输出核对原字段，并核对 B/04 输入哈希未变化。
`summary.json` 汇总记录/图片完整性，`unavailable_images.json` 列出不可用图片。
缺所选自然图的记录从 C/05 输入中排除；其他缺图保留对应 `null` 槽位。
汇总的 `real_image_null_records` 是从 B/05 输出中排除的记录数；B/04 输入仍由下载计划和输入哈希核对。
输入变更、重复 UID 或对账不符会中止发布。

B/05 结果引用下载图片目录，不是独立图片副本。不要删除已提取的源图/目标图。
后续 C 阶段以 ImgEdit `outputs/` 为图片根目录拼接 `real_image_ref`。
因此 Add 的 C/05 分辨率和美学分数必须按目标图重新计算；旧归档的
Add C/05 结果按源图计算，不能只修改路径后继续使用。
`real_image_ref` 是供自然图质量筛选使用的字段；Add 的原始编辑输入仍是
`local_images.src_image_ref`。C/06 若检查编辑前后的对应关系，应分别读取
源图和目标图，不能把 Add 的 `real_image_ref` 当作编辑输入。
只处理 Add 可运行 `bash scripts/run_imgedit.sh run add`，随后运行
`bash scripts/run.sh imgedit add`（在 C/05 目录）。

离线测试：`python3 -B tests/test_imgedit_resolve_local_path.py`。
