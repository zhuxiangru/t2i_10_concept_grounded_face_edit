# ImgEdit 人相关源图、目标图下载

从已有 B/04 的 `hc_labeled.jsonl` 中选择
`label.is_human_centric == true` 的记录，保留源图、目标图、指令和多轮顺序。
不重跑 A/B，不把文件名中的编辑类型当作 taxonomy。

## 使用

在本目录运行：

```bash
# 生成源图、目标图、配对记录和分片清单；默认使用缓存的远端元数据
bash scripts/download_source_images.sh prepare

# 更新远端清单（联网），下载地址锁定到仓库 commit
REFRESH_REMOTE=1 bash scripts/download_source_images.sh prepare

# 前台下载、校验、选择性提取源图/目标图，核对配对后逐归档清理
bash scripts/download_source_images.sh download

# 查看进度（包含 .partial 实际字节数）
bash scripts/download_source_images.sh status
tail -n 40 logs/image_pairs/manager.log

# 单独处理一个归档：前台运行、两个并行下载
GROUP=action_part1 WORKERS=2 bash scripts/download_source_images.sh download

# 离线测试跨分片读取、选择性提取、续跑和缺图报告
bash scripts/test_download_source_images.sh

# 也可以分别检查下载器、原始 metadata
bash scripts/test_download_source_images.sh unit
bash scripts/test_download_source_images.sh parquet
```

Bash 脚本中直接定义各阶段的执行分支及 Python 命令。
常用配置在脚本顶部：`WORKERS=4`、`GROUP=all`、
`REFRESH_REMOTE=0`，可编辑默认值或按示例通过环境变量覆盖。
下载入口不传参数时执行 `status`；测试入口不传参数时执行 `all`。
用 `help` 查看说明；Bash 入口不接收 Python 的任意透传参数。
下载只支持前台运行，没有 `BACKGROUND` 或 `--background` 选项。
终端约每 4 秒显示各分片百分比、已下载/总大小、速度、预计剩余时间，
并显示 SHA-256 校验进度和提取计数及百分比，
同时写入 `logs/image_pairs/manager.log`。按 Ctrl+C 停止后可用同一命令续传。

`prepare` 读取全部十一个 B/04 子集，记录输入文件 SHA-256；Action 的文件名
通过原始 `action_part*.parquet` 对应到归档，并缓存同一版本的 Multiturn 元数据。
准备阶段不下载图片。
依赖 Python 3.9+、pyarrow（prepare）和 wget（下载）。

## 下载与落盘约定

- 配对任务由 `src/download_image_pairs.py` 执行，复用旧模块的分片下载与 tar 读取功能；统一用 `scripts/download_source_images.sh` 启动。
- 复用 `data/archives/` 中已有的 add_part0 `.partial`，不清除它们。
- 一个归档的全部分片校验成功后，逻辑拼接读取 tar，不创建大型合并副本。
- 只提取清单中的源图和目标图，不提取评分 JSON 等其他成员。
- **传输仍是完整归档分片下载**，不是按图的 HTTP Range 下载；传输量见 plan。
- 默认按组清理原归档；`CLEANUP_ARCHIVES=0` 保留归档。每组开始前按当前组剩余归档和输出空间检查磁盘。
- 清理前核对需求清单、配对记录、多轮顺序及每张源图/目标图的大小和 SHA-256；缺图或核对失败不删除归档。
- 重启时验证完成记录和输出后跳过已完成组，已删除的归档不会重新下载；缺失或损坏的图片会阻止清理并保留归档。
- 切换旧 source-only 任务前先在原下载终端按 Ctrl+C 并等待退出；配对任务使用独立锁，不能与旧任务并行。
- `status` 的 `local_archive_bytes` 表示仍在磁盘上的归档字节；`downloaded_archive_bytes` 包含已完成并清理的归档，避免删除后进度倒退。
- 优先处理较小的 Action 归档，一个归档提取完再处理下一个。
- 下载失败、校验失败会记录错误；缺图单独列出，不静默丢弃。
- 重跑可续传归档；已保存图片内容相同时复用，大小或 SHA-256 不符时重新提取。
- 同时只运行一个管理器；保留历史锁路径，兼容已启动的下载进程。

