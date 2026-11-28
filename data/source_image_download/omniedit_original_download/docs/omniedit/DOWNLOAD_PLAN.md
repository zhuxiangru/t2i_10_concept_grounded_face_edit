# 原版 OmniEdit 双侧图片下载计划（规则确认版）

状态（2026-11-06）：正式清单冻结、双侧下载、全量索引和最终对账均已完成。成果见 [下载成果与图片来源说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)；最新对账位于 `../../outputs/manifests/omniedit_original/run_summary.json`。下载验收覆盖范围、原始图片、元数据和 case 关联完整性；GIE 指令与原版图片的语义匹配仍待后续验收。

## 已确认的范围

用户要求：case 和指令沿用 GIE，经 A01、A02、B03、B04 流程处理后保留的 case；图片来自原版 `TIGER-Lab/OmniEdit-Filtered-1.2M`，SRC/TGT 同时下载。不是下载整个 OmniEdit，也不是下载 GIE 的 GPT-Image-1 目标图。

A01 为来源检查，A02 为统一解析；实际筛选包含 B03 规则处理和 B04 LLM 标注。最终准入依据为 B04 的 `label.is_human_centric == true`，不能仅判断存在 hc_labeled 文件，也不能用历史 `hc_verdict=pending` 字段替代最终 label。此次已核对生成器路径、B04 上游流程说明和最终 UID 一致性，未重新逐条审计 A01 到 B03 的全部中间记录。

输入目录：`data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/04_filter_instruction_llm/outputs/gpt-image-edit-1.5m/omniedit/{original,rewrite,complex}/hc_labeled.jsonl`（相对项目根 t2i_10_concept_grounded_face_edit）。

## 本地范围核验

2026-11-04 核对结果，见 `../data/plans/gie_scope_audit.json`：

| GIE 分支 | B04 人物相关 case | 排除属性/环境后 case |
|---|---:|---:|
| original | 250,772 | 175,018 |
| rewrite | 17,616 | 13,291 |
| complex | 93,206 | 39,969 |
| 合计 | 361,594 | 228,278 |

旧 `omniedit/data/need_ids/omniedit.tsv` 的 UID 集合与 B04 通过集合完全一致，双向差集均为 0。旧 TSV 只作为范围校验；完整 case 表从 B04 读取，避免丢失指令、标签和 GIE 分支。

去重后预期 186,406 个 OmniEdit ID，双侧共 372,812 个图片文件。此为本地清单预期，不保证这些 ID 都能在上游定位；须通过官方索引核实。

| ID 前缀分类 | 唯一图片对 |
|---|---:|
| task_obj_add | 62,416 |
| task_obj_remove | 48,778 |
| task_obj_swap_joint_mask | 57,845 |
| task_obj_swap_rand_mask | 16,607 |
| task_style | 760 |

先按已知前缀排除 task_attr_mod_*、task_env_*，上游匹配后再以官方 task 复核。未知 ID/标签单列，不静默归类。背景候选与 replacement 均可能属于官方 swap，不能从 joint/rand mask 前缀直接拆分背景类别。

## case、指令与图片的关系

- 保留 GIE `uid`、`source_subset`、完整 `instructions`、原始 src/tgt ref、B04 label 和输入文件定位信息。
- 从 ref basename 解析 `omni_edit_id`，与原版官方 ID 精确关联；不靠相似图匹配，不借用同名 GIE output。
- 原版 `src_img` 固定存为 SRC，`edited_img` 固定存为 TGT，保留官方 `task`、`edited_prompt_list`、评分及 reasoning。
- case 表按 GIE UID 保存；图片表按 OmniEdit ID 保存。一对图可被 original/rewrite/complex 多个 case 引用，不复制图片、不合并不同指令。
- 自然原图侧另存：Addition / Replacement / 已审核背景候选选 TGT；Removal / Style 选 SRC；证据等级区分人工审核记录与类别推断。下载两侧不等于认为两侧都是自然图像。

**GIE 指令配原版图片不是天然正确的编辑三元组。** GIE complex 可能新增多个编辑动作，原版 TGT 未必实现；rewrite/original 也不能仅凭同 ID 宣称语义一致。保留 GIE 指令不改写，另存原版指令用于验收。初始 `instruction_pair_status=unverified`，复核后标 compatible / incompatible / needs_review。后续指令验收可优先检查 complex，下载阶段统一保持 unverified，不执行语义筛选、不据此删除 case 或图片。

取自然 TGT 作为后续新任务的输入时，不能直接沿用旧 GIE 编辑指令；图片库关联与有效训练三元组须分开管理。本计划下载全部符合范围的双侧图片，并不自动把未验收的组合投入编辑训练。

## 落盘布局（均相对 `omniedit_original_download/`）

