# OmniEdit 文档入口

实际目录按用途分类：代码在 `src/omniedit/`，计划和冻结清单在 `data/omniedit/`，图片和状态在 `outputs/`，日志在 `logs/omniedit/`。本文件所在 `docs/omniedit/` 保存项目决策、下载方案、执行记录与审核说明。

- [最终下载成果与各图片目录来源说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)：最终数量、固定 revision、下载步骤、正式图片和历史审核材料的区别。
- [原版 SRC/TGT 对照页](../../outputs/review/omniedit_original/sample_review/index.html)：Viewer 小样本审核页，不是正式原始图片目录。
- [抽样说明](SAMPLE_REVIEW.md)：数据来源、字段、抽样限制。
- `src/omniedit/sample_omniedit_review.py`：从官方 Viewer/rows 接口抽取审核样本。
- `src/omniedit/download_original_pairs.py`：正式双侧 Parquet 下载器，按官方 ID 保存一份图片，保留所有 GIE UID case 关联。
- `data/omniedit/need_ids/omniedit.tsv`：历史恢复清单，用于对账；正式 case 表来自 B04。
- `outputs/source_images/omniedit_original/` 与 `outputs/target_images/omniedit_original/`：正式原版 Parquet `src_img` / `edited_img`，按 task/ID 分开。
- `outputs/manifests/omniedit_original/real_image_links.jsonl`：供 C05 使用的自然图候选引用；Addition→TGT、Removal→SRC、Style→SRC、官方 swap→TGT，原始两侧和 `unverified` 状态仍保留。
- `outputs/review/omniedit_original/sample_review/`、`expanded_review/`、`background_review/`、`swap_review_more/`：小样本 Viewer 图及审核记录，不能当成正式 Parquet 原图或全量来源证明。
- 旧 GIE OmniEdit 下载清单已归到同级 `gpt_image_1_5m_download/outputs/manifests/omniedit/gie_omniedit_oi_nonpico_path_records/`；本目录的 `logs/omniedit/` 保留下载日志。旧清单中记录的是当时的图片路径。

从项目根目录运行抽样脚本：

```bash
python omniedit_original_download/src/omniedit/sample_omniedit_review.py
```

恢复范围和自然原图侧裁决见[总来源决策](../SOURCE_IMAGE_PROVENANCE_DECISION.md)。自然侧是项目判断，不能由 source/target 目录名推断。

## 已确认下载计划

[原版 OmniEdit 双侧下载计划](DOWNLOAD_PLAN.md)记录已确认的范围和规则；执行结果见[下载成果说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)。已完成 228,278 个 GIE case 对应 186,406 个唯一原版图对的双侧下载。指令匹配仍由后续阶段单独验证。
