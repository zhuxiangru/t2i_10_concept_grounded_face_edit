# ffhq_download

**FFHQ 原图**（Flickr-Faces-HQ，70,000 张 1024×1024 人脸）。

- HF: `marcosv/ffhq-dataset`（**走 hf-mirror.com** —— 实测 huggingface.co 直连返回 000，镜像 200）
- License: CC-BY-NC-SA 4.0（`docs/DATA_POLICY.md` Tier 1，明确允许）
- 结构：`Part1` ~ `Part7`，每个 10,000 张，文件名 `00000.png` ~ `69999.png` 连续编号
- 单张约 1.42MB PNG，全量约 **95GB**

## 流程定位（2026-08-11）

**纯源图池**，`role="source_pool"` —— 只有脸，没有指令、没有编辑对。
指令由 `08_instruction_synthesis` 合成，目标图由 `06_target_image_generation` 生成。

替代原先的三个人脸数据集（SEED / FFHQ-Makeup / FFE-Bench，均已在
`02_unified_parser/configs/sources_config.py` 里设为 `enabled=False`，数据未删）。
理由：那三个的价值在于「编辑后的图像」，但人脸这条线的指令和目标图都要重新合成，
用不上它们自带的编辑结果；直接用原始 FFHQ 更干净，且量更大（70,000 vs
FFHQ-Makeup 的 18,370 个 id）。

## 下载范围：先只下 Part1

**当前只下 Part1（10,000 张，≈13.6GB）**，最小单位。够用再加 Part2..Part7。

```bash
pip install huggingface_hub socksio     # socksio 是必需的：环境里配了 SOCKS 代理
cd scripts/

# 冒烟（10 张，5 秒）—— 已验证通过
python3 download_ffhq.py --smoke

# Part1（10,000 张，≈13.6GB，长任务）
nohup python3 download_ffhq.py --parts Part1 > ../logs/download_part1.log 2>&1 &
tail -f ../logs/download_part1.log

# 以后要扩就加 part
python3 download_ffhq.py --parts Part2 Part3
```

断点续传：中断了重跑同一条命令，已下好的文件会跳过。

## 布局（同 pico_image_download 约定）

```
data/ docs/ logs/ outputs/ scripts/ src/
```

图片落在 `outputs/Part1/00000.png` ...

## 备注

- 环境里配了 SOCKS 代理（`all_proxy=socks5://...`），`huggingface_hub` 1.27 走 httpx，
  没有 `socksio` 会直接 ImportError。装上即可。
- 原始 FFHQ 官方发布在 Google Drive，featurize 上不可达（同 SEED 的情况），
  所以走 HF 镜像。