```text
data/omniedit/plans/                # 范围审计、固定输入版本与执行计划
data/omniedit/manifests/gie_cases.jsonl # case 与 GIE 指令、筛选标签、OmniEdit ID
outputs/source_images/omniedit_original/<task>/<id>.<实际格式>  # 原版 src_img
outputs/target_images/omniedit_original/<task>/<id>.<实际格式>  # 原版 edited_img
outputs/manifests/omniedit_original/omniedit_pairs.jsonl
outputs/manifests/omniedit_original/download_errors.jsonl
outputs/state/omniedit_original/download.sqlite # 下载进度和逐侧状态，支持恢复
# 后续指令验收表由后续阶段生成，不是本次下载产物
logs/omniedit/original_pairs_download.log
```

原版 SRC 与 TGT 分别存入 `outputs/source_images/omniedit_original/` 和 `outputs/target_images/omniedit_original/`，各自按 `<task>/<omni_edit_id>.<实际格式>` 保存。历史 GIE 图片仍位于 `outputs/source_images/omniedit/`、`outputs/target_images/omniedit/`，不得混放。路径中的 source/target 仅表示官方 `src_img` / `edited_img` 字段角色；项目认定的自然原图侧另存元数据，不交换字段。正式下载提取 Parquet 内原始 bytes，不把 Viewer 缩略图当正式资产。文件后缀按实际编码确定，不重新编码。

供后续 C05 使用的自然图引用见 `outputs/manifests/omniedit_original/real_image_links.jsonl`：Addition 取 TGT，Removal 取 SRC，Style 取 SRC，官方 task=swap 取 TGT。swap 内部的 Replacement/Background 类别仍未从发布字段可靠拆分，记录为 unresolved；Attribute / Environment Modification 已排除，不进入本次正式图片和自然图引用清单。

## 执行阶段

1. **冻结清单与上游版本**：记录三个 B04 文件及 TSV 的 SHA-256；产生 case 表、唯一 ID 表与排除表；固定 Hugging Face revision。验证 UID、src/tgt basename 一致性，异常单列。
2. **获取官方分片清单及轻量索引**：以仓库实际文件列表为准，核对 571 个 train 分片（0–570），不复用旧脚本 572 的错误上限；默认仅 train。通过 Parquet footer/列投影与 HTTP range（若支持）读取 omni_edit_id、task 等轻量列，建立 ID → shard/row_group 映射。限制实际读取字节，不能把流式 API 当成自动省流量。缺失 ID 单列，不默默从 dev 补入。
3. **小规模验收**：从 GIE 清单内选择约 100 个保留 ID，覆盖 add/remove/style/swap 及 GIE 三分支；提取两侧，核对原始字节、图片解码、角色及 case 关联；中断重跑确认不重复落盘。此处不是重新调用筛选模型。
4. **批量提取**：每个所需分片只下载一次，抽取所有命中 ID 的 src_img、edited_img 和元数据。优先稳定的整分片临时下载方案，约 1–2 个分片并行；成功解码、哈希和 manifest 持久化后才删除临时分片。失败保留状态，可重试，失败分片不得标完成。
5. **生成 case—图片关联**：为全部 GIE UID 关联唯一 OmniEdit ID 和两侧本地路径，保留 GIE 指令和原版指令。自然侧按既有项目裁决另存证据来源；不覆盖字段、不自动交换图片。全部 instruction_pair_status 保持 unverified；语义匹配验收在本次下载范围之外。
6. **完成对账**：预期唯一 ID、已找到 ID、双侧完整 ID、缺失/损坏 ID、排除数分别报告；每个 UID 可解析到两侧路径；图片数与唯一 ID 对账；不能仅凭 DONE 或文件数量判断成功。

## 可执行的数据契约

以下数据契约已由冻结清单、正式 manifest 和下载状态实现。

| 产物 | 主键 | 必须保留的信息 |
|---|---|---|
| gie_cases.jsonl | gie_uid | GIE 原记录（含 instructions、source_subset、label、原图引用）；omni_edit_id；输入文件和行号；instruction_pair_status=unverified |
| image_requests.jsonl | omni_edit_id | 请求两侧 src/tgt；全部关联 gie_uid；旧引用；类别推断仅为提示 |
| omniedit_pairs.jsonl | dataset_revision + split + omni_edit_id | 官方 task、指令、全部评分及 reasoning；分片/行组/行号；SRC/TGT 路径、SHA-256、字节数、实际格式、宽高、下载状态 |
| case_image_links.jsonl | gie_uid | omni_edit_id、src_path、tgt_path、关联状态；不据此推断指令匹配 |
| excluded_cases.jsonl / unresolved_cases.jsonl | gie_uid | 明确排除原因，或缺失/冲突原因；不默默丢弃 |
| run_summary.json | run_id | 输入指纹、上游 revision、范围数量、成功/失败/缺失统计、字节总量和执行参数 |

图片主键不使用 GIE UID；同一对图可关联多个 case，case 不因共图而去重。若不同 OmniEdit ID 图片内容相同，只记录 hash 相等，不在此阶段跨 ID 合并。官方 task 不等于 GIE 子分类；联合/随机 mask 不是背景类别标签。

