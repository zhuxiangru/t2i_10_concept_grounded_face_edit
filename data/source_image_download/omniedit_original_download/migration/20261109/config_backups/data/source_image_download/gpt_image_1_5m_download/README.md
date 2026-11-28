# 图片下载目录

按文件用途分类，不使用顶层数据集目录或兼容软链接。

- `src/omniedit/`：原版 OmniEdit 下载、索引、验收代码。共用代码直接放 `src/`。
- `scripts/omniedit/`：OmniEdit 专用脚本。共用脚本直接放 `scripts/`。
- `data/omniedit/`：冻结输入清单和计划。
- `docs/omniedit/`：OmniEdit 文档；共用文档直接放 `docs/`。
- `outputs/source_images/omniedit_original/<task>/<id>.*` 与 `outputs/target_images/omniedit_original/<task>/<id>.*`：原版双侧图片。
- `outputs/source_images/omniedit_original/`、`target_images/`：旧 GIE 路径遗留目录；当前 source_images 内的 checkpoint 清单不代表正式原版图片。
- `outputs/review/omniedit_original/sample_review/`、`expanded_review/`、`background_review/`、`swap_review_more/`：通过 Viewer/rows 接口取得的小样本审核图、缓存和人工决定；属于来源探索材料，不是正式 Parquet 原始图集。
- `outputs/ultraedit/manifests/legacy/`、`outputs/manifests/source_manifest.jsonl`、`outputs/unknown/`：停用子集或旧共用流程留下的清单/图片；不要把它们计入本次原版 OmniEdit 下载。
- `outputs/state/omniedit_original/`、`manifests/`：断点状态与对账。
- `B05 outputs/00_resolve_local_path/omniedit_original/`：按项目自然图规则生成的 C05 输入；不是新的 B04 筛选结果，也不复制图片。
- `logs/omniedit/`：OmniEdit 日志。
- HQ-Edit / UltraEdit 保持停用；历史文件保留在对应分类目录的 `hq_edit/`、`ultraedit/` 下。

下载结果、过程和各目录图片来源说明见 [OmniEdit 下载成果与图片来源](docs/omniedit/DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)。简要结果：固定官方 revision 的 571 个 train 分片全部完成索引，186,406 对 / 372,812 张原版图完整下载并校验，缺失 ID 为 0。GIE 指令与原版图对的语义匹配仍标记为 `unverified`。

C05 适配输入已生成；使用说明见 [A01–B05 上游流程与复现边界](docs/omniedit/UPSTREAM_PIPELINE_REPRODUCIBILITY.md)。

启动/恢复：`/environment/miniconda3/envs/system/bin/python src/omniedit/run_original_pairs_pipeline.py --detach`。
只读校验：`/environment/miniconda3/envs/system/bin/python src/omniedit/audit_original_pairs.py --verify-files`。
目录迁移记录：`data/omniedit/plans/layout_migration.json`；输入和图片内容未修改。
