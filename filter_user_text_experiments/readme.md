# filter_user_text_experiments

构建 **human-centric 图像编辑数据集**：复用现有数据集的源图 + 指令，用
GPT-Image 重新生成高质量结果图，覆盖男女老少、面部/半身/全身/多人多种族。

> ⚠️ **重启对话第一件事：先读这两份文档**
>
> - [`docs/JAY_REQUIREMENTS.md`](docs/JAY_REQUIREMENTS.md) — 任务约束、Jay 原话、工作纪律
> - [`docs/FILTERING_PLAN.md`](docs/FILTERING_PLAN.md) — 筛选规则、数据集差异、Pipeline 各阶段产出

## 历史包袱说明

`src/core/prompts.py` + `src/core/score.py` 是早期的"知识密度打分"探索（v1/v2），
**已被 Jay 否定为 DIY**。当前任务路径是 human-centric 筛选，对应：
- `src/core/hc_rule_filter.py` （规则筛）
- `src/core/hc_filter.py` + `src/core/hc_filter_prompt.py` （LLM 二筛）
- `src/sample/sample_for_smoke.py`
- `src/io/download_src_images.py`
- `src/client/image_edit_client.py`
- `src/core/generate_targets.py`
- `scripts/run_hc_pipeline.sh`

## Pipeline

```
原始数据集
  ├── GPT-Image-Edit-1.5M  (~1.55M)
  └── Pico-Banana-400K     (~400K, 含多轮)
        │
        ▼  ① unify  (src/core/unify.py)
  data/input/unified_instructions.jsonl    (217 万条统一 schema)
        │
        ▼  ② score  (src/core/score.py, GPT-5.4)  ⚠️ DEPRECATED
  data/scored_instructions.jsonl     (附带 entities / relations / categories / overall_score)
        │
        ▼  ③ filter (TODO: src/analysis/...)
  data/filtered.jsonl                (高知识密度子集)
        │
        ▼  ④ synth  (TODO: GPT-Image-2)
  data/synth_outputs/
```

## 目录结构

```
filter_user_text_experiments/
├── readme.md
├── scripts/
│   ├── run_unify.sh        # ① 统一两个数据集
│   └── run_score.sh        # ② 打分（带断点续传 / 范围采样）
├── src/
│   ├── config.py           # 项目级 config: ENGINE / API / get_safe_temperature
│   ├── client/
│   │   └── llm_client.py   # 通用 LLM/MLLM 调用器（带重试 + 错误提示 + JSON 修复）
│   ├── core/
│   │   ├── unify.py        # ① schema 统一脚本
│   │   ├── prompts.py      # ② 知识密度打分 system prompt（v1）
│   │   └── score.py        # ② 主打分脚本（包了 ThreadPool + 断点续传）
│   └── analysis/           # ③ 分布分析 / 阈值确定（TODO）
├── data/
│   ├── source_dataset/                    # 原始数据
│   ├── unified_instructions.jsonl         # ① 输出
│   └── scored_instructions.jsonl          # ② 输出（增量追加）
└── logs/
    └── score_*.log                        # ② 每次运行一份
```

## 快速开始

所有 shell 脚本都在项目根目录运行（脚本内部自动 `cd` 到根）：

```bash
# ① 统一两个数据集（一次性）
bash scripts/run_unify.sh

# ② 打分：先跑 100 条试 prompt
bash scripts/run_score.sh --limit 100

# ② 打分：全量后台跑
nohup bash scripts/run_score.sh > /dev/null 2>&1 &
tail -f logs/score_*.log

# ② 打分：分段采样
bash scripts/run_score.sh --start 0 --end 100000

# ② 多机/多进程并行不同段（写不同 output）
bash scripts/run_score.sh --start 0       --end 500000  --output data/scored_part1.jsonl
bash scripts/run_score.sh --start 500000  --end 1000000 --output data/scored_part2.jsonl
```

**断点续传**：同一个 `--output` 文件重跑会自动跳过已完成的 UID，可随时 Ctrl+C。

## 输出 schema

`data/unified_instructions.jsonl` —— 每行：

```json
{
  "uid":             "gie_8a3c1b...",
  "source_dataset":  "gpt-image-edit-1.5m" | "pico-banana-400k",
  "source_subset":   "hqedit/edit" | "omniedit/original" | "pico/sft" | "pico/multi-turn" | ...,
  "instruction":     "Repaint this in the style of Frida Kahlo ...",
  "edit_type":       null | "<pico edit_type>",
  "summarized_text": null | "<pico summarized_text>",
  "src_image_ref":   null | "<path or URL>",
  "tgt_image_ref":   null | "<path or URL>",
  "is_multi_turn":   false | true,
  "turn_index":      null | 0 | 1 | ...,
  "previous_turns":  null | ["<turn-0>", ...],
  "raw":             { ... 原始记录 ... }
}
```

`data/scored_instructions.jsonl` —— 每行：

```json
{
  "uid":            "gie_8a3c1b...",
  "source_dataset": "...",
  "source_subset":  "...",
  "instruction":    "...",
  "is_multi_turn":  false,
  "turn_index":     null,
  "llm_score": {
    "entities":             [{"id":"E1","name":"...","is_a":"...","attributes":{...},"position_in_frame":"..."}, ...],
    "relations":            [{"subj":"E1","obj":"E2","predicate":"...","surface":null,"unfolds_to":null}, ...],
    "categories":           {"named_entity":bool, "factual_concept":bool, "implicit_reasoning":bool},
    "needs_image_to_judge": bool,
    "why_needs_image":      null | "<reason>",
    "knowledge_required":   ["<knowledge bullet>", ...],
    "reasoning":            "<2-4 sentence judgment>",
    "overall_score":        0..5 | null
  }
}
```

`overall_score` 含义见 `src/core/prompts.py` §10：

- `0` 平凡操作（颜色微调、简单删除）
- `1` 低知识量
- `2` 描述性复杂但只有视觉原语
- `3` 命名实体 / 知识性风格 / 隐含推理 之一
- `4` 上述多项中等组合
- `5` 多类知识叠加 + 致密图谱
- `null` `needs_image_to_judge=true` —— 留给后续 MLLM 重打

## 配置

API / 模型在 `src/config.py`：

```python
ENGINE = "gpt-5.4"
IMAGE_MODE = "local"
MODEL_API_INFO_DICT = { "https://api.vectorengine.ai/v1": ["sk-..."] }
```

## TODO

- 阈值分析：跑完后看 `overall_score` 分布，决定送合成的截断
- `needs_image_to_judge=true` 的延期池：用 MLLM 重打
- ④ GPT-Image-2 合成脚本
