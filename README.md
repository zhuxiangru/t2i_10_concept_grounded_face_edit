# t2i_10_concept_grounded_face_edit

Concept-Grounded Fine-Grained Face Editing：人像编辑数据采集、候选图生成与编辑质量评估。

## 目录入口

| 目录 | 内容 |
| --- | --- |
| [src/dataset_collection](src/dataset_collection/README.md) | 图像过滤、指令匹配、目标图生成与数据增强 |
| [data/source_image_download](data/source_image_download) | 各数据源的下载脚本与说明 |
| [data/source_instruction_download/source_instruction_coarse_processing](data/source_instruction_download/source_instruction_coarse_processing) | 原始指令解析与筛选流水线 |
| [data/image_pool_sampling](data/image_pool_sampling/README.md) | 候选池采样与标注工具 |
| [src/verifier_skill_refinement/sampling_and_filter](src/verifier_skill_refinement/sampling_and_filter) | verifier 各版本及对照基线 |
| [rubric_learning_v10](src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v10/README.md) | 原子问题生成、候选评审、报告和人工标注 |
| [docs](docs) | 研究方案、方法说明与历史记录 |

`data/` 也包含维护中的源码。Git 保留这些源码和少量测试样例，忽略下载数据、
生成图像、模型权重、运行结果和本地备份。各历史 verifier 版本的源码继续保留；
部分流水线使用 v6，具体入口以相应模块说明和脚本为准。

## 获取代码与配置

```bash
git clone --recurse-submodules https://github.com/zhuxiangru/t2i_10_concept_grounded_face_edit.git
cd t2i_10_concept_grounded_face_edit
```

运行具体模块前，按其文档安装依赖并配置本地数据路径。需要 API 的模块提供
`config.example.py` 和 `model_registry.example.py`；复制为相邻的 `config.py`
和 `model_registry.py`，填入自己的凭据。实际密钥配置不进入 Git。

完整的代码、数据和配置管理说明见 [docs/GIT_SYNC.md](docs/GIT_SYNC.md)。
