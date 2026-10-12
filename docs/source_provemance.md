# 各数据集 source image 来源

> 记录盘点覆盖的 8 个候选数据集，其 **source image（输入/源图）** 是怎么得到的，附可靠出处。
> 联网核实时间：2026-08-06。未坐实的条目明确标 ⚠️，不臆造。

## 总表

| 数据集 | source image 怎么来的 | 核实 |
|---|---|---|
| GPT-Image-Edit-1.5M | 沿用 OmniEdit / HQ-Edit / UltraEdit 三个数据集的源图（本身不产源图） | ✅ |
| Pico-Banana-400K | 从 OpenImages 抽真实照片 | ✅ |
| ImgEdit | 主语料 LAION-Aesthetics + Open-Sora Plan 视频帧 | ✅ |
| Inter-Edit | 起始图池未在可公开访问渠道点明 | ⚠️ 未坐实 |
| SEED-Data-Edit | Unsplash + OpenImages + PS 社区图 | ✅ |
| FFHQ-Makeup | 建立在 FFHQ 之上（合成妆容配对） | ✅ |
| SFHQ-T2I | 文生图纯合成人脸（无真实源图） | ✅ |
| FFE-Bench | 公开真人肖像库 + 动漫域 | ✅ |

---

## 逐个说明

### 1. GPT-Image-Edit-1.5M
- **源图来源**：本身不采集源图，而是把 **OmniEdit / HQ-Edit / UltraEdit** 三个已有编辑数据集统一重构而成；source image 沿用这三者，编辑后图用 GPT-4o / GPT-Image-1 重生成。
- **出处**：
  - 论文 arXiv:2507.21033 — <https://arxiv.org/abs/2507.21033>
  - 原文："We systematically construct this dataset by leveraging the versatile capabilities of GPT-4o to unify and refine three popular image-editing datasets: OmniEdit, HQ-Edit, and UltraEdit."
  - 项目页 <https://ucsc-vlaa.github.io/GPT-Image-Edit/>；HF `UCSC-VLAA/gpt-image-edit-training`

### 2. Pico-Banana-400K
- **源图来源**：从 **OpenImages** 集合抽取真实照片（挑选时确保覆盖 humans / objects / textual scenes），用 **Nano-Banana** 生成编辑对，再用 **Gemini-2.5-Pro** 按整体质量 + 指令一致性过滤。
- **出处**：
  - 论文 arXiv:2510.19808 — <https://arxiv.org/pdf/2510.19808v1>
  - 原文："Our dataset is constructed by leveraging Nano-Banana to generate diverse edit pairs from real photographs in the OpenImages collection."
  - Apple ML 主页 <https://machinelearning.apple.com/research/pico-banana>；GitHub `apple/pico-banana-400k`

### 3. ImgEdit
- **源图来源**：主语料 **LAION-Aesthetics**（只保留短边 > 1280px、美学分 > 4.75，得到约 600k 子集）；其中 motion-change 任务额外收集 16 万来自 **Open-Sora Plan** 自有人物视频的图对。
- **出处**：
  - 论文 arXiv:2505.20275 — <https://arxiv.org/abs/2505.20275>
  - 原文："We adopt LAION-Aesthetics as our primary corpus."（短边/美学分筛选与 Open-Sora Plan 视频见正文数据构造节）
  - GitHub `PKU-YuanGroup/ImgEdit`（NeurIPS 2025 D&B）

### 4. Inter-Edit  ⚠️ 未坐实
- **源图来源**：**尚未坐实**。摘要与海报页仅说"提出高效 pipeline 生成 Inter-Edit——一个模拟真实用户 mask（非严格分割对齐）的百万级训练集"，未点明起始图池来自哪个已有数据集/图源。
- **阻塞原因**：CVPR 2026 正文 PDF 经 CVF CDN 返回 403 / 证书域名不匹配，WebFetch 取不到正文；摘要、海报页、可访问镜像均未暴露源图池。
- **出处（待取正文核实）**：
  - CVPR 2026 论文页 — <https://openaccess.thecvf.com/content/CVPR2026/html/Liu_Inter-Edit_First_Benchmark_for_Interactive_Instruction-Based_Image_Editing_CVPR_2026_paper.html>
  - 海报页 — <https://cvpr2023.thecvf.com/virtual/2026/poster/39178>
- **建议**：在服务器上直读本地元数据 `interedit_download/data/metadata/*.jsonl.gz` 抽样看字段，或换能访问 CVF 正文的渠道确认后回填。

### 5. SEED-Data-Edit
- **源图来源**：分两部分——
  - Part-1 源图来自 **Unsplash + OpenImages**；
  - Part-2 从 **Photoshopbattles / Photoshop gurus / Photoshoprequest / Zhopped** 抓取真实场景（真实用户编辑意图）图。
- **出处**：
  - HF 数据卡 `AILab-CVC/SEED-Data-Edit` — <https://huggingface.co/datasets/AILab-CVC/SEED-Data-Edit>
  - 原文（数据卡）："For Part-1, we use images from Unsplash and Openimages. For Part-2, we collect images from Photoshopbattles, Photoshop gurus, Photoshoprequest, and Zhopped."
  - 论文 arXiv:2405.04007 — <https://arxiv.org/html/2405.04007v1>

### 6. FFHQ-Makeup
- **源图来源**：建立在 **FFHQ** 之上（18K 身份），用改进的妆容迁移方法（解耦身份与妆容）把已有妆容数据集的真实妆容风格迁移到 FFHQ 人脸上，产出成对的 bare–makeup 合成图。
- **出处**：
  - 论文 arXiv:2508.03241 — <https://arxiv.org/abs/2508.03241>
  - 原文："Built upon the diverse FFHQ dataset, our pipeline transfers real-world makeup styles from existing datasets onto 18K identities..."
  - HF 数据卡 `cyberagent/FFHQ-Makeup`；GitHub `YangXingchao/FFHQ-Makeup`

### 7. SFHQ-T2I
- **源图来源**：**纯合成，无真实源图**。122,726 张 1024×1024 人脸，由随机生成的 prompt 串喂给文生图模型生成，再经人工筛选。
- **出处**：
  - GitHub `SelfishGene/SFHQ-T2I-dataset` — <https://github.com/SelfishGene/SFHQ-T2I-dataset>
  - HF 数据卡 `bitmind/SyntheticFacesHQ`：原文"created by creating random prompt strings that were sent to [a] text[-to-image] ... 122,726 high quality 1024x1024 curated face images."

### 8. FFE-Bench（Flex Facial Expression）
- **源图来源**：真实域约 6,000 张真人肖像，采自公开肖像数据集 **Human Images Dataset + Matting Human Datasets**（Kaggle 托管，MIT 许可）；另有动漫域来自各动漫作品的风格化肖像。故数据集横跨真实与风格化人脸。
- **出处**：
  - 论文 arXiv:2603.25728（Toward Fine-Grained Facial Expression Editing / PixelSmile）— <https://arxiv.org/html/2603.25728>
  - 原文（伦理声明）："approximately 6,000 real-world portraits are collected from public portrait datasets"（引用指向 Human Images Dataset 与 Matting Human Dataset）
  - ⚠️ 注意区分同名近似的 **FED-Bench**（arXiv:2603.29697），非本项目使用的那个；本地 manifest 字段为 `target_expression`，对应 Flex-FFE。

---

## 备注
- 上游多个数据集共用 **OpenImages / LAION / FFHQ** 作为底层图源，去重与许可证需在合并入主线前单独核对。
- Inter-Edit 的源图池是唯一未坐实项，回填后请更新本表"核实"列。

