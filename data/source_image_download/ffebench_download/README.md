# ffebench_download

Tier-2 expansion dataset: **FFE-Bench** (PixelSmile, arXiv 2603.25728).

- HF: `PixelSmile/FFE-Bench`, Apache 2.0, 仅 ~36 MB parquet
- 200 条细粒度表情编辑任务: **100 human + 100 anime**
- 每条: 输入图 + 人脸 bbox + 12 类目标表情 + 编辑指令; **无 GT 编辑结果图**
- **只取 human split, anime split 按项目口径丢弃** (拟人/动漫脸不关注)

## 流程定位 (2026-07-29 泄漏决策更新)

**整体锁做 held-out 评测集, 不进任何开发/调 SOP/训练环节.**
它是公开测评集, 指令 (哪怕改写) 混进开发链 = train/test 污染;
锁住不碰则换来在公开 benchmark 上干净报数的机会.

开发/训练用的表情编辑数据走**重新合成**路线 (不在本目录):
- 借用它的 12 类表情 taxonomy (公开知识, 不构成泄漏)
- 源图用自有池 (ffhq_makeup_download 的 bare 素颜脸 / SEED 人脸)
- 模板生成 + LLM 改写, 并加 intensity modifiers (slightly/subtly/...)
  —— FFE-Bench 明确不含强度词, 加上正好对齐 reversal-band 微缺陷轴,
  也与 benchmark 拉开差异.

量小, 一次性全量下载, human/anime 过滤在 data/ 层做 (anime 丢弃).

## 布局 (同 pico_image_download 约定)

data/ docs/ logs/ outputs/ scripts/ src/

---

# 不采纳 (2026-07-30)

FFE-Bench 已从采纳名单移除. 原因: 本项目要的是数据集里的**原图+指令**,
FFE-Bench 只有出题指令、无配对结果图, 且是公开评测集(用其指令有泄漏风险).
已下载的 parquet 文件保留在 outputs/raw/ (不删), 仅标记为不使用.
采纳数据集缩为 4 个: FFHQ-Makeup / SEED / Inter-Edit / ImgEdit.