自然侧记录可使用 `project_preferred_original_side` 和 `provenance_basis`：已人工审核的 ID 引用审核清单，其余按项目类别规则标为推断，不伪装成逐图审核。该字段不控制双侧下载。

## 下载器及恢复行为

三个入口位于 `src/omniedit/`：`build_original_pair_plan.py` 生成并冻结计划；`download_original_pairs.py` 执行索引、试样或批量下载；`audit_original_pairs.py` 只读对账。运行范围与数量由冻结清单决定，没有在下载中重新运行 A/B 筛选。

- **路径**：输出以固定项目根解析，不依赖调用者 cwd；文件路径使用官方 task 的受控映射和校验后的 ID，源字段原值另存。
- **文件写入**：先写同目录 `.partial`，校验后原子重命名。保留原始编码，不强制 JPEG。完整解码读取像素，另算 SHA-256；格式、宽高从实际图片读取，不只依赖数据集共享 width/height。
- **单侧状态**：pending → writing → verified；错误为 retryable_error / permanent_error。只有双侧 verified 且元数据持久化的 ID 才为 complete。
- **断点**：已 verified 且文件大小、hash 均符合记录的侧跳过；只缺一侧时仅补该侧。分片请求在同一 revision 下断点续传；响应不支持续传时重新获取。分片处理完成后删除的缓存只有发生文件损坏或新增任务时才需重下，不从第一分片重新扫描全部压缩流。
- **并发**：默认 1 个分片提取、最多 1 个分片预取；总缓存最多 2 个分片。单次下载任务用锁避免两个进程同时写同一输出目录。
- **重试**：瞬时网络错误/5xx 有限指数退避；429 遵守 Retry-After，不持续并发重试。达到重试上限记入错误表，其他可独立分片可继续；最后有遗漏则非零退出，不能报全部完成。
- **冲突**：重复官方 ID、src/tgt ID 不一致、同 ID 的不同图片字节或 task 冲突时单列 unresolved，禁止后写覆盖。若原版缺失 ID，不用 GIE 图或 Viewer 图补位。
- **空间**：每次开始分片前检查临时盘和输出盘；预留至少 2 个最大分片加解码缓冲的临时容量，输出盘按试下载估计加 20% 余量。空间不足停止新增下载、保存状态；不得删除正式图片释放空间。
- **缓存清理**：一个分片所有命中项双侧校验且状态提交后才能标完成并清理；失败分片保留可恢复信息。所有清理仅限该任务临时目录。

## 试运行与最终验收

试运行约 100 个唯一 ID，从正式筛选清单选取，覆盖 add/remove/style/swap、joint/rand 前缀以及共享多个 GIE UID 的记录。必要时从多个分片抽取，不能只用最前面分片代替类别覆盖。验证暂停/恢复、单侧缺失补取、重复运行不增加 case 或图片数量，以及官方原始 bytes 与落盘 SHA-256 一致。对照指令仅展示，不作本次完成条件。

最终验收结果：

- 保留 228,278 个唯一 GIE UID，所有 GIE 指令原样保存；其各分支数量与范围审计一致。
- 186,406 个唯一 OmniEdit ID 均在固定 revision 的 train 定位，且 SRC/TGT 完整可解码：共 372,812 个正式图片文件。
- case_image_links 覆盖全部保留 UID，每条两侧均可访问；不存在跨数据集误指向 GIE output。
- 缺失、损坏、映射冲突均为 0 才宣告全量成功。若上游缺失，不降低分母；明确报告部分完成和缺失 ID。
- manifest/state 重建和二次运行均不改变原始指令、角色、图片内容或 case 数量。指令验收状态仍为 unverified 是预期行为。

若正式构建发现当前输入有变化，以新指纹重新出计划并报告数量差异，不静默沿用上述数字。

## 存储与网络

当前检查：工作卷约 14 TB 可用，/tmp 约 655 GB 可用，均为共享环境瞬时值，启动前复查。缓存建议 `/tmp/omniedit_original_pairs/`，限制总占用并设置空间下限。

官方全量数据卡约 2.98 TB。按选定 ID 提取会减少最终落盘量，但若命中遍布大多数分片，下载流量仍可能接近全量；不能按 186,406/1,202,797 比例直接承诺带宽节省。正式容量用试下载的 bytes 估算，Viewer 样本大小不代表原始图片大小。HTTP range 优化需实测再采用。

## 现有代码与实施边界

现有 download_omniedit_parquet*.py 只取 src_img，且默认旧 TSV 目录/分片上限不符合当前方案。应实现独立双侧提取入口，复用稳定部分，不直接启动旧脚本。保留原始评分说明，修复方向问题不通过覆盖上游字段实现。

本文件保留已确认的范围、数据契约和执行要求。实际行为与最终数字见 `ORIGINAL_PAIRS_EXECUTION.md` 和 `DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md`；历史设计阶段的措辞以最终成果文档为准。
