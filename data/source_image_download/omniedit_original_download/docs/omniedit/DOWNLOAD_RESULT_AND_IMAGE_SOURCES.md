# OmniEdit 原版图片下载成果与目录说明

本页记录 2026-11-05 完成的原版 OmniEdit 双侧图片下载。以下相对路径均从 `omniedit_original_download/` 起算。正式图片的来源是 `TIGER-Lab/OmniEdit-Filtered-1.2M` 固定 revision `82455c6cd66db7f0e5bfce8d7a236441af59d6df` 的 **train Parquet 原始图片 bytes**。GIE 提供 case 范围和指令；本次没有用 GIE 的 GPT-Image-1 图片替代原版图片。

## 最终成果

| 项目 | 结果 |
|---|---:|
| GIE B04 人物相关 case | 361,594 |
| 排除 Attribute / Environment Modification | 133,316 |
| 保留 GIE case | 228,278 |
| 唯一 OmniEdit ID / 图对 | 186,406 |
| 原版 SRC + TGT 图片 | 372,812 |
| 官方 train 分片已索引 | 571 / 571 |
| 未定位 ID、未完成图对 | 0、0 |
| 两侧图片原始 bytes 合计 | 400,459,066,316 bytes，约 400.46 GB（十进制） |

每个 GIE UID 保留单独的指令、分支和 B04 标签；多个 UID 可以引用同一个 OmniEdit ID，图片只保存一次。original、rewrite、complex 分支分别保留 175,018、13,291、39,969 个 case。唯一 ID 前缀分别为 add 62,416、remove 48,778、swap joint mask 57,845、swap rand mask 16,607、style 760；官方 `task=swap` 合计 74,452 对。所有 case 与图对关联已建立，`instruction_pair_status=unverified` 表示**尚未验证 GIE 指令与原版图对的语义匹配**，不是下载失败。

最终计数以 `outputs/manifests/omniedit_original/run_summary.json` 和 `outputs/state/omniedit_original/pipeline_status.json` 为准，二者记录 `complete=true`。数据库记录 372,812 个 `verified` 单侧条目，`outputs/manifests/omniedit_original/missing_ids.json` 为 `[]`。完成状态来自下载时逐张完整解码、大小及 SHA-256 校验和最终对账；此次文档整理没有再对 400 GB 图片逐张重读哈希。

## 图片目录及性质

| 目录 | 图片来源和用途 | 能否当作正式原版图 |
|---|---|---|
| `outputs/source_images/omniedit_original/<task>/<id>.<格式>` | 官方 Parquet `src_img` 原始 bytes；186,406 张，保留官方 SRC 角色 | 是 |
| `outputs/target_images/omniedit_original/<task>/<id>.<格式>` | 同一 ID 的官方 Parquet `edited_img` 原始 bytes；186,406 张，保留官方 TGT 角色 | 是 |
| `outputs/review/omniedit_original/sample_review/` | 早期六种官方标签及背景候选的少量对照图，通过官方 Viewer/rows 接口取得，另有网页、缓存和清单 | 否，预览接口返回的编码未证明与 Parquet 原始 bytes 相同；其中也有正式范围排除的类别 |
| `outputs/review/omniedit_original/expanded_review/` | 后续 Style、Replacement 等来源探索样本及记录，属于人工审核材料 | 否 |
| `outputs/review/omniedit_original/background_review/` | 额外背景候选审核对照图 | 否 |
| `outputs/review/omniedit_original/swap_review_more/` | 后续背景候选与 Replacement 审核对照图、用户取图侧决定 | 否 |
| `outputs/source_images/omniedit_original/`、`outputs/target_images/omniedit_original/` | 旧恢复布局残留；当前前者只有 notebook checkpoint 清单，后者为空 | 否；不能据目录名认作本次原版图片 |
| `outputs/unknown/` | 旧共用下载留下的未归类 GIE 图片 | 否 |

