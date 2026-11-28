# 来自 07 的历史实现

本目录保留旧图片生成、筛选、反向指令复核和预览代码，供追溯，不作为当前入口。

- `src/old_01_reuse_existing_targets.py`、`old_02_generate_and_select_best.py`、`old_02_select_target.py`：旧生成和筛选流程。
- `src/old_03_verify_on_target.py`、`src/verify_prompts.py`：旧反向指令复核流程。
- `src/preview_pairs.py`、`scripts/preview.sh`：旧格式训练对预览。
- `scripts/old_run.sh`、`docs/` 及编辑器副本：旧运行方式、变更说明和指令方向说明。

当前图片流程在 07 的 01/02/03；当前反向指令入口为 [judge_and_fix_reverse.py](../../src/judge_and_fix_reverse.py)，使用说明见 [08 README](../../README.md)。

归档文件保持原内容，旧导入、命令和路径可能失效；不补齐旧依赖，也不重新启用旧流水线。历史数据与模型凭证没有迁入本归档。
