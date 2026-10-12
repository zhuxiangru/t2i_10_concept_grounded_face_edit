# interedit_download

Tier-2 expansion dataset: **Inter-Edit-Train** (CVPR 2026).

- HF: `a1557811266/Inter-Edit-Train` (从 hf-mirror.com 可达)
- 1,099,964 编辑对 / 610,186 源图, 通用图 **不限人像 —— 必须做 human 筛选**
- 四类编辑: Local / Add / Remove / Texture; 每条含 instruction(中英) + bbox + mask + better_data flag
- 结构: metadata/train-*.jsonl.gz (独立) + source_shards/*.tar (245) + asset_shards/*.tar (275)
- **License 未标注** —— 使用前需确认

## 流程定位 (先筛 instruction, 后拉图)

1. 只下 metadata/*.jsonl.gz (小)
2. 接入 filter_user_text_experiments: unify schema -> hc_rule_filter -> hc_filter (LLM human-centric)
3. 由命中的 sample 反查 source_archive / asset_archive, **只拉命中的 tar shard**
4. 解出 source + target + mask 到 outputs/

## 布局 (同 pico_image_download 约定)

data/ docs/ logs/ outputs/ scripts/ src/
