# 数据集完整性核查与交接规范

整理日期：2026-10-30。适用于接入本项目 A/B/C 流程的所有数据集。
本文定义通用核查要求，以 Pico 的产出和 ImgEdit 的缺图处理作为参考，
以 InterEdit 展示具体提示词和路径填写方式，不代表任何数据集已完成核查。
不能直接沿用示例数据集的数量、子集清单、下载策略或路径转换规则。

## 通用要求与使用方式

对任何数据集，都先核对 metadata → A/01 → A/02 → B/03 → B/04 → 图片下载
→ B/05 的实际覆盖，再判断能否衔接 C/05。逐阶段说明输入、代码入口、输出、
数量、UID 集合、完整性证据与未完成项，不能用单一“完成”覆盖所有环节。

交接时填写数据集名、下载模块、parser key、source_name、source_subset 和图片布局。
单轮/多轮、指令语言、mask/参考图是否需要、哪些子集适用，均依据实际数据确认。
不适用的环节明确标记并说明原因，不强行套用另一数据集的处理规则。

本规范采用的 B/05 约定是：保留全部人相关记录及原字段，缺失或无效的单张图片
在新增本地路径字段中写 null，同一记录中可用的图片仍保留；多轮顺序不变。
是否补下载、是否调用模型、是否清理归档由当前任务授权决定，不能继承其他数据集的决定。

下面的 InterEdit 提示词是填写示例。迁移到其他数据集时，替换专有名称和路径，
保留核查方法；后文“审计中必须区分的口径”和“报告交付”适用于所有数据集。

## 新窗口提示词示例：InterEdit

把下面整段发给新窗口即可：

```text
请检查 InterEdit 从原始 metadata 到 A/01、A/02、B/03、B/04、图片下载、B/05
是否完整，参考 Pico 的实际产出和 ImgEdit 的缺图处理。请先阅读：
~/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/docs/DATASET_COMPLETENESS_HANDOFF.md

项目根目录：~/work/t2i_10_concept_grounded_face_edit
下载模块：data/source_image_download/interedit_download/
A/B 根目录：data/source_instruction_download/source_instruction_coarse_processing/

这次先完成只读核查并生成正式审计报告，不是重新跑整个流水线。
核对实际文件、统计、UID 集合及图片引用；不能只依据 README、日志中的完成标志，
也不能只用总数量相等作为完整性证据。缺少某阶段要明确标记未运行，不能算通过。
不要未经本次任务确认就下载大归档、调用付费模型、覆盖原结果或清理文件。
已有模型标签应复用，不因更换入口或模型名而重算成功数据。

请逐阶段列出输入、入口脚本、输出位置、实测数量、检查证据和未完成项。
先确认真实仓库、版本、metadata 清单、编辑类型和指令语言。
检查原始分片是否齐全、可解压、可解析，sample_id/uid 是否重复；
同一 source_id 多次出现不自动等于多轮，不要仅凭旧的 3000 条采样判断全量关系。

B/03 的 keep/pending、drop、bypass 必须分开。尤其检查中文指令是否进入 bypass：
bypass 是未筛选，不能算成人相关通过，也不能说它已跑完 B/04。
B/04 应覆盖全部 B/03 keep+pending，检查缺标注、错误标签、UID 和指令映射。
最终图片核查范围以全部 B/04 label.is_human_centric == true 的记录为准。

按 uid 保留记录；同图多指令不能按图片名去重掉记录。
根据实际 source_file/target_file/mask_file、source_archive/asset_archive 和 tar
成员路径核对本地图，不要套 Pico 的 URL→ImageID 规则，也不要假定文件名全局唯一。
src、tgt、mask 分开统计需求、现有、有效、缺失；mask 是否必需单独说明。
有效性检查说明做到哪层：存在、非空、大小、可信哈希、格式、像素解码。
有可信回执可复用其证据，但不能把回执存在等同于磁盘文件仍存在。

若 B/05 已有结果，核对其是否保留全部人相关记录，原字段是否完整，路径是否仍有效。
若 B/05 未实现，先报告缺口和建议，不要把“还没跑”写成“缺图已处理”。
后续实现 B/05 时执行如下约定：所有人相关记录都保留；缺失或无效的单张图片
本地路径设 null，同记录已有图片保持真实路径；不替换版本、不丢整组记录。
原 instructions、uid、relation、source_info 和所有 B/04 字段不得改动。
新增本地路径字段，按 B/04 子集组织，不能以下载组的配对清单限定最终记录范围。
若实际存在多轮，保留每轮输入/输出顺序、空上下文轮次及 null 占位。

已有图和 metadata、映射表、计划、回执、缺图日志全部保留。
审计时不删除归档；“不补下载”与“删除同组已有图片”完全不同。
不要把 ImgEdit 的缺图名单、总量或不补下载决定直接套给 InterEdit。

复用现有 A/B 代码，不从头实现一套筛选逻辑。需要补脚本时按阶段归入对应目录，
每阶段一个统一入口处理全部适用子集，不为每个子集写独立脚本。
新增 Bash 放 scripts/，Python 放 src/；脚本头写明命令示例、参数、输入输出、
副作用。执行前台显示百分比，不 nohup、不后台运行。B/04 若另行获准续跑，
复用缓存、每批 20～30 条完整记录，批大小和并发明确区分，不传 temperature=0。

请将审计报告写入 interedit_download/docs/COMPLETENESS_AUDIT.md，
明细写入 interedit_download/outputs/audit/；不要修改既有正式数据产物。
最终回答：哪些子集完成哪些阶段、多少候选已标注、多少记录和图片缺失、
是否可进入 B/05/C/05，以及最小必要后续工作。不要只说“下载完成”。
```

