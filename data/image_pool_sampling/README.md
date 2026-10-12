# image_pool_sampling

`data/generated_image_pool/` 那批图是怎么造出来的 —— 建候选池、抽样、调 GPT-Image-2
生成、判定。**池子已经造完，这里是造它的那套工具，现在基本是存档。**

原先在 `src/verifier_skill_refinement/sampling_and_filter/`，2026-08-26 搬过来。
搬的理由：它是 sampling，不是 filtering；留在那边会让 `verifier_skill_refinement/`
看着像两件事混在一起。搬完那边就是干净的 filtering（`rubric_learning_v6`）。

## 产物在哪

不在本目录。造出来的图和元数据在：

```
data/generated_image_pool/<数据集>/<子集>/
├── all.jsonl                                          该子集的候选清单（合并自各类目）
├── errors.jsonl / failed_final.jsonl / manifest.jsonl  生成过程的日志
├── judge.jsonl                                        判定结果
└── attempts/generator/gpt-image-2/round0/png/<uid>/gen1.png
```

`<数据集>` 是 `pico-banana-400k` / `gpt-image-1_5m`，`<子集>` 层数各家不一样
（pico 一层 `sft`，gie 两层 `omniedit/original`）。

共 57,371 张：pico 侧 23,077，gie 侧 34,294。

**注意 `all.jsonl` 是候选清单不是成品清单** —— pico 66,486 条候选只有 23,077 条
真生成了图。下游（07）按目录里实际有没有 png 判，不能拿 all.jsonl 的行数当图数。

## 目录

```
image_pool_sampling/
├── src/                 11 个模块，见下
├── scripts/             6 个 shell 入口，都是 cd 到本目录再 python -m src.xxx
├── data/                b1_120.jsonl / b2_<op>.jsonl / b3_<op>.jsonl 选样清单（189M）
├── review/              人工过样用的 HTML + overview 大图（15M）
├── logs/                当初造图的日志（44M）
└── cases/               12 个 op 的 PDF 样例册，每本 100~170M（1.7G）
```

## 各模块干什么，还活不活

| 模块 | 干什么 | 状态 |
|---|---|---|
| `select_random.py` | 每 op 内按 seed 随机切片 `[a, b)` | 可跑 |
| `judge_targets.py` | 拿 vision-LLM 给生成图打分 | 可跑 |
| `collect_failed.py` | 汇总每 op 的失败 uid | 可跑 |
| `build_review_index.py` | 扫产物生成 `review/index.json` | 可跑 |
| `build_overview.py` | 每 op 拼 20 行 (src, tgt) 对照大图 | 可跑 |
| `review_server.py` | 起个小 HTTP 服务看 `annotate.html` | 可跑 |
| `embed_pool.py` | gte-Qwen2-7B 把 instruction 编码成 3584 维 | **已废弃** |
| `fps_rank.py` | 按上面的向量做余弦最远点采样 | **已废弃** |
| `migrate_to_round.py` | 一次性迁移 `tgt_v1/`+`tgt_v2/` → round 结构 | 已跑完，一次性 |

### embed_pool / fps_rank 为什么废弃

`embeddings.npy` 存的是 instruction **文本**向量，用来做多样性采样。下游（07）
从来不读它，池子里那 95 份副本（4.7G）已于 2026-08-26 删掉。这两个模块留着是
存档，要重跑得先重新 embed。

## 跑法

所有 shell 都是 `cd "$(dirname "$0")/.."` 再 `python -m src.xxx`，
所以从哪儿调都行：

```bash
bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 5000
bash scripts/run_judge.sh --input_glob "outputs/*/random_0_10.jsonl"
```

**`--root outputs` 这个默认值现在是空的** —— 老的 `outputs/` 已删，池子搬去
`data/generated_image_pool/` 了。要跑得显式指路径。

API key 从环境变量读，不写在文件里：

```bash
export GPT_54_API_KEY=sk-...      # judge 用 gpt-5.4 那组
export GPT_IMAGE_API_KEY=sk-...   # 图像生成那组
```

两组 key 不通用，用错会拿到 HTTP 503「无可用渠道」。

## 生成代码不在这

`run_gen_targets.sh` / `run_gen_watchdog.sh` 调的是
`target_image_generation.src.generate_targets`，那个包已经不存在 ——
生成代码搬进了
`src/dataset_collection/C_image_processing/07_generate_tgt_image/src/generate_targets.py`。
这两个 shell 已于 2026-08-26 删除。

现在要造图走 07：

```bash
cd src/dataset_collection/C_image_processing/07_generate_tgt_image
bash scripts/run.sh pico sft
```

07 会先在这个池子里捞现成的（按源图 hash + 指令逐字比对），捞不到才花钱生成。
