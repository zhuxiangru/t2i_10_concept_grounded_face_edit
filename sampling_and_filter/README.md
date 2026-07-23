# sampling_and_filter

按 operation_type 分目录，从 419K HC 候选中筛出最终送 GPT-Image-2 的样本。

## 目录结构

```
sampling_and_filter/
├── data/
│   └── merged_pool.jsonl              # 全量候选 346,062 条
├── outputs/
│   ├── _summary.tsv                   # 12 个 op 的计数
│   └── <op>/
│       ├── all.jsonl                  # 该 op 所有候选
│       ├── random_<a>_<b>.jsonl       # 随机切片 [a, b)
│       ├── fps_<a>_<b>.jsonl          # FPS 切片 [a, b)
│       ├── embeddings.npy             # gte-Qwen2-7B-instruct 向量
│       ├── embeddings_uids.txt        # 向量对应 uid 顺序
│       ├── fps_rank.txt               # FPS 全排名（uid 一行一个）
│       └── tgt/<uid>.png              # GPT-Image-2 生成结果
├── src/
│   ├── config.py                      # 子集路径 + DROP_RULES
│   ├── build_merged_pool.py           # 合并 hc_keep + hc_mini_labeled
│   ├── select_random.py               # 每 op 内随机切片
│   ├── embed_pool.py                  # gte-Qwen2-7B 向量化（GPU）
│   └── fps_rank.py                    # 余弦 FPS 排名
└── scripts/
    ├── run_build_pool.sh
    ├── run_select_random.sh
    ├── run_gen_targets.sh
    ├── run_embed_pool.sh
    └── run_fps_rank.sh
```

## 流程

### 1. 建候选池（CPU，已完成）
合并 `hc_keep.jsonl` (rule-keep) + `hc_mini_labeled.jsonl` (HC=true)，应用 DROP_RULES（去掉 omni/original×face_edit、hqedit/edit），按 op 拆分。

```bash
bash scripts/run_build_pool.sh
```

输出：`data/merged_pool.jsonl`、`outputs/<op>/all.jsonl`、`outputs/_summary.tsv`。

### 2. 随机采样（CPU）
所有 op 同时切片 `[start, end)`，相同 seed + 不相交区间 = 不重复样本。

```bash
# b1: 每 op 10 条 = 120
bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 10

# b2: 每 op 5000 条（小于 5000 的取全量）
bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 5000

# 只跑某些 op
bash scripts/run_select_random.sh --per_op_start 0 --per_op_end 5000 \
    --ops face_edit,body_edit
```

### 3. 生成 tgt 图（CPU，调 GPT-Image-2）
按 op 分目录跑，结果落 `outputs/<op>/tgt/<uid>.png`。已生成的 `<uid>.png` 自动跳过（resume）。

```bash
# 一次性跑所有 op 的 random_0_10.jsonl
bash scripts/run_gen_targets.sh --input_glob "outputs/*/random_0_10.jsonl"

# 单独某个 op
bash scripts/run_gen_targets.sh \
    --input_glob "outputs/face_edit/random_0_5000.jsonl" \
    --concurrency 8
```

或直接调底层（generate_targets.py 在 ../target_image_generation/）：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit
python3 -m target_image_generation.src.generate_targets \
    --input  sampling_and_filter/data/b2_face_edit.jsonl \
    --output_dir sampling_and_filter/outputs/face_edit/tgt \
    --base_url https://api.vectorengine.cn/v1 \
    --api_key sk-... \
    --concurrency 5
```

注意：generate_targets 的 src_path 必须是绝对路径。`run_gen_targets.sh` 自动改写；手动跑要先重写 jsonl。

### 4. 向量化（GPU，gte-Qwen2-7B-instruct, FP16）
对每个 op 的 `all.jsonl` 跑 embedding，存 `embeddings.npy` + `embeddings_uids.txt`。

```bash
# 全部
bash scripts/run_embed_pool.sh

# 只大 op
bash scripts/run_embed_pool.sh --skip_under 10000

# 单 op
bash scripts/run_embed_pool.sh --ops multi_person_edit
```

3090 24G + FP16 + batch=8：3.4K 条 ~52s，346K 条预计 ~90 min。

### 5. FPS 排名 + 切片（GPU）
对有 embedding 的 op 跑余弦 FPS，第一点取最接近 centroid 的（最具代表性），后续点最大化最小距离（多样性）。

```bash
# 只算排名
bash scripts/run_fps_rank.sh

# 算排名 + 切片 [0, 5000)
bash scripts/run_fps_rank.sh --per_op_start 0 --per_op_end 5000

# 只切片，不重算（fps_rank.txt 已存在则跳过 rank）
bash scripts/run_fps_rank.sh --per_op_start 5000 --per_op_end 10000
```

## 当前状态（2026-06-11）

- **池子**：346,062 条，12 op，分布见 `outputs/_summary.tsv`
- **b1 smoke**：120 张 tgt 已生成（每 op 10 张），存 `outputs/<op>/tgt/`
- **b2 under-10k**：3 个 op（age_gender 3407 + body_edit 4576 + face_edit 4591 = 12,574）跑 GPT-Image，CPU 机后台
- **embedding**：12 op 全量跑中，GPU 机后台

## 服务器

- **CPU 机**：`workspace.featurize.cn -p 26448`，密码 `1c8496fa`，跑 GPT-Image
- **GPU 机**：`workspace.featurize.cn -p 46635`，密码 `f7558988`，3090 24G，跑 embedding + FPS
- 两台机器共享 `/home/featurize/work` (NFS)
