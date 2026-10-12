# celebamaskhq_download

**CelebAMask-HQ**（30,000 张 1024×1024 人脸 + 语义分割 mask）。

- HF: `v-xchen-v/celebamask_hq`（**走 hf-mirror.com** —— huggingface.co 直连返回 000，镜像 200）
- 6 个 parquet 分片，**单片 ≈476MB / 5,000 张**，全量 ≈2.9GB
- License: 研究用途，非商用（CelebA 衍生）。`docs/DATA_POLICY.md` 把 CelebA-HQ 列为
  Tier 1 ALLOWED —— face editing 领域的事实标准数据集

## 为什么用这个 repo 而不是 `liusq/CelebAMask-HQ`

后者是单个 **2.94GB zip**，没法只下一部分（zip 中央目录在文件尾，下一半解不开）。
这个 repo 分成 6 片，可以先下一片试水。两者内容一致（元数据 2.915GB vs 2.94GB）。

## 实测的数据结构（HTTP range 只读 parquet footer 验证，未下全量）

```
单片 5,000 行 / 50 row groups
  image : struct<bytes, path>  ->  1024×1024 RGB JPEG  (~157KB/张)
  label : struct<bytes, path>  ->  512×512 单通道 PNG   (~5KB/张)
```

image 分辨率与 FFHQ 一致（1024×1024），两个源图池可以直接混用。

## 流程定位（2026-08-11）

**纯源图池**，`role="source_pool"` —— 指令由 `08_instruction_synthesis` 合成，
目标图由 `06_target_image_generation` 生成。与 `ffhq_download` 一起替代原先的三个
人脸数据集（SEED / FFHQ-Makeup / FFE-Bench，已在
`02_unified_parser/configs/sources_config.py` 设为 `enabled=False`，数据未删）。

自带的语义 mask 是额外收益 —— 和 `verifier_skill_refinement` 那条线的 ROI 结构对得上，
做局部编辑 / concept-grounded 区域时用得着。

## 下载

parquet 里图片是内嵌的，而 06 需要磁盘上的图片文件，所以下载后要解包（默认自动做）。

```bash
pip install huggingface_hub socksio pyarrow pillow
cd scripts/

# 先下 1 片（5,000 张，≈476MB）
nohup python3 download_celebamaskhq.py --shards 0 > ../logs/download_shard0.log 2>&1 &
tail -f ../logs/download_shard0.log

# 以后要扩就加分片号
python3 download_celebamaskhq.py --shards 1 2

# 只下 parquet 不解包
python3 download_celebamaskhq.py --shards 0 --no-extract
```

断点续传：重跑跳过已下好的分片，解包跳过已存在的图片。
解包按 row group 流式处理，内存不会随分片大小涨。

## 输出布局

```
outputs/
├── data/train-0000X-of-00006.parquet   下载的原始分片
├── images/00000.jpg ...                解包出的原图（编号 = 分片号×5000 + 行号）
└── masks/00000.png ...                 解包出的语义 mask
```

## 布局（同 pico_image_download 约定）

```
data/ docs/ logs/ outputs/ scripts/ src/
```

## 备注

- 环境里配了 SOCKS 代理（`all_proxy=socks5://...`），`huggingface_hub` 1.27 走 httpx，
  没有 `socksio` 会直接 ImportError
- CelebAMask-HQ 官方发布在 Google Drive，featurize 上不可达，所以走 HF 镜像
