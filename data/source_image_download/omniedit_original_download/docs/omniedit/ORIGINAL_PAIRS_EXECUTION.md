# 原版双侧下载执行记录

状态：2026-11-05 已完成。最终数量和图片目录来源见 [下载成果与图片来源说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)。

## 固定输入与范围

- revision：`82455c6cd66db7f0e5bfce8d7a236441af59d6df`，仅 train。
- 仓库真实清单：571 分片，0–570，共 2,976,711,962,780 bytes。
- `data/plans/frozen_plan.json` 保存输入与产物 SHA-256、LFS SHA-256、文件长度及完整分片列表。
- 冻结结果：B04 通过 361,594，排除 133,316，保留 228,278 case / 186,406 ID，预期 372,812 张。与已确认统计差异为 0。
- case 保留完整 B04 原记录，独立 UID；图片请求保留全部关联 UID、分支、旧引用。指令验收统一 unverified。

## 入口

使用已有环境 `/environment/miniconda3/envs/system/bin/python`（PyArrow 16.0.0），从任意 cwd 执行绝对脚本路径。

`src/build_original_pair_plan.py --repo <HF API snapshot> --tree <revision tree snapshot>`：冻结清单；已冻结时只验证，不覆盖。

`src/download_original_pairs.py index [--limit N]`：受预算约束的 HTTP Range 轻量 ID/task 索引。单分片默认最多 16 MiB，严格检查 206、Content-Range、长度；最多三个索引分片并发。首个分片实际 89,810 bytes，而全分片 4,958,907,717 bytes。

`src/download_original_pairs.py pilot --range-pilot`：固定 100 对试样，按所需行组读取原始 Parquet 数据。不是 Viewer 图片；读取量可能明显大于最终图片占用。

`src/run_original_pairs_pipeline.py`：试样下载、真实重跑去重、真实单侧缺失补取、进程中断/损坏恢复集成测试；通过后写入 `pilot_acceptance.json`，再完成全量索引并推进整分片批量下载。验收失败不会越过门槛启动 batch。

`src/download_original_pairs.py batch`：1 个提取、最多 1 个整分片预取，固定 revision 续传、长度及 LFS 哈希校验。原版 src_img 保存到 `outputs/source_images/omniedit_original/<task>/<id>.<实际格式>`，原版 edited_img 保存到 `outputs/target_images/omniedit_original/<task>/<id>.<实际格式>`。历史 GIE 图片保留在同目录树的 `omniedit/` 子目录，与 `_original/` 分开。输出空间按试样估计另加 20%；缓存至少预留两个最大分片及 2 GiB 余量。完整提交的分片才清理任务缓存。失败缓存保留，本轮停止以避免错误累积撑满缓存；再次执行恢复。

`src/audit_original_pairs.py --verify-files`：以只读 SQLite 连接重新解码、哈希并输出对账结果，不改写图片、数据库或清单；未全量完成返回 2。另加 `--export` 才会原子更新派生 manifest / summary。

## 状态与控制

- `outputs/state/omniedit_original/download.sqlite`：下载器内部保存官方定位、逐侧状态、官方元数据和历史错误；绑定冻结计划哈希，不存放图片。
- `outputs/state/omniedit_original/pipeline_status.json`：流水线阶段和最终完成状态。
- `outputs/state/omniedit_original/live_progress.json`：分片处理进度。
- `outputs/manifests/omniedit_original/run_summary.json`：最终分母对账；当前 `complete=true`。
- `logs/omniedit/original_pairs_download.log`：逐分片索引、实际 Range 字节量、下载及失败日志。
- `outputs/manifests/omniedit_original/download_errors.jsonl`：保留历史失败，不能把历史错误条数等同于当前缺失数。
- 在 `outputs/state/omniedit_original/STOP` 创建文件可在批处理分片边界停止继续提取；恢复前移走 STOP，再执行流水线。
- 原始两侧路径不交换；类别自然侧推断与已有逐图审核记录另存 provenance_basis。官方评分说明和指令原文不修改。

## 已运行测试

`src/test_original_pairs_recovery.py` 使用真实小型 Parquet 和 PNG/JPEG bytes，在子进程 SRC 状态提交后强制退出，验证重启、单侧缺失、损坏修复、重跑不改时间戳、原始字节/格式及官方元数据保留。已通过。此测试不等同于真实 100 对验收；后者必须由流水线成功生成验收记录。

最终成功对账：186,406 个 ID 全部双侧完整并可解码，228,278 个 UID 全部关联；571 个官方 train 分片索引完成，未定位 ID 为 0。

## 真实试运行验收结果（2026-11-04）

`data/plans/pilot_acceptance.json` 已生成且 passed=true：100 对、200 张，原始 bytes 总量 229,424,144；关联 116 个 GIE UID。覆盖五个保留前缀、三分支，其中 12 对关联多个 UID。真实重跑无改写；移走一侧后成功补取并保持另一侧不变；原始字节、解码、恢复测试均通过，错误表为 0。

初次试运行四个分片的 Range 图片及元数据有效载荷合计 4,688,751,586 bytes；不是最终文件大小，也不意味着全量下载同样按样本比例省流量。试样最终文件量粗估全量约 427.66 GB，20% 余量后约 513.19 GB；这是分层小样本容量估算，不是随机抽样置信估计。

试运行后，后台流水线完成余下索引和批量提取。早期 92 条错误均为当时尚不支持 MPO 格式；补上格式识别后相关图片均成功重试。最终 `complete=true`，错误日志中的历史条目不代表仍有失败图片。最终结果见 [下载成果与图片来源说明](DOWNLOAD_RESULT_AND_IMAGE_SOURCES.md)。
