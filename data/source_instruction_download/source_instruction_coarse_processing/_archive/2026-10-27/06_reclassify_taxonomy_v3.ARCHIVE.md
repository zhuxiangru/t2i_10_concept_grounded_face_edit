# B/06 历史归档

按用户要求将原 B_instruction_processing/06_reclassify_taxonomy_v3 整体移出主流程。
保留全部代码、配置、日志、分类缓存及结果；未修改归档模块内文件。

历史用途：在下载图片前，对 InterEdit 指令按当时的四大类 taxonomy 重分类。
历史统计：21,381 个唯一指令；保留 1,295 条记录，对应 1,270 张唯一图片。
归档内 taxonomy.py 与当前 C/06 版本不完全相同，不代表当前口径的分类结果。

原位置：/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/06_reclassify_taxonomy_v3

恢复：确认原位置不存在后，将同级 06_reclassify_taxonomy_v3 目录移回原位置。
完整性：移动前后逐文件 SHA-256 与目录、符号链接清单一致；见同级 manifest.json。