正式目录按官方 `task` 分为 `addition`、`removal`、`swap`、`style`，文件名以 OmniEdit ID 为主键，后缀取实际解码格式（可含 MPO），不重新编码。两侧同 ID 相互配对。`source_images` / `target_images` **仅表示发布版字段**；目录名不能证明某侧是自然采集照片，也不能证明 GIE 指令与该图对相配。

HQ-Edit、UltraEdit 保持停用。本次正式下载未从这两个子集取图。GIE 历史清单在同级 `gpt_image_1_5m_download/outputs/manifests/`：旧 UltraEdit 路径记录位于 `ultraedit/gie_ultraedit_oi_nonpico_path_records/`，原共用清单已按 dataset 拆分成 `omniedit/source_manifest.jsonl` 和 `ultraedit/source_manifest.jsonl`，全部记录保留。它们与本目录原版双侧下载的最终清单分别管理。

## 自然原图侧与证据边界

项目此前人工审核采用 Addition 的原版 TGT、Removal 的 SRC、Style 的 SRC、已审核背景候选的 TGT、Object Replacement 的 TGT。正式下载仍固定保存官方 SRC/TGT 两侧，不因自然原图侧选择而交换字段。

`outputs/manifests/omniedit_original/omniedit_pairs.jsonl` 的 `project_preferred_original_side`、`provenance_basis` 是单独的项目判断。未逐张审核的记录属于**类别推断**，不能当作每张都是自然照片的证明；尤其官方 `swap` 混有物体替换和背景/场景候选，joint/rand mask 前缀也不能区分二者。审核决定原文见 `outputs/review/omniedit_original/swap_review_more/` 中的 `background_provenance_decisions.jsonl` 和 `replacement_provenance_decisions.jsonl`。`sc_reasoning`、`pq_reasoning` 是官方原文，可能与指令方向冲突，未被本地修正。后续还需照片筛选与 GIE 指令配对验收。

## B05 与 C05 的衔接

B05 的通用设计是给 C05 提供本地图片引用和可用性结果：B05 读取 B04 的 `hc_labeled.jsonl`，按自然图侧选择规则生成 `real_image_ref`，C05 再把这个相对引用接到同一个图片根目录上。对于 ImgEdit 的 B05 输出，这种衔接由其 `IMGEDIT.md` 约定支持。

当前 OmniEdit 的 B05 文件不能直接作为本次 C05 输入使用。现有文件位于源指令处理目录的 B05 `00_resolve_local_path/gpt-image-edit-1.5m/omniedit/{original,rewrite,complex}/hc_labeled.jsonl`，其中示例记录只有类似 `real_image_ref: task_obj_add_205558.jpg` 的旧字段，没有正式双侧下载 manifest 中的 `src_path` / `tgt_path`，也没有指向 `outputs/source_images/omniedit_original/` 和 `outputs/target_images/omniedit_original/` 的新路径。它属于旧 GIE 图片布局的 B05 产物，不能直接证明 C05 会读取本次原版 OmniEdit 图片。

要让 C05 使用本次原版图片，需要先生成 OmniEdit 专用的衔接表：按 `gie_uid` 读取 `outputs/manifests/omniedit_original/case_image_links.jsonl`，按项目自然原图侧和人工审核决定选择 `src_path` 或 `tgt_path`，同时保留两侧路径、原始 GIE 指令、官方 task 和 `instruction_pair_status=unverified`。然后把 C05 的图片根目录设为项目根 `omniedit_original_download/`，或使用绝对路径适配器。不能只把旧 B05 的 `real_image_ref` 文件名改名后继续使用。