本地图片路径通常为 `outputs/source_images/<原记录的引用>` 和
`outputs/target_images/<原记录的引用>`；Action 图片单独放在
`outputs/source_images/action/<文件名>` 和 `outputs/target_images/action/<文件名>`。
配对记录写入 `outputs/records/`，其中保留下载时的原始逻辑路径；B/05
将其映射为含 `action/` 的实际路径，供 C/05 和 C/06 使用。
保留 metadata 中的图片引用路径；多轮记录额外保留每轮输入、输出、指令和顺序。
Action 的 metadata 只给文件名，虽在上游 tar 的 `part1/` 至 `part4/` 目录内，
本地源图和目标图位于各自 `source_images/action/`、`target_images/action/` 目录；
归档组对应关系保存在下载计划及 `outputs/records/action_part*.jsonl`。
其他子集的 `results_*`、`replace/` 等目录来自上游引用，不表示图片是编辑结果。
归档内部的 `results/`、`part1/`、`./` 等差异由下载脚本映射。
不修改 B/04 原记录；B/05 的 `real_image_ref` 使用带 `action/` 的实际路径。

**Add 子集的自然图是目标图。**B/05 中
`real_image_ref = local_images.tgt_image_ref[0]`，对应
`outputs/target_images/results_add_laion_part*/.../result.png`；其他单轮子集的
`real_image_ref` 使用 `local_images.src_image_ref`，三个多轮类别按下文的匹配结果选择。C/05 按 `real_image_ref`
测量分辨率并计算美学分数，因此 Add 必须对目标图重新计算这两项；归档的
旧 Add C/05 分数来自源图，不能只改路径后复用。

## Hybrid 源图溯源筛选

Hybrid 的自然图引用统一为自身源图：`real_image_ref = local_images.src_image_ref`。
筛选仅纳入源图的 SHA-256 与活动 Add 子集的目标图，或其他活动单轮子集
（Action、Adjust Canny、Background、Remove、Replace、Style Transfer）的源图
完全相同的记录。Hybrid 目标图也做过同范围检查，没有增加命中记录；
它与一个 Adjust Canny **目标图**的单独匹配不符合本筛选规则，未计入。
文件完全相同证明可追溯到这些参照文件；不能单独证明所有源图的拍摄或绘制来源。

| 范围 | 命中记录 |
|---|---:|
| `part0` | 2,188 |
| `part2` | 449 |
| `part6` | 278 |
| **去重合计** | **2,915** |

在原 B/04 标为人像编辑的 8,539 条 Hybrid 记录中，2,915 条源图匹配，
5,624 条未匹配，后者仍需人工验证，**没有作为已溯源样本恢复**。
这 2,915 条都可作为已溯源的 Hybrid 样本使用。其间 2,911 条源图和目标图
都存在；另 4 条缺少 Hybrid 目标图，但源图和指令仍可用于后续处理，且
`real_image_ref` 指向已验证的源图。`local_image_status.complete=false` 保留，
用于标记原始目标图缺失，不作为剔除条件；后续可以重新合成目标图。

按参照来源划分：仅命中 Add 目标图 114 条，仅命中其他类别源图 747 条，
两种来源都命中 2,054 条。逐类别计数分别为 Add 2,168、Adjust Canny 1,975、
Remove 1,966、Replace 1,767、Background 16、Style Transfer 10、Action 0；
同一 Hybrid 源图可以命中多个类别，因此逐类别计数不可相加。

逐条 UID、源图 SHA-256、匹配类别和参照路径保存在
`data/hybrid_traceable_selection.jsonl`；复核及阶段文件 SHA-256 保存在
`data/hybrid_traceable_restore/report.json`。B/05 和 C/05 活动 Hybrid 记录按
这份清单筛选，原来的 8,539 条完整阶段文件保存在
`archive/hybrid_full/processed_records/`。C/05 的分辨率与美学分数本来就是
针对 Hybrid 源图计算的，因此沿用原分数。下载器原始图片、下载计划和
`outputs/records/` 仍保留全量下载视图，不能用它们的目录数量代替活动筛选结果；
B/05 重跑时会再次应用这份清单，C/06 的 `imgedit all` 包含 Hybrid。
已有的 B/05 `summary.json` 是筛选前的历史全量运行报告，其中 Hybrid 的
8,539 条不代表当前活动记录数；以本节、筛选报告及活动 JSONL 为准。

