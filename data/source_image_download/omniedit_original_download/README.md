# 原版 OmniEdit 图片下载

本目录独立管理 TIGER-Lab/OmniEdit-Filtered-1.2M 的原版图片。

- `outputs/source_images/omniedit_original/<task>/<id>.*`：官方 src_img。
- `outputs/target_images/omniedit_original/<task>/<id>.*`：官方 edited_img。
- `outputs/manifests/omniedit_original/`：图对清单、自然图引用、完成统计。
- `outputs/state/omniedit_original/`：断点数据库和运行状态。
- `outputs/review/omniedit_original/`：来源探索用审核缓存和小样本。
- `src/omniedit/`、`scripts/omniedit/`：下载、索引、审核和校验代码。
- `data/omniedit/`、`docs/omniedit/`、`logs/omniedit/`：输入计划、文档、日志。

B04 仍提供 GIE instruction 和 GIE UID（例如 `gie_omniedit_original_100000_v0`）。`outputs/manifests/omniedit_original/real_image_links.jsonl` 用 `gie_uid` 关联官方图片的 `omni_edit_id`；这两种 ID 都要保留。

B05、C05、C06 的 `omniedit_original` 分支使用本目录作为图片根目录。记录的 `real_image_ref` 自带 `outputs/source_images/...` 或 `outputs/target_images/...`，直接拼接即可；original/rewrite/complex 指令子集共用图片，不对应独立图片文件夹。

在本目录执行只读状态校验：

```bash
/environment/miniconda3/envs/system/bin/python src/omniedit/audit_original_pairs.py
```

校验全部图片内容可增加 `--verify-files`（会读取约 400 GB）；恢复下载：

```bash
/environment/miniconda3/envs/system/bin/python src/omniedit/run_original_pairs_pipeline.py --detach
```

迁移保留 186,406 对 / 372,812 张官方原图，数据集 revision、图片字节、相对路径和指令内容不变。指令与原版图对的关联状态仍为 `unverified`。旧日志和迁移前快照中的旧路径属于历史记录。

[成果及来源说明](docs/omniedit/DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md) · [上游复现说明](docs/omniedit/UPSTREAM_PIPELINE_REPRODUCIBILITY.md) · [本次迁移报告](migration/20261109/report.json)