## 阶段输入输出示例：InterEdit

下表阶段职责通用，数据路径以 InterEdit 为例，其他数据集需替换配置与路径。
路径相对项目根。为便于阅读，定义：

- `COARSE = data/source_instruction_download/source_instruction_coarse_processing`
- `A01 = COARSE/A_ingest_and_format/01_inspect_sources`
- `A02 = COARSE/A_ingest_and_format/02_unified_parser`
- `B03 = COARSE/B_instruction_processing/03_filter_instruction_rule`
- `B04 = COARSE/B_instruction_processing/04_filter_instruction_llm`
- `B05 = COARSE/B_instruction_processing/05_post_processing`
- `IE = data/source_image_download/interedit_download`
- `C05 = src/dataset_collection/C_image_processing/05_filter_src_image`
- `LEAF = inter-edit-train/interedit/<实际子集>`

| 环节 | 输入 | 原有入口/实现 | 输出与验收 |
|---|---|---|---|
| metadata 下载 | 上游 manifest、仓库版本及分片清单 | `IE/scripts/download_metadata.sh` | `IE/data/manifest.json`、`data/metadata/*.jsonl.gz`；核对完整分片集合、解压、JSON 和记录数 |
| A/01 字段检查 | metadata；数据源定义共享 `A02/configs/sources_config.py` | `A01/scripts/run_inspect_all.py`、`src/inspect_source.py` | `A01/outputs/inter-edit-train/fields.json` 及 HTML；这是抽样结构检查，不是全量过滤 |
| A/02 统一解析 | metadata 全部分片 | `A02/scripts/run_parser.py --source interedit`、`src/parsers/interedit_parser.py` | `A02/outputs/LEAF/unified_train_dev.jsonl`、`stats.json`；核对原始 sample_id→UID、解析跳过原因和 instructions |
| B/03 规则筛选 | A/02 各子集 unified 文件 | `B03/scripts/run_rule_filter.py --source inter-edit-train` | `B03/outputs/LEAF/hc_keep.jsonl`、`hc_pending.jsonl`、`hc_bypass.jsonl`、`hc_drop_samples.jsonl`、`hc_stats.json` |
| B/04 唯一指令抽取 | B/03 keep + pending | `scripts/run_all_leaves.py` 调用 `extract_unique.py` | `B04/outputs/LEAF/unique_instructions.jsonl`；以原函数的 instruction_key 为准，多轮不拆散 |
| B/04 语义标注 | unique + 共享缓存 | `run_llm_filter.py`、`src/runner.py` | `llm_labeled.jsonl`；成功标签、失败、缺失分开，批次完成不等于全量标注完成 |
| B/04 标签回写 | keep + pending + 唯一标签 | `apply_labels.py` | `hc_labeled.jsonl`、`hc_labeled.jsonl.stats.json`；逐 UID 检查原字段与标签映射 |
| 图片需求计划 | B/04 全部 `is_human_centric == true`；原 metadata 图片/归档引用 | 先盘点 IE 当前实现；未实现就报告 | UID→源图/目标图/mask→归档成员映射；计划、去重图片需求和输入哈希，不硬套 ImgEdit 文件名 |
| 图片下载/提取 | 经确认的图片计划 | 优先现有 IE 下载器；核实实际存在与否 | 通常在 `IE/outputs/`；报告真实布局、回执和缺图。分别核对 src/tgt/mask，不能仅数 tar 文件 |
| B/05 路径整理 | 全部 B/04 人相关记录 + 本地图片 + 完整性证据 | 核查 `B05/src/` 中适配是否存在 | 约定 `B05/outputs/00_resolve_local_path/LEAF/hc_labeled.jsonl`；全部记录保留，新增真实本地路径/缺图 null，输出逐子集统计 |
| C/05 分辨率测量 | B/05 + 图片根目录 + `real_image_ref` | `C05/src/measure_resolution.py` | `C05/outputs/01_resolution_measuring/LEAF/hc_labeled.jsonl`；新增 `real_image_ref_info.size` |
| C/05 美学打分 | 分辨率产物 + 图片 + 模型权重 | `C05/src/score_images.py` | `C05/outputs/02_aesthetic_scoring/LEAF/hc_labeled.jsonl`；新增 `real_image_ref_info.aesthetic_score` |