已按当前项目规则生成 `outputs/manifests/omniedit_original/real_image_links.jsonl`，共 228,278 条 GIE case，228,278 个 UID 和 186,406 个唯一 OmniEdit ID，所有 `real_image_ref`、`src_path`、`tgt_path` 都已核对存在。选择规则为：Object Addition → TGT（62,416 case）；Object Removal → SRC（50,409 case）；Style Transfer → SRC（760 case）；官方 `task=swap` → TGT（114,693 case）。最后一类统一标记 `category_status=unresolved_within_official_swap`，因为发布元数据不能进一步区分 Object Replacement 和 Background Swap；这不影响按用户确认的 TGT 规则提供 C05 输入。汇总在同目录的 `real_image_links.summary.json`。

随后已生成 C05 适配输入 `B05 outputs/00_resolve_local_path/omniedit_original/{original,rewrite,complex}/hc_labeled.jsonl`。它保留每条 B04 case 的原字段和指令，只增加 `omni_edit_id`、官方 task、`real_image_ref`、两侧路径、自然侧选择依据及 `instruction_pair_status`。C05 使用项目根作为图片根目录即可读取这些相对路径；3 条真实记录的分辨率测量冒烟测试已通过。

## 下载过程与异常

1. 从 B04 `hc_labeled.jsonl` 的三个分支读取最终 `label.is_human_centric=true` 的完整 case，对照旧 TSV UID 集合，排除 Attribute / Environment Modification，冻结三个输入文件和 TSV 的 SHA-256、case 表、唯一 ID 请求表及官方 revision。范围数量与先前审计完全一致。
2. 读取固定 revision 的官方文件列表，只处理 train 的 571 个 Parquet 分片（编号 0–570）。通过 HTTP Range 读取 Parquet 元数据和 ID/task 列建立轻量索引；累计索引传输 46,152,244 bytes，186,406 个目标 ID 全部定位。索引传输量**不包含**后续整分片图片下载流量。
3. 先下载并验收 100 对 / 200 张真实 Parquet 图片，覆盖五个保留 ID 前缀、三个 GIE 分支和一图关联多个 UID 的情形；试样 bytes 合计 229,424,144。验证重跑去重、只补单侧、中断恢复、解码和哈希。验收记录在 `data/omniedit/plans/pilot_acceptance.json`。
4. 按分片下载和提取两侧，默认一次提取一个分片、预取一个分片。分片固定 revision，检查长度与官方 LFS SHA-256；图片先写临时文件，完整解码并计算 SHA-256 后原子落盘。目录曾从 `outputs/omniedit/original_pairs/` 整理到本页的两个正式目录，已有文件原位移动，状态中的路径同步更新；迁移记录在 `data/omniedit/plans/layout_migration.json`。
5. 早期有 92 条 `Unsupported actual format MPO` 提取错误；下载器补充 MPO 识别后重试成功。`outputs/manifests/omniedit_original/download_errors.jsonl` 保留历史错误，**不代表目前还有 92 张失败**。最终缺失 ID 为 0、未完成图对为 0。

## 清单与状态文件

- `data/omniedit/plans/frozen_plan.json`：冻结输入哈希、官方 revision、分片清单及范围计数。
- `data/omniedit/manifests/gie_cases.jsonl`：按 GIE UID 保存完整 B04 记录和指令；`image_requests.jsonl`：按 OmniEdit ID 保存全部关联 UID；`excluded_cases.jsonl`：排除的 case。
- `outputs/manifests/omniedit_original/omniedit_pairs.jsonl`：按 OmniEdit ID 保存官方 task、原版指令/评分原文、分片位置、SRC/TGT 路径、格式、尺寸、大小、SHA-256 和来源判断。`case_image_links.jsonl`：逐 GIE UID 的两侧路径及未验证指令状态。
- `outputs/state/omniedit_original/download.sqlite`：下载器的断点和逐侧校验记录，**不是图片文件夹**；`logs/omniedit/original_pairs_download.log`、`original_pairs_pipeline.log`：执行日志。
- `docs/omniedit/DOWNLOAD_PLAN.md`：当初的范围和下载规则；`docs/SOURCE_IMAGE_PROVENANCE_DECISION.md`：来源审核裁决与证据限制。
