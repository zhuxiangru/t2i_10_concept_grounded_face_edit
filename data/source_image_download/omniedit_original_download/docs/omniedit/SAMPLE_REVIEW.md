# 原版 OmniEdit 小样本审核

数据源：`TIGER-Lab/OmniEdit-Filtered-1.2M`，不是 GIE 的 GPT-Image-1 输出。

```bash
python omniedit_original_download/src/omniedit/sample_omniedit_review.py
```

依赖 `requests`、`Pillow`。脚本通过 Hugging Face datasets-server 的 rows 接口读取训练集少量元数据，再下载其返回的 SRC/TGT 图片，不下载完整 Parquet 分片。已成功读取的行和图片缓存在输出目录，重复执行会跳过已有文件。

当前实际取得六种官方标签：`addition`、`removal`、`swap`、`attribute_modification`、`env`、`style`，每类 10 对。抽查的 train/dev 行尚未找到独立 Background Swap 标签，不能据此证明整个发布版没有该标签。另提供 `background_candidates` 审核组 10 对，按指令人工选择背景/场景变化的样本；其官方 `task` 仍为 `swap`，不能认定来自论文 Background Swap 构建流程。部分候选与 swap 审核组重复。**七个审核组不等于七个已确认的官方类别。**

输出位于 `omniedit_original_download/outputs/review/omniedit_original/sample_review/`：

- `index.html`：按任务分类的对照页，左 SRC，右 TGT；点击可打开单张图片。
- `<task>/`：各类别的源图与目标图。
- `<task>_contact.jpg`：每类的 10 对缩略图。
- `manifest.jsonl`：官方字段、样本 ID、训练集行号、图片链接与本地路径；`review_group`、`review_group_basis` 单独记录审核分组及依据，不覆盖官方 `task`。
- `rows_*.json`：官方接口原始返回数据。
- `summary.json`、`errors.json`：实际数量、独立 ID 数、未解决的背景类来源问题与失败详情；未覆盖七个审核组各 10 对或有失败时脚本非零退出。

抽样采用固定行位置探测，再按行位置顺序为每个任务选择前 10 个不同 ID；已有 manifest 中的选择固定保留。背景候选为人工按指令挑选。属于便利抽样，不是随机抽样，不能估计自然图比例。图片来自官方 Viewer，编码可能不同于 Parquet 内原始字节；不能把下载文件哈希直接当作原始图哈希。缓存的图片链接有有效期，过期后需要刷新对应行元数据。

审核预期依据论文流程：Removal、Replacement 的采集原图在 SRC；Addition 的采集原图在 TGT；Background Swap 的 SRC 来源为合理推断；Style Transfer 的 SRC 来源不确定；Attribute Modification、Environment Modification 的 SRC/TGT 由生成流程构建。肉眼写实不等于自然图来源已获证明。

本次两类生成任务仅用于小样本对照审核，不改变项目排除它们的决定。完整来源裁决见 [GIE 各子集来源与项目决定](../SOURCE_IMAGE_PROVENANCE_DECISION.md)。正式 Parquet 原图的目录和最终结果见 [下载成果说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)。
