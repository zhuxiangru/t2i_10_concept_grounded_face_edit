# 历史图片池迁移与清理工具

这些脚本原位于本模块 `src/00*.py`，用于历史图片池从旧 uid 向新 uid 迁移及后续清理。
当前 01/02/03 不导入或调用它们；保留在此用于追溯与维护。

| 脚本 | 用途 |
|---|---|
| `00_migrate_pool_uid.py` | Pico 图片池迁移到新 uid |
| `00_migrate_pool_uid_gie.py` | GIE 图片池迁移到新 uid |
| `00b_unlink_to_real_copy.py` | 将迁移硬链接替换为独立副本 |
| `00c_verify_and_delete_old_uid.py` | 校验 Pico 新位置副本后删除旧图 |
| `00c_verify_and_delete_old_uid_gie.py` | 校验 GIE 新位置副本后删除旧图 |
| `00d_delete_orphan_old_uid.py` | 删除没有新 uid 对应位置的 Pico 旧图 |
| `00d_delete_orphan_old_uid_gie.py` | 删除没有新 uid 对应位置的 GIE 旧图 |

脚本归档不修改图片，也不执行迁移或清理操作。迁移报告另行归档，位置见下文。
脚本中的历史统计和路径说明保留当时背景，不代表当前数据状态。

脚本默认 dry-run；`--apply` 会修改文件，其中 `00c/00d` 会删除图片。
如需维护，使用脚本的新路径直接运行，旧的 `python -m src.00_*` 入口不再存在。
例如仅查看帮助：

```bash
python /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/07_generate_tgt_image/_archive/pool_migration/00_migrate_pool_uid.py --help
```

迁移报告已于 2026-10-23 移至 [../outputs/00_migrate_pool_uid/](../outputs/00_migrate_pool_uid/)。脚本中的旧报告路径保留历史背景。

归档前按迁移报告逐项检查：Pico 的 83,515 张、GIE 的 297,416 张目标图片均存在且非空；两边图片池均未发现旧 UID 命名的目录或图片。此检查未重新比较图片内容。GIE 的 hqedit 当时因无 UID 映射被排除并清理，不属于迁移完成范围。

旧筛选输出也已归档至 [../outputs/old_pico-banana-400k/](../outputs/old_pico-banana-400k/)。当前 01/02/03 不读取这两个历史输出目录。
