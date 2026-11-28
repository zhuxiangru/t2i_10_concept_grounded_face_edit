# 临时继续修复：逐项 3/3 通过

仅处理当前 06/04 中 **6,613 条原来 pass、但至少一票的某个检查项不通过**的记录。
不处理原来 fail 或尚未审核的记录，不改变生产脚本的 2/3 规则、跳过规则或正式结果。

## 规则和历史

- 从当前最终指令继续，复用同一指令保存的三票作为初始诊断，不重新调用初始审核。
- 本次最多 **新增三次** fix，每次修改后重新调用全部三个模型；达到 3/3 就停止。
- Review 使用 `gpt-6-sol,MiniMax-M3.1-Flash,gemini-3.8-flash`；fix 使用 `gpt-6-luna`。
- 所有编辑点的 `present/grounded/workable` 必须被三个模型全部判为 true，才能 pass。
- 沿用生产 prompt、修复校验、分类目标及按目标位置对齐的方式；原始模型投票原样保存。
- 保留生产快照的完整记录。旧 forward_info（包括所有嵌套历史）完整复制到
  `pre_unanimous_repair_forward_info`，本次历史单独记录在新的 `judge_info.review_history`。
- `summary.fix_attempts` 是本次新增次数 0～3，`prior_fix_attempts` 为上一轮记录的次数；
  不将历史次数清除或谎称累计只修复了三次。
- 每轮 fix 和每一票都立即原子保存。API 错误单独记为 error，不作为 fail 或 pass。
  续跑复用本次成功的 fix 和票，不重复调用；三轮已用尽的 unresolved 不自动再开三轮。
- 新指令没有通过 3/3 时保留为 unresolved，不能保证全部样本都能修好。

## 用法

从 `C_image_processing` 执行：

```bash
# 冻结完整生产快照、查原图、统计；不调用模型
python 06_match_src_image_instruction/manual/unanimous_repair_20261109/run.py prepare

# 开始或续跑，默认最多 12 条记录并发；会调用模型
python 06_match_src_image_instruction/manual/unanimous_repair_20261109/run.py run --workers 12

# 小批验证：只处理前三条尚未完成的记录
python 06_match_src_image_instruction/manual/unanimous_repair_20261109/run.py run --limit 3 --workers 3

# 停止任务后，从已落盘 checkpoint 重新导出结果和统计，不调用模型
python 06_match_src_image_instruction/manual/unanimous_repair_20261109/run.py export
```

同一目录的并行任务会被锁阻止。每次 run 开始都检查正式源记录与快照一致，避免混用新旧指令。
错误记录在再次 run 时继续重试；成功或达到三轮上限的记录跳过。
运行中可读 `work/checkpoints/` 查看最新进度；`summary.json` 每完成 25 条及正常结束时更新。
缺少原图的记录不会发送模型请求，单独统计为 `blocked_missing_image`，不算 fail。
恢复到原路径后再次 run 即可处理；不能未经确认使用另一张图片替代。

## 文件

- `work/plan.jsonl`：6,613 条完整生产快照、图像路径、初始逐项 3/3 诊断。
- `work/preparation.json`：数量、子集分布和缺图情况。
- `work/checkpoints/<uid_hash>.json`：每次 fix、每个模型的判断、本次完整历史、错误和结果。
- `work/proposed_06/<原子集路径>/hc_labeled.jsonl`：完成本次循环的独立候选结果，包含 pass 和 fail。
  已清除旧题目、候选、选图、reverse 和 reuse 字段，不能误用旧指令的下游结果。
- `work/summary.json`：unanimous_pass、unresolved、API/处理错误、待处理等数量。
- `work/changed_pass_manifest.json`：指令改变且新 3/3 通过的清单。

**不自动合并正式 06，也不自动运行 07。** 若之后合并，需要先备份、核对源版本并按 UID 合并；
07 只需针对“已有旧指令结果”的样本补跑，没有旧结果的数据集随正常批量流程运行。
本目录包含快照和新结果，完成合并及审计归档前不能删除。

## 本次启动情况

已冻结 6,613 条完整快照，首次启动时处理原图可用的 3,675 条。
2026-11-09 核对后，旧路径不存在的 2,938 条 GIE/OmniEdit 分为：

- 200 条：官方配对清单中存在，图片位于 `omniedit_original_download`，属于路径迁移问题。
- 2,738 条：逐条按 UID 和图片 ID 在下载冻结清单 `excluded_cases.jsonl` 中确认被排除，
  原因全部为 `attribute_or_environment_modification`。其中 facial 2,408、color 327、
  weather 2、lighting 1。不是本次下载遗漏，不应作为缺图故障要求补下载。
- 正式 SRC/TGT 目录各仅包含 addition 62,416、removal 48,778、swap 74,452、style 760 张，
  与下载计划一致，没有正式属性/环境图片文件夹。
- 45 条尺寸差异是官方清单尺寸与旧 06/04 `real_image_ref_info.size` 的比较。
  该旧字段没有生成时间，不能确定是哪次评分写入，也不能仅据尺寸认定图片内容错误。

逐条证据见 `work/omniedit_path_audit.json` 和 `work/omniedit_exclusion_verification.json`。
冻结 `plan.jsonl` 保留首次取证时的旧路径；下次加载时由统一路径解析器重新解析，
不修改快照内的正式记录、旧投票或旧尺寸。
运行日志：`work/run.log`。

已做无 API 的模拟验证：2/3 拒绝、3/3 通过、通过即停止、最多新增三轮、API
中断后复用已保存 fix 和票、原有历史完整保留、源记录不被修改。
真实调用首批已有 5 条达到 3/3；全量进度以运行日志和 checkpoint 为准。