## 三个多轮类别的恢复

Content_memory、Content_understanding、Version_backtracking 的完整 src/tgt
图片目录及原始 `outputs/records/results_*.jsonl` 从 `archive/outputs/` 整体
移动回 `outputs/`，没有复制第二份图片。图片保留全量，B/05 有效指令集只包含
与上述七个参照类别的实际 `real_image_ref` 图片 SHA-256 相同的 case。

| 类别 | 匹配父 case（拆分前） | 父 case 自然图引用 src | 父 case 自然图引用 tgt |
|---|---:|---:|---:|
| content_memory | 2,077 | 2,077 | 0 |
| content_understanding | 2,143 | 0 | 2,143 |
| version_backtracking | 8,561 | 1 | 8,560 |

`real_image_ref` 是当前 case 自己命中的图片路径，相对 `outputs/`，不是其他类别
的参照图路径。完整多轮输入、输出与指令保留在拆分样本的 `multiturn_source`；
正式 B/05 的拆分输出数及规则见下节。同一图片可能在多轮 src/tgt 中
重复出现，按 SHA-256 视为同一图片。若同一 case 有多张不同图片命中，必须单独
人工判断，不自动选 src。本次没有这种 case。

匹配记录在 `data/multiturn_real_ref_matches/`；恢复计划及安装回执在
`data/multiturn_traceable_restore/activation_plan.json` 和 `installed.json`。
恢复入口为 `python scripts/activate_multiturn_matches.py prepare`、`apply`。
B/05 重跑会按安装回执加载匹配清单，保留自然图引用。归档的原始 B/05、C/05
仍作为历史记录保留；没有恢复旧 C/05 分数，因为其原始 src 不一定是当前选定
的自然图。全量下载记录与旧 summary 不代表当前有效 case 数。

历史上在未拆分 B/05 安装后执行 `python scripts/activate_multiturn_matches.py verify`，检查
活动记录、全部图片文件大小及每张所选自然图的实际 SHA-256。只有核验通过后，
才执行 `activate-c05` 恢复 C/05 的运行入口；历史回执为 `b05_verified.json` 和
`c05_ready.json`。在 GPU 机器的 `C_image_processing/05_filter_src_image/`
目录中，使用已有 imgqual 环境及模型权重运行：

```bash
bash scripts/run.sh imgedit content_memory
bash scripts/run.sh imgedit content_understanding
bash scripts/run.sh imgedit version_backtracking
```

三个命令可在不同机器上分别运行。C/05 会从活动 B/05 重新读取自然图路径，
生成新的分辨率与美学分数；`imgedit all` 也包含这三个类别。

### 按中间自然图构造两个方向

保留实现脚本 `scripts/split_multiturn_real_ref_cases.py`，供后续 agent 直接阅读和复现。
匹配脚本 `scripts/match_multiturn_real_refs.py` 比较全部轮次的 src/tgt，
不是只比较序列首尾。当前 content_memory 命中初始图；content_understanding
及 version_backtracking 命中中间状态（主要为第一轮输出 `result_0.png`）。

构造规则以 `I0 --instructions[0]--> I1 --> ... --> In` 为准：

- 命中 I0：一个样本，真实输入 I0、候选输出 In、保留全部 instructions。
- 命中中间 Ik：两个样本，真实输入均为 Ik。`to_initial` 的候选输出为 I0，
  指令保留 `instructions[:k]`；`to_final` 的候选输出为 In，指令保留
  `instructions[k:]`。两段指令都保持原始时间顺序，此脚本不反写指令措辞。
- 某轮输出 `turn_index=t` 对应状态 k=t+1；某轮输入对应状态 k=t。
  因此不能仅凭 src/tgt 路径前缀判定是否为序列初始图或最终图。

脚本输出独立 UID（`__to_initial` / `__to_final`），保留 `real_image_ref`，
用 `multiturn_parent_uid`、`multiturn_match_state_index`、`multiturn_direction`、
`multiturn_candidate_ref` 标明构造依据；`multiturn_source` 保存完整原记录。
`local_images` 表示构造后的两图配对，`instructions` 是对应片段的有序列表。
后续阶段负责处理 `to_initial` 的反向指令，不在这里倒序或改写原指令。

