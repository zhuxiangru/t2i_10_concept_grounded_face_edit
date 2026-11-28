# InterEdit 完整性审计

审计日期：2026-10-30。依据 `pico_download/docs/DATASET_COMPLETENESS_HANDOFF.md`，本报告只读核对已有产物；未下载图片归档、未调用模型、未覆盖既有结果。

## 结论

InterEdit **尚未完成 A01、A02、B03、B04、B05 全流程**，不能进入 C/05。更准确地说：metadata、A/02、B/03 的全量记录分流和 B/04 的英文候选标注已存在且集合对账通过；中文记录被 B/03 放入 `bypass`，没有经过 B/04，不能计为人相关筛选完成；图片未下载，B/05 未实现。

## metadata / A

- metadata：**完成**。实际存在 275/275 个 `train-*.jsonl.gz`，全部可 gzip/JSON 读取，共 1,099,964 条；sample_id 无重复，610,186 个 source_id；四类为 Add 312,325、Local 408,044、Remove 308,050、Texture 71,545。报告：`outputs/audit/summary.json`。
- A/01：**已运行但仅抽样检查**。`A_ingest_and_format/01_inspect_sources/outputs/inter-edit-train/fields.json` 为 100 条、16 字段，并有 HTML 报告；这不是全量字段验收。抽样字段覆盖率均为 100%。
- A/02：**完成**。四个子集均有 `unified_train_dev.jsonl`，合计 1,099,964 条；每个子集的 UID 无重复，sample_id 集合与 metadata 对齐，原始字段和 source/target 映射核对无差异，均按 single 关系保留。

## B

各子集 B/03 / B/04 数量如下；`drop_samples` 只有每个 reason 的 200 条抽样，`drop_inferred` 才是按全量对账推得的 drop 数。

| 子集 | B/03 输入 | pending | bypass(中文) | drop(全量推得) | B/04 候选 | 已标注 | 人相关 |
|---|---:|---:|---:|---:|---:|---:|---:|
| add | 312,325 | 34,015 | 156,573 | 121,737 | 34,015 | 34,015 | 16,791 |
| local | 408,044 | 34,437 | 247,194 | 126,413 | 34,437 | 34,437 | 22,050 |
| remove | 308,050 | 18,256 | 184,200 | 105,594 | 18,256 | 18,256 | 13,700 |
| texture | 71,545 | 6,779 | 36,107 | 28,659 | 6,779 | 6,779 | 1,950 |
| **合计** | **1,099,964** | **93,487** | **624,074** | **382,403** | **93,487** | **93,487** | **54,491** |

- B/03：**分流完成，但全量人筛选未完成**。四路数量与 `hc_stats.json` 对账；`keep=0`，英文命中均为 pending。624,074 条中文指令以 `cjk_not_filterable` bypass，bypass 是未筛选，不能当作通过或 B/04 已完成。
- B/04：**对 B/03 keep+pending 的英文候选完成**。唯一指令、LLM 标签、回写文件均存在；93,487 条候选无漏标、无多余 UID、无重复 UID、标签结构有效，映射核对通过。B/04 不覆盖 bypass，因此不是全量完成。

## 图片、B/05、C/05

- 图片需求/下载：**未发现运行产物**。审计前 `interedit_download/outputs/` 为空，本次仅新增 audit 目录；未发现 source/target/mask 本地文件或归档下载回执。对已判为人相关的 54,491 条记录，按 metadata 的 archive/member 引用统计，各子集内去重后相加为 src 53,801、tgt 54,491、mask 54,491；src 跨子集可能共享，不能将此和称为全局唯一数。模块目录内现有/有效图片均为 0，完整配对记录为 0，54,491 条均缺图片。未搜索外部磁盘；无文件可做格式、哈希或像素解码验证。mask 是否为下游必需输入尚待明确，本次独立统计而不忽略。
- B/05：**未运行/无 InterEdit 适配**。没有 `B_instruction_processing/05_post_processing/outputs/.../inter-edit-train` 产物；现有 `run.sh` 明确只支持 pico/gie，并注明 imgedit/interedit 图片尚未下载。不能把缺图写成已处理的 null 路径。
- C/05：**不可衔接**。没有 B/05 输入，也没有 InterEdit 的 C/05 分辨率或美学产物。

## 最小后续工作

1. 对 624,074 条 bypass 中文记录按授权补做可用的人相关判定，并将其与现有 B/04 结果合并核对。
2. 以全部 B/04 `label.is_human_centric == true` 记录建立 source/target/mask 计划，按 archive/member 分别下载或提取并做存在、非空、格式/像素解码校验。
3. 实现并运行 InterEdit 的 B/05 路径整理：保留全部人相关记录，单张缺失路径写 null，保留原字段和 UID；之后才可评估 C/05。

## 证据与限制

审计入口为 `src/audit_completeness.py`，运行命令 `python3 interedit_download/src/audit_completeness.py`，输出 `outputs/audit/summary.json`。逐记录比较使用排序后的完整 JSON SHA-256；原 metadata 与 A/02 source_info 比较时补入读取器记录的 `_shard_file`。B/03 已落盘的 pending/bypass/drop 抽样均核对 UID 和原字段，无重叠；未重放规则函数，因此全量 drop 的逐 UID 判定尚未独立验证，其总数由 A/02 减去 keep/pending/bypass 推得并与统计相符。B/04 使用既有 `instruction_key` 和 `validate_label`；各子集唯一指令数为 15,771、20,008、4,567、3,964，全部有有效标签，原记录字段保留、标签回写一致；这是结构及映射验证，不代表人工复核模型判断准确率。

现有下载脚本指向 `a1557811266/Inter-Edit-Train/resolve/main`，README 与 manifest 一致；未固定 commit SHA，也未联网核对远端版本，故具体上游快照版本未验证。解析器注释指向 `shuhongz/inter-edit` 且基于旧 3,000 条样本称 source_id 一一对应，均与现有下载证据/全量 source_id 数不符；本次未改代码。同 source_id 重复不能据此重建多轮，当前 metadata/解析产物没有轮序链证明。

阶段入口：A/01 `scripts/run_inspect_all.py`，A/02 `scripts/run_parser.py --source interedit`，B/03 `scripts/run_rule_filter.py --source inter-edit-train`，B/04 `scripts/run_all_leaves.py` 调用唯一指令抽取、模型标注及标签回写。A/B 路径均相对 `data/source_instruction_download/source_instruction_coarse_processing/`；各阶段现有输出按 `inter-edit-train/interedit/{add,local,remove,texture}` 组织。B/05 的 InterEdit 适配、C/05 的 InterEdit 入口及 null 兼容性尚未实现或验证。
