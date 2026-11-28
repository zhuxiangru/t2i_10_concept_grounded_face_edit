# 03 图片类别判断

入口：`src/03_classify_image_in_taxonomy.py`。
输出目录：`outputs/03_classify_image_in_taxonomy/`。
字段：`image_in_taxonomy`。

模型只返回逐类别结果列表：每项包含 category、in_taxonomy、reason。
同一大类只判断一次，即使 01 为它列出了多个二级类别。校验要求类别无遗漏、
无重复、无额外项，结论为布尔值、原因非空。

judge_one 接收列表，再由代码计算逻辑与，保存：

```json
{
  "categories": [
    {"category": "face_editing", "in_taxonomy": true, "reason": "面部清晰"},
    {"category": "body_limbs_editing", "in_taxonomy": false, "reason": "身体区域不可见"}
  ],
  "in_taxonomy": false
}
```

04、07、08 均要求 `image_in_taxonomy.in_taxonomy is True`。
03 不改 classify_info 或 real_image_ref_portrait_info。未处理、筛掉、调用失败均不添加分类结果；
续跑通过 UID 和 has_complete_field 检查结果是字典且 in_taxonomy 为布尔值；不要求 categories，不重新校验内部结论。

主流程与 01/02/04 相同：读取、恢复、拆分交集和差集、筛选、写交集和筛掉的记录，
替换正式输出，再并发处理差集，逐条追加保存（flush/fsync）。

## 历史迁移

`scripts/migrate_image_in_taxonomy.py` 是一次性离线工具，运行时必须通过
`--legacy_root` 明确指定旧结果目录；正常 01–04 流程不调用它。
迁移时以 02 为上游字段权威来源。
旧 forward_info 可以恢复各类别通过；明确失败原因仅在单类别记录上可直接恢复。
多类别总失败不足以确定逐类别结论，留待重判。没有明确结果也留待检查。
旧 pre_check_fail_reason 仅作为迁移证据读取，不写入新结果。

已有总判断迁移的原值保存在输出目录的 `legacy_aggregate_results.jsonl` 中，
迁移数量见 `category_schema_report.json`。旧迁移报告保留为历史记录。
