# 06/04 Forward Reviewer Model Benchmark

本次测试把统计脚本放在 `src/model_benchmarks/forward_reviewer_benchmark.py`。脚本复用 06/04 的生产 prompt 和 JSON verifier，固定图片、指令、类别和人工标签，并保存图片 hash、prompt hash、原始响应、模型名、耗时和汇总结果。结果目录是 `outputs/manual/forward_reviewer_benchmark/20261107/`。

测试集共有 16 条有明确人工标签的题和 2 条边界审计题。16 条计分题包含 8 条画面左右/人物自身左右题，覆盖画面左侧对应人物右手、画面右侧对应人物左手、眼睛、勺子、话筒和手部指代。统计来自小型校准集，不代表全量数据准确率。

## 结果

| 模型 | 正确 | 误拒 | 漏判 | 计分有效响应 | 中位耗时 | 平均耗时 | 备注 |
|---|---:|---:|---:|---:|---:|---:|---|
| `MiniMax-M3.1-Flash` | 16/16 | 0 | 0 | 16 | 10.2s | 11.3s | 判断和方向题均正确；有一条类别名带解释文字，格式略松但语义正确 |
| `deepseek-v4.1-flash` | 14/16 | 0 | 2 | 16 | 9.2s | 10.8s | 两条方向/对象错误被放行；接口请求 ID 是 `deepseek-v4.1-flash-1017`，返回名为 `deepseek-v4.1-flash` |
| `gemini-4-argon` | 15/16 | 0 | 1 | 16 | 13.7s | 23.7s | 一条人物左右手描述错误放行 |
| `gemini-3.8-flash` | 16/16 | 0 | 0 | 16 | 11.1s | 12.0s | 与 MiniMax 同为全对；比 DeepSeek 慢约 2 秒，但方向题 8/8 |
| `qwen3.8-flash` | 16/16 | 0 | 0 | 16 | 22.0s | 29.8s | 方向准确率最高；速度明显慢于 MiniMax |

方向题正确数：`MiniMax-M3.1-Flash` 8/8，`gemini-3.8-flash` 8/8，`qwen3.8-flash` 8/8，`gemini-4-argon` 7/8，`deepseek-v4.1-flash` 6/8。

耗时来自相同 18 条请求（16 条计分题和 2 条审计题）的成功响应；MiniMax 的中位数/平均值为 10.2/11.3 秒，DeepSeek 为 9.2/10.8 秒，Gemini-3.8 为 11.1/12.0 秒，Gemini-4-argon 为 13.7/23.7 秒，Qwen 为 22.0/29.8 秒。DeepSeek 的结果使用接口实际可用的 `deepseek-v4.1-flash` 返回名；`deepseek-v4.1-flash-1017` 是请求时的模型 ID。

## 选择结论

按本项目对准确率、误拒、漏判和速度的综合取舍，06/04/08 的默认 review 模型改为：

```text
gpt-6-sol,MiniMax-M3.1-Flash,deepseek-v4.1-flash
```

实测补测显示：`gemini-3.8-flash` 为 16/16，方向题 8/8，中位耗时 11.1s、平均 12.0s；`deepseek-v4.1-flash` 为 14/16，方向题 6/8，中位耗时 9.2s、平均 10.8s。两者都可作为第三个模型，DeepSeek 优先速度，Gemini 优先准确率。
`gemini-3.8-flash` 可通过 `REVIEW_MODELS` 替换 DeepSeek 作为第三个模型；`qwen3.8-flash` 保留为高准确率、低速度的备选模型；`gemini-4-argon` 保留为备用审查模型。`claude-opus-5` 和 `claude-sonnet-5-5` 从默认 review 组合中移除。

## 06 历史分歧集定向复判（2026-11-09）

这次是与上面的 16 条人工标签校准集相独立的后续实验。样本从 06 历史 Sonnet/MiniMax 分歧集中按临时脚本的确定性顺序取前 100 条；每个模型使用相同原图、指令和 06 Judge prompt 重新判断。比较基线是这 100 条原有的正式 MiniMax 判断：98 pass、2 fail。下表同时列出每个重跑模型的判断分布和它与正式 MiniMax 结果的一致情况。

| 模型 | 重跑 pass | 重跑 fail | 与正式 MiniMax 一致 | 与正式 MiniMax 不一致 |
|---|---:|---:|---:|---:|
| MiniMax-M3.1-Flash（正式基线） | 98 | 2 | 100/100（基线） | 0 |
| DeepSeek V4.1 Flash 1017 | 94 | 6 | 94/100（94%） | 6/100（6%） |
| Qwen 3.8 Flash | 99 | 1 | 99/100（99%） | 1/100（1%） |
| Gemini 3.8 Flash | 97 | 3 | 97/100（97%） | 3/100（3%） |
| Gemini 4 Argon | 92 | 8 | 92/100（92%） | 8/100（8%） |
| GPT-6-sol | 94 | 6 | 94/100（94%） | 6/100（6%） |

这 100 条是从原始模型分歧中定向抽取的，不是随机代表性样本；与 MiniMax 一致不等于人工正确，也不能据此判定哪个模型更准确。正式 06 MiniMax 结果保留，没有被本轮重跑替换。逐条图像、指令、模型理由及判断见 [06 的复核 HTML](../../../../dataset_collection/C_image_processing/06_match_src_image_instruction/outputs/manual/sonnet_minimax_reaudit_20261109/rerun_disagreements_20261109/all_models_100_review.html)；样本来源和更多限制见 [06 README](../../../../dataset_collection/C_image_processing/06_match_src_image_instruction/README.md)。

## 使用方法

从 `rubric_learning_v10` 根目录运行：

```bash
python src/model_benchmarks/forward_reviewer_benchmark.py \
  --output-dir outputs/manual/forward_reviewer_benchmark/20261107 \
  --prepare

python src/model_benchmarks/forward_reviewer_benchmark.py \
  --output-dir outputs/manual/forward_reviewer_benchmark/20261107
```

脚本支持断点续跑；已有结果会按 `case_id + model` 复用。模型调用失败会写入 `results.jsonl`，不会被算作误拒或漏判。测试需要真实 API 访问，不能用离线单元测试替代。
