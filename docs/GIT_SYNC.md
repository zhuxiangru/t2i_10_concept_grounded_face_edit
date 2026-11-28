# 2026-11-28：仅上传代码

本次同步按用户要求不上传数据文件：所有 JSON/JSONL（含旧样例、标注和 registry 数据）、图片、模型、生成输出和本地凭据留在本机。原来被跟踪的 JSON 已取消跟踪，未删除本地文件。使用旧版 verifier 的 registry 或真实数据测试时，需要另行准备这些本地文件。下文为此前同步策略记录；涉及保留 JSON 的旧说明已被本次策略取代。

# Git 同步与本地数据

本项目按文件用途管理版本：代码、文档、配置模板和少量测试样例进入 Git；
下载数据、生成图片、模型权重、运行输出、缓存和重复快照留在本机。

## 代码不只在 src/

以下 `data/` 子目录也包含需要保留的代码，不能整体忽略 `data/`：

- `data/source_image_download/*/{src,scripts,docs}`：下载程序及使用说明。
- `data/source_instruction_download/source_instruction_coarse_processing/`：解析与指令处理流水线。
- `data/image_pool_sampling/{src,scripts,review}`：采样程序与标注界面源码。

`.gitignore` 排除了各流水线的 `outputs/`、数据产物及批量数据文件。
verifier 的 `data/` 中也有 Python 包和准备脚本，这些目录顶层的 `.py`、`.md`
会保留，例如 v9 的 `src/data/loaders.py` 和 v10 的候选清单构建、校验模块。
标注界面的 HTML 模板被显式保留，生成的 HTML 报告仍被忽略。
小型 schema、registry 和测试样例 JSON 保留在版本控制中。

`rubric_learning_v5` 至 `rubric_learning_v10` 等版本目录保留源码。
版本号较旧不代表没有调用者；只有明确的整目录备份 `snapshots/`、
`_snapshots/`、`_archive_snapshots/` 及压缩包被排除。本次整理未删除本地文件。

## 本地 API 配置

`llm_client/` 和 `llm_clients/` 中的 `config.py`、`model_registry.py`
含本地凭据，被忽略。相邻的 `config.example.py`、`model_registry.example.py`
保留对应配置结构，密钥均替换为 `REPLACE_WITH_YOUR_API_KEY`。

新环境中，在需要使用的模块内复制模板：

```bash
cp config.example.py config.py
cp model_registry.example.py model_registry.py
```

然后在本地填写各模型对应的 API 凭据。不同模型可能使用不同分组的密钥，
不要假定同一个 key 适用于全部模型。已有环境继续使用原配置，无须覆盖。
少量含凭据的旧文档也被忽略，具体路径见根目录 `.gitignore`。

## 第三方依赖

`src/dataset_collection/C_image_processing/07_generate_tgt_image/third_library/pixel-level-image-editing`
是独立的第三方 Git 仓库，通过 `.gitmodules` 保留来源。
包含相应 gitlink 的提交可使用 `git clone --recurse-submodules` 获取，
或克隆后执行 `git submodule update --init --recursive`。

## 恢复已有远端历史后再提交

如果本机 Git 元数据丢失，应先获取远端历史，再比较本地文件；
不要创建无关的首次提交后强推覆盖远端。

2026-10-10 重新初始化本地 Git 并设置 `origin`；2026-10-12 已恢复远端历史，
同步基准为 `424a304`（2026-07-27）。本次同步将当前目录结构接续到该提交，
旧路径、历史快照及本地已不存在的旧工具仍可从之前的提交查看和恢复。

今后再次恢复元数据时，先 `git fetch origin`，确认远端默认分支，再以远端提交建立比较基准。
应分别审查新增、修改、移动和仅在远端存在的文件，尤其是目录重构。
已有远端文件即使匹配 `.gitignore`，仍可能处于已跟踪状态，必须单独检查。
同步应使用普通提交和普通 push，保留原有历史。

本次机器上的候选文件、内容哈希及检查报告位于被忽略的 `.sync-audit/`。
