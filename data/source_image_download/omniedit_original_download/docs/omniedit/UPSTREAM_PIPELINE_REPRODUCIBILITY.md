# A01–B05 上游流程与复现边界

## 结论

本次 OmniEdit 图片下载使用了 A01、A02、B03、B04、B05 已经产生的上游文件，并对输入集合、UID、路径引用和数量做了核对。下载阶段没有重新运行 A01、A02、B03、B04 或 B05 的模型/规则流程。因此，准确的描述是：**上游筛选和后处理已有产物被复用；原版图片下载和最终图像校验已重新执行并完成。**

这不意味着结果无法复现。可以从冻结的 B04 输入、旧 TSV 对账、固定的 OmniEdit revision、下载代码和运行参数重新得到本次下载清单及 372,812 张原版图片。不能把本次记录表述为“在本次下载中重新运行了完整 A01–B05 流程”，也不能仅凭已有 B05 输出声称 C05 已经使用了新下载的原版图。

## 各阶段记录

| 阶段 | 本项目使用的产物 | 本次动作 | 复现状态 |
|---|---|---|---|
| A01 来源检查 | A01 的来源检查/字段说明和 GIE 原始来源记录 | 阅读并核对来源范围；未重新跑检查程序 | 上游产物可追溯；重新执行需使用 A01 目录代码和原始输入 |
| A02 统一解析 | A02 的统一解析结果及 schema | 未修改解析记录；用其上游关系理解 B04 输入 | 上游产物可追溯；重新执行需使用 A02 脚本、配置和原始数据 |
| B03 规则筛选 | `B_instruction_processing/03_filter_instruction_rule` 的规则结果及统计 | 未重新运行规则；通过 UID/数量与 B04 输入关系核对 | 上游产物可追溯；重新执行需固定规则代码和输入哈希 |
| B04 LLM 筛选 | `04_filter_instruction_llm/outputs/gpt-image-edit-1.5m/omniedit/{original,rewrite,complex}/hc_labeled.jsonl` | 直接读取 `label.is_human_centric == true`，保存完整记录并冻结 SHA-256 | 本次范围可复现；重新跑 LLM 可能因模型、提示词或服务版本产生差异 |
| B05 后处理 | `05_post_processing/outputs/00_resolve_local_path/gpt-image-edit-1.5m/omniedit/{original,rewrite,complex}/hc_labeled.jsonl` | 核对其存在和字段；没有把旧 `real_image_ref` 直接接到新原版图片 | B05 产物可追溯；要给 C05 用新原版图，需重新生成 OmniEdit 专用衔接表 |
| 原版图片下载 | 官方 OmniEdit train Parquet | 固定 revision，定位 ID，提取原始 SRC/TGT bytes，解码、哈希、原子落盘 | 已完成，可按冻结计划和代码恢复/审计 |

## 冻结的可复现输入

- B04 的三个 `hc_labeled.jsonl` 文件和旧 `omniedit.tsv` 的 SHA-256 在 `data/omniedit/plans/frozen_plan.json`。
- 该计划还保存官方数据集 revision、571 个 train 分片的文件长度和 LFS SHA-256。
- `data/omniedit/manifests/gie_cases.jsonl` 保存按 GIE UID 的完整 B04 原记录、输入文件和行号；`image_requests.jsonl` 保存按 OmniEdit ID 去重后的双侧请求和全部关联 UID。
- `outputs/manifests/omniedit_original/omniedit_pairs.jsonl` 保存官方 task、原版评分/指令原文、分片行位置、两侧路径、格式、尺寸、大小和 SHA-256；`case_image_links.jsonl` 保存每个 GIE UID 到两侧图片的关联。
- `outputs/manifests/omniedit_original/run_summary.json` 最终记录 186,406 对、228,278 case、372,812 张图片、缺失 ID 为 0、`complete=true`。

## 重现本次下载结果

1. 校验 `data/omniedit/plans/frozen_plan.json` 及其输入文件哈希。
2. 使用固定 revision 的官方 train 文件列表，运行 `src/omniedit/download_original_pairs.py index` 建立 ID 到分片/行组的索引。
3. 运行 `src/omniedit/download_original_pairs.py batch`，它会从 `outputs/state/omniedit_original/download.sqlite` 恢复已完成的单侧和分片，不覆盖哈希一致的图片。
4. 运行 `src/omniedit/audit_original_pairs.py --verify-files` 检查正式图片；需要重写派生 manifest 时再加 `--export`。

完整 A01–B05 的重新执行还需要分别按各阶段文档运行上游脚本，并固定原始输入、代码版本、规则版本、LLM 模型/提示词和服务响应。下载结果本身不依赖重新调用 B04 LLM；它只依赖冻结后的 B04 记录。

## C05 使用本次原版图片的条件

C05 可以复用 B05 的“本地图片引用 + 可用性”接口，但需要使用针对 OmniEdit 新目录生成的输入。正式图路径是 `outputs/source_images/omniedit_original/` 和 `outputs/target_images/omniedit_original/`；应按 case 的自然原图侧选择对应 `src_path` 或 `tgt_path`，同时保留官方两侧和 `instruction_pair_status=unverified`。现有 B05 的旧 `real_image_ref` 文件名不能直接替代这一步。

当前衔接输入已生成：`outputs/manifests/omniedit_original/real_image_links.jsonl`。它按 GIE UID 保留一条记录，包含 `real_image_side`、`real_image_ref`、两侧路径、官方 task、选择依据和 `category_status`。其中官方 swap 统一选择 TGT，并标记 `unresolved_within_official_swap`；Addition、Removal、Style 分别使用 TGT、SRC、SRC。该文件不是新的筛选结果，也没有修改 B04/B05 或官方 SRC/TGT。

为适配现有 C05 的输入约定，已生成 `B05 outputs/00_resolve_local_path/omniedit_original/{original,rewrite,complex}/hc_labeled.jsonl`。这些文件保留完整 B04 记录，并补充 C05 所需的 `real_image_ref`；图片根目录应设为 `omniedit_original_download/`。已用 3 条真实记录运行 C05 `measure_resolution` 冒烟测试，路径、字段和图片读取均通过。运行入口为：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/src/dataset_collection/C_image_processing/05_filter_src_image
bash scripts/run.sh omniedit_original all
```

该入口会对 original、rewrite、complex 依次执行 C05 分辨率测量和美学评分，输出到 C05 模块自己的 `outputs/01_resolution_measuring/omniedit_original/` 和 `outputs/02_aesthetic_scoring/omniedit_original/`。它不会修改 B05 原文件、官方 SRC/TGT 或复制图片。运行前需要准备 C05 的 `imgqual` 环境和模型权重；C05 评分完成后再由后续选择阶段按阈值筛选。
