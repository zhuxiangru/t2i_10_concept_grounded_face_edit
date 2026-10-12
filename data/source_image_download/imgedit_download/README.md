# imgedit_download

Tier-2 expansion dataset: **ImgEdit** (PKU-YuanGroup, NeurIPS 2025).

- HF: `sysuyy/ImgEdit` (主数据) + `sysuyy/ImgEdit_recap_mask` (dense caption / YOLO bbox / SAM2 mask)
- 1.2M 编辑对, 源图 LAION-aesthetics, **不限人像 —— 必须做 human 筛选**
- 单轮 10 类 + 多轮 3 类; parquet metadata + tar.split 分片 (需 cat 合并)
- **无 license 文件, LAION 衍生** —— 论文用途注明出处

## 流程定位 (先筛 instruction, 后拉图)

1. 只下 parquet metadata + recap_mask 的检测框
2. 用 recap_mask 的 YOLO person/face 框做 human 粗筛 (不用自己跑检测),
   再接 filter_user_text_experiments 的 LLM 二筛
3. 只拉命中的 tar 分片

## 布局 (同 pico_image_download 约定)

data/ docs/ logs/ outputs/ scripts/ src/