```bash
# 从 source_image_download/imgedit_download/ 运行
python scripts/split_multiturn_real_ref_cases.py \
  --input-root ../../source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/outputs/00_resolve_local_path/imgedit/imgedit \
  --output-root data/multiturn_split_cases
```

单独运行上面的脚本时，输出预览保存在 `data/multiturn_split_cases/`。
正式 B/05 的 `src/imgedit/resolve_local_path.py` 同样调用 `split_row`：先核对
匹配清单和原 B/04 字段，再构造两个方向。不要对已拆分输出再次运行拆分；
重建始终从 B/04 和未拆分的 `data/multiturn_real_ref_matches/` 开始。
Hybrid 不属于此脚本的三个类别，其初始图命中样本保留完整指令及最终候选图。

在正式 `B_instruction_processing/05_post_processing/` 目录中重跑：

```bash
bash scripts/run.sh imgedit content_memory
bash scripts/run.sh imgedit content_understanding
bash scripts/run.sh imgedit version_backtracking
```

每条命令只重建对应子集。读取下载回执并校验该子集保留 case 的所有图像大小、
实际 SHA-256 和图片格式，然后生成拆分样本。`summary.<subset>.json` 记录父 case
数量、拆分输出数量和两个方向数量；不修改 B/04 或移动图片。
预期正式记录数：content_memory 2,077；content_understanding 4,286；
version_backtracking 17,122。

安装和重建脚本为 `scripts/rebuild_split_b05.py`，其备份、逐子集运行日志、
核对回执在 `data/multiturn_split_install/<UTC时间>/`。
其中 `deleted_c05.json` 记录用户要求删除的三个子集旧 C/05 结果目录。
旧 `multiturn_traceable_restore/b05_verified.json` 是拆分前的历史核对结果，
不用于证明拆分后的活动输出。不要用旧恢复脚本覆盖拆分后的 B/05。

配对 JSONL 保留原记录所有字段，新增 `local_images`；其中路径相对 `outputs/`。
`local_images.turns` 按原顺序保存零起始 `turn_index`、`input_images`、`output_images`；
`instructions` 与原始 `source_info.raw.data` 保留原样。无图片的指令轮保留空列表，
`intermediate_images` 的空位保留 `null`。单图去重不会丢弃共享源图的多条记录。
只有组内所有所需图齐全后，才发布 `outputs/records/<group>.jsonl`；
未完成组的完整记录保留在计划快照，缺图清单位于 `logs/image_pairs/<group>.missing.jsonl`。

2026-10-28 配对清单纳入全部 11 个子集（含 3 个多轮子集）：316,459 条记录，
360,083 个源图路径、360,083 个目标图路径，32 个归档组，约 5.30 TB 归档。
旧 290,175 张源图和 3.83 TB 统计仅覆盖八个单轮子集，不能直接用于新计划。
第一次切换会校验已有完整分片并补提目标图，不会重新下载正确的完整分片。
新模式默认清理成功组；旧 Python CLI 的 source-only 清理选项已禁用。
旧任务进度仍可用 `python3 -B src/download_source_images.py status` 查看。

## 文件布局

```text
scripts/*.sh                         Bash 入口
src/*.py                             Python 实现及测试
data/parquet/                         原始 metadata
data/singleturn_remote_manifest.json  固定版本的远端分片及 SHA-256
data/archive_layout_probe.json        tar 路径映射的探测依据
data/image_pair_download_plan.json    配对下载范围、输入指纹和分片清单
data/image_pair_plans/<id>/           不可变需求清单和全部配对记录快照
data/multiturn_remote_manifest.json   同版本多轮分片和 SHA-256
data/archives/                       归档分片、可续传的 .partial
outputs/source_images/               筛选后的源图
outputs/target_images/               筛选后的目标图
outputs/records/                     源图、目标图与指令配对记录
logs/image_pairs/                    配对下载进度、日志、缺图和完成记录
```

2026-10-27 按用户要求删除旧 `outputs/metadata_by_category/`、
`outputs/edit_taxonomy/` 和 `outputs/add_part0.preview.json`。
已删除不再使用的 `run_edit_taxonomy.py`。`src/classify_metadata.py`
仅保留为可选的原始 metadata 导出工具，不参与当前图片下载或 taxonomy 分类。
