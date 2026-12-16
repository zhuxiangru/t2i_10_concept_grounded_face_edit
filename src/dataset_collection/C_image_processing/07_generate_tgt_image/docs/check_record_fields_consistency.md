# 05–08 独立字段一致性审计

脚本只读正式 JSONL，不导入流水线模块、不调用模型、不修复数据。
使用磁盘 SQLite 按 UID 对齐，不依赖记录顺序，不把重复 UID 静默覆盖。
SQLite 索引在系统临时目录创建、结束后删除；正式数据始终只读打开。

## 覆盖范围

| 检查入口 `--edge` | 输入 → 输出 | 本步骤允许新增的字段 |
|---|---|---|
| 05/01 | B/05 的 00_resolve_local_path → C/05/01 | real_image_ref_info.size |
| 05/02 | 05/01 → 05/02 | real_image_ref_info.aesthetic_clipscore |
| 06/01 | 05/02 → 06/01 | classify_info |
| 06/02 | 06/01 → 06/02 | real_image_ref_portrait_info |
| 06/03 | 06/02 → 06/03 | image_in_taxonomy |
| 06/04 | 06/03 → 06/04 | forward_info |
| 07/01 | 06/04 → 07/01 | question_generation_info |
| 07/02 | 07/01 → 07/02 | target_image_info |
| 07/03 | 07/02 → 07/03 | select_edited_image_info、question_generation_info |
| 07/04 | 07/03 → 07/04 | loop_edited_image_info，以及下述明确更新 |
| 08/01 | 07/04 → 08/01 | reverse_info |
| 07/03-questions | 07/01 → 07/03 | 单独核对已有非空题目的来源一致性 |

根据当前各模块 scripts/run.sh 和阶段源码配置上述路径与字段；未来流水线变更需同步更新脚本常量。
所有正式子目录自动发现，不局限于 pico/imgedit。只发现精确文件名 hc_labeled.jsonl；
不进入 archive、backup、resume、pending、checkpoint、snapshot、shard、日期目录或符号链接。
不读取旧快照、恢复备份、图片或模型文件。05 入口默认来自 data/source_instruction_download，
可以通过 --source-root 指定当前正式入口目录。

## 比较规则

- UID 缺失、重复、输入输出 UID 集合差异、整行 null、非法 JSON、空行单独报告。
- 原有字段按 JSON Pointer 路径递归比较，区分缺失与 null，比较列表顺序及完整内容。
- 不忽略整个 real_image_ref_info：例如新增 aesthetic_clipscore 不会掩盖 size 被修改。
- 允许新增的字段若上游已经存在，修改或删除仍报告 existing_stage_field_*，不会当成正常新增。
- 07/04 允许更新选图结果、循环信息、pipeline_drop，计入 declared_stage04_update。
  候选列表只允许在原列表末尾追加；原候选被删改或重排会报告。
  这些规则检查继承关系，不验证评分计算是否正确，也不验证图片存在性。
- 07/03 删除顶层 null 题目字段单列 declared_null_question_cleanup；
  非空题目变更仍报差异。题目支线中下游未携带题目的记录计为
  question_not_carried_unverified（可能在加载题目前已被筛除），不宣称这些题目已经验证。
- 未通过业务筛选的记录也必须保留 UID 和上游字段；本工具不调用筛选器，不要求它有新增评分。
- 文件扫描前后检查设备号、inode、大小、mtime_ns，并在整对比较结束后复查。
  文件变化标记 unstable；不是稳定快照，也不是防恶意篡改机制。
- 显示的是当前文件之间的不一致，不能仅凭差异认定哪一侧正确、何时产生或是哪次运行造成。

## 使用

在 07_generate_tgt_image 目录执行：

```bash
# 先核对全流程输入输出路径；不读取记录，不创建报告。
python -B src/check_record_fields_consistency.py --list

# 全流程、全部正式子目录。报告目录必须是新目录，且不能放在正式 outputs 树内。
python -B src/check_record_fields_consistency.py --report-dir reports/record_fields_consistency_full

# 只查 pico 的 02→03 和 03→04。
python -B src/check_record_fields_consistency.py \
  --edge 07/03 --edge 07/04 --subset pico-banana-400k \
  --report-dir reports/pico_record_fields_consistency

# 只查一个子目录。
python -B src/check_record_fields_consistency.py \
  --edge 07/01 --subset imgedit/imgedit/action \
  --report-dir reports/imgedit_action_0701_fields
```

报告：summary.json 包含各文件行数、UID 数量、SHA-256、稳定性、字段差异计数及少量示例；
differences.jsonl 包含所有异常的 UID、行号、字段路径和值的哈希，不输出完整评分或交互内容。
正常新增与允许更新在 summary 的 field_counts 中统计，不逐条展开。
文件缺失也报告，不默默跳过。summary 的 state=complete 只表示审计执行完毕；
每对文件的 status 才表示 pass / differences / unstable / incomplete。

退出码：全部通过为 0；存在差异、文件缺失、输入变化或抽样为 1；参数错误为 2。
全流程需要多次扫描大型文件，SQLite 工作空间最多约一个输入 JSONL 的大小并有索引开销。
不要在正式生产输出仍在写入时把报告视为最终结论。

--sample-lines N 仅用于诊断，分别取两侧前 N 行；输出次序不同时会出现抽样范围造成的 UID 差异，
因此永远标记 sampled_not_conclusive，不能用它宣称全量一致。

验证：`python -B -m unittest discover -s tests -p test_check_record_fields_consistency.py -v`
