# 历史归档

这里保存已退出当前运行流程的历史数据，文件内容和内部目录原样保留。

| 路径 | 内容 |
| --- | --- |
| `data/test_cases/` | 旧候选评估结果 |
| `data/validation_results/` | v9 验证汇总与报告 |
| `annotation/atomic_question_pilot_drafts.md` | 四组样本的人工问题草稿 |
| `outputs/human_review_20260924/` | 29 组、290 个候选的历史七工具标注包 |
| `outputs/auxiliary_replay_20261002/` | 历史工具选择回放及人工记录快照 |

标注包的图片、页面、脚本、JSON 和数据指纹未改写；现有人工记录仍对应原数据。
项目下 `outputs/human_review_20260924` 是指向归档包的软链接，因为旧回放记录使用了
这个位置的绝对图片路径。新评估结果仍写入运行时指定的目录。

旧测试产物 `outputs/integration/`、Python 缓存和 notebook 检查点已清理。
归档不参与当前离线测试或模型评估；旧数据中的字段不代表当前接口。