C/05 本次只核查衔接，不自动运行模型。先确认是否存在 InterEdit 入口、
是否能处理 null 源图。当前 C/05 run.sh 的 01/02 是测量阶段，
不要根据旧 README 擅自添加阈值筛选或认定已经通过图像质量检查。

## 参考 Pico 的范围与限制

- 正式 B/05 示例：`B05/outputs/00_resolve_local_path/pico-banana-400k/pico/{sft,preference,multi-turn}/hc_labeled.jsonl`。
- C/05 示例：`C05/outputs/{01_resolution_measuring,02_aesthetic_scoring}/pico-banana-400k/pico/<子集>/hc_labeled.jsonl`；是否实际完成须读文件核对。
- Pico `real_image_ref` 示例是 `<ImageID>.jpg`，需结合图片根目录；ImgEdit B/05 用绝对路径。必须明确路径基准，不能混用。
- Pico 的 Flickr URL 通过 `data/train-images-boxable-with-rotation.csv` 映射到源图；其他数据集应使用各自的 metadata/归档映射。
- Pico 目标图在 `outputs/target_images/generator/nano-banana/round0/png/`；这不是所有数据集的目录约定。
- Pico README 的覆盖总数、子集数字和多轮粒度需重新对账；旧文档明确说多轮仅下载最终图，中间图未下载。
- 参考 Pico 的字段和组织方式，不继承其旧版“缺图跳过/报错”行为；本规范的 B/05 规则是保留记录并写 null。
- 路径字符串非空不等于文件有效；metadata 写了目标图也不等于下载完成。manifest 路径可能过时，但其 UID/文件映射证据不能随便删除。

## 审计中必须区分的口径

1. 原始记录、解析输出、B/03 候选、B/04 已标注、人相关记录分别计数。
2. `keep + pending + bypass + drop` 应与 B/03 输入对账；drop 文件只存抽样，不能用其行数当全量 drop。
3. B/04 应核对 UID 集合、指令键、失败/缺失和标签合法性，不只比行数。false 是已判定不通过，missing/bypass 是未完成判定。
4. 记录按 UID 唯一，图片可以被多条指令共用。分别统计记录数、唯一源图/目标图/mask 数、完整配对记录数。
5. 归档下载字节进度、归档组完成比例、图片覆盖率、记录完整率是不同指标。
6. 部分归档组失败不等于该组所有图片都不可用；以单张实际文件和可信证据判定。
7. 所有路径映射保留目录层级及准确文件名；禁止 basename 撞名、版本替换和以 tgt 冒充 src。
8. 有多轮时保留整条记录、原顺序及 null 槽位；没有多轮也不要凭 source_id 重复强行造序列。
9. 中英指令的选择要追溯原字段；不能静默翻译、覆盖 instruction 或用英文关键词筛中文后宣称全量完成。
10. 核对 README、代码注释、manifest 和实际 metadata 的数据源、版本是否一致。例如 InterEdit 的 README 指向 `a1557811266/Inter-Edit-Train`，解析器旧注释指向另一个仓库；先查证来源，不能直接更换数据源。
11. B/05 若直接引用下载目录，图片不能删除。只有完整复制并验证新路径后才可能解除依赖；归档清理是另一个明确动作。
12. 不重跑已成功标签，不触碰其他数据集或正在运行的任务；必要修复先在临时输出验证，再按授权更新正式产物。

## 报告交付

主报告建议以每个实际子集为行，列出：原始条数、A/02 输出、B/03 四路、
B/04 候选/已标注/漏标/人相关、所需与有效 src/tgt/mask、完整与不完整记录、
B/05 是否存在/是否覆盖全部、C/05 衔接状态。列出缺文件、未知路径、重复 UID、
输入输出集合差异的明细文件及原因。检查未执行或证据不足的项目明确写“未验证”。
审计结束给出可复核报告路径和后续最小行动，不用一个笼统“完整”代替各环节结论。
