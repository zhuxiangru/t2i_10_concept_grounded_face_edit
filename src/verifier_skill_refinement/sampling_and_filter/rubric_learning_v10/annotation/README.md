# 人工标注

此目录集中放标注入口、页面模板和标注分析。`judge_one` 不调用这些入口。
在 `rubric_learning_v10/` 下执行以下命令；从上级目录运行时设置
`PYTHONPATH=rubric_learning_v10`。

| 入口 | 用途 |
| --- | --- |
| `build_atomic_question_annotation.py` | 用已经生成或 review 的 Q 对同组候选逐项标注 |
| `build_pairwise_annotation.py` | 生成候选两两偏好标注页 |
| `analyze_pairwise_labels.py` | 将两两标注转换成候选排名标签 |
| `pairwise_annotation_server.py` | 为上述页面提供原图和辅助图 |
| `build_human_review.py` | 生成可携带图片的人工编辑/保持质量标注包 |
| `generate_annotation_report.py` | 读取已保存的 v10 评估结果，人工确认模型判断 |

数据加载、候选清单的构建和校验统一在 `data/`。单个候选的评估
由 `src/orchestrator/judge_one_sample.py` 负责。

## 原子问题标注

先根据指令和 source 得到 Q，再对所有候选使用同一份 Q。`questions.json` 按
`group_id` 保存 `AtomicQuestionGenerator.determine_atomic_questions()` 返回的 `question_infos` 列表：
该方法返回 `(question_infos, question_review)`，标注入口使用其中的问题定义。

```json
{
  "example_group": {
    "atomic_questions": [
      {
        "question_id": "aq_01_smile",
        "description": "人物是否呈现轻微微笑？允许自然的面颊和眼角联动，但不要求出现这些变化。",
        "requirement_mode": "modify",
        "hep_usage": {
          "correctness_hard_gate": true,
          "edit_visual_quality": true,
          "preserve_quality": false
        }
      }
    ]
  }
}
```

示例中的硬门槛与 E/P 用途是该题的显式配置，不是所有问题的默认值。模型生成时先提交
`question_index` 和 `question_subject`，生成器校验通过后在返回前拼成 `question_id`；
此处可以保存生成器返回的四字段结果，也可以使用人工命名的问题 ID。标注入口只要求
每组内的 `question_id` 非空且唯一，不要求 `aq_...` 前缀或列表编号；还要求非空描述、
`modify`（M）/ `keep` 类型和三个布尔设置，以保证页面可以显示和保存记录。
`correctness_hard_gate=true/false` 与修改/保持类型、E/P 用途分别显示，不使用逐题 H 标志。
未使用的额外问题元数据不会进入标注结果。

```bash
python -m annotation.build_atomic_question_annotation \
  --manifest data/candidate_groups_all.jsonl \
  --questions questions.json --output outputs/atomic_annotation.html

python -m annotation.pairwise_annotation_server \
  --html outputs/atomic_annotation.html --allow /absolute/path/to/images
```

`--manifest` 是候选组 JSONL，格式由候选清单校验器定义；图片相对路径按 manifest
所在目录解析。默认选择清单中的所有组，也可重复传 `--group group_id` 指定组。
每个选中组必须提供合法 Q，输出必须是新文件。

页面支持浏览器暂存、导出 JSONL、备份和恢复。问题描述、mode、硬门槛、E/P 或样本改变后，
旧进度不会直接导入。导出的人工状态、理由和备注属于标注记录，不添加到 Q 定义；
此页不计算模型分数或 H/E/P 汇总，也不把未标、无法判断等状态转换成 Judge 结果。

原四组样本的人工措辞保存在 [历史草稿](../archive/annotation/atomic_question_pilot_drafts.md)，供后续 review。
`flexible` mode 及缺失的硬门槛/E/P 布尔值不被当前入口接受。

## 其他入口

```bash
python -m annotation.build_human_review \
  --manifest data/candidate_groups_all.jsonl --output outputs/human_review \
  --include-tools --tool-format jpeg

python -m annotation.build_pairwise_annotation \
  --manifest data/candidate_groups_all.jsonl --output outputs/pairwise.html

python -m annotation.analyze_pairwise_labels \
  --manifest data/candidate_groups_all.jsonl \
  --annotations pairwise_annotations.json --output candidate_labels.jsonl

python -m annotation.generate_annotation_report \
  --input /path/to/evaluation_results/UID/result.json \
  --candidate-index 0 --output outputs/judge_review.html
```

两两偏好标注和编辑/保持质量标注有各自的人工标签结构，不用于替换 Q。
人工标注只提供六种辅助图：色度变化、明暗变化、边缘叠加、原图叠加、差异热图、
黑底边缘。不再提供 SIFT、自动对齐或旧数值指标面板。辅助图帮助观察，不能单独判 fail。
六个图像算法位于 `src/orchestrator/tools/`，人工标注服务直接复用这些函数。
`build_human_review` 复用当前六图生成器，输出目录必须是新目录；六图生成和解码
检查都通过后才发布页面。默认 JPEG，可选 PNG；原图按原始字节复制。
新包的辅助图存于 `auxiliary_images/编码后的组与候选ID/`，工具 URL、图片哈希和格式
统一保存在 `dataset.json`，不再为每个候选另写工具 manifest 或虚构请求状态。
旧辅助图筛选回放脚本已移除，现有标注 JSON 和已生成页面保留。

`generate_annotation_report.py` 读取 pipeline 保存的 sample 结果，通过
`--candidate-index` 选择候选（从 0 开始），读取对应的八张图片，并在每题下
展示返回的 `src_bbox`/`tgt_bbox`。叠框是人工核验视图，未作为输入发送给 Judge。
缺失或损坏的持久图片会明确报错，不重画替代。报告只接收当前 sample 结果，
逐题分数必须为数值；没有 E/P 题时显示 Not applicable。

## 工具帮助标注流程

1. 先看 source、target 和指令，分别判断改动/保留，点击“记录原图初判”。
   无把握的一项可以不标；一张图可以同时改动失败、保留失败。
2. 可选填写明显程度、原因或位置，再点击“查看全部辅助工具”。
   初判和展示工具前的观察会保留，之后的修正不会覆盖它们。
3. 分别评价六种工具对改动或保留判断的帮助；有帮助时可选略有、明显或关键帮助。
   工具高亮仍需回原图确认，帮助程度不表示缺陷严重程度。
4. 保存并看下一张，定期导出标注 JSON；之后可导入恢复。

未检查不是通过，未标缺陷不是没有缺陷，未评价工具不是无用。记录只针对最明显
证据（`scope=salient_nonexhaustive`）。原图按字节复制，页面最长边默认 480 CSS 像素；
浏览器/系统缩放需人为统一。工具图默认 JPEG quality=90，也可选择 PNG。

共享 source 的样本使用相同的校准/保留划分；保留部分不用于改 prompt 或挑规则。
人工工具评价不能直接证明模型效果提升，当前 Judge 固定使用全部六图。
历史七工具标注包现存于 `archive/outputs/human_review_20260924/`，图片、脚本及数据指纹原样保留。
原 `outputs/human_review_20260924/` 留有软链接，供旧回放中的绝对图片路径继续使用。
事实记录见[2026-10-02 人工观察](../docs/HUMAN_TOOL_REVIEW_20261002.md)。

若浏览器限制本地文件，可在项目目录启动静态服务：

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory outputs/human_review
```
