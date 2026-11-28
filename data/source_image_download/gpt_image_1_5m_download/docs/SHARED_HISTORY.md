# 共用代码与文档

- `src/`：GIE 共用 tar 下载器。
- `scripts/`：共用下载入口、清单生成器和历史核验脚本。Shell 下载入口会定位项目根目录，直接调用新路径或旧兼容路径均可。
- `docs/SOURCE_IMAGE_PROVENANCE_DECISION.md`：总来源裁决与项目决定。
- `docs/` 中其余文档：历史恢复、迁移和下载记录，不代表当前下载范围。
- `outputs/`：无法按单一来源归属的历史 manifest 与 unknown 图片。

旧项目路径保留兼容链接，历史记录中的路径不重写。停用决定不变，目录整理不启动下载。`legacy_check_counts.sh` 是原 test.sh 的历史归档，包含旧项目路径，不作为当前核验入口。
