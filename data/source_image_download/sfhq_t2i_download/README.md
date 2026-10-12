# sfhq_t2i_download

源图池数据集: **SFHQ-T2I** (Synthetic Faces from Text-2-Image models).

- GitHub: `SelfishGene/SFHQ-T2I-dataset` (仅脚本); 数据在 **Kaggle**:
  `selfishgene/sfhq-t2i-synthetic-faces-from-text-2-image-models`
- 122,726 张 1024x1024 合成人脸 (Flux1.pro/dev/schnell + SDXL + DALL-E3) + 生成 prompt CSV
- 总量 ~24.5 GB
- License: **MIT** (纯合成脸, 零隐私风险, 可自由转存/使用)
- HF 无镜像; 只能走 Kaggle (需 kaggle.json API token) 或本地下载后中转

## 定位 (2026-07-30)

**源图池** —— 只当上妆/编辑的高保真底图, 零隐私风险优于 CelebA/FaceCaption 名人脸.
单图无编辑对无指令. 与 FFHQ bare + FFE-Bench human 图汇入统一源图池.
注意: 少量图是 3D 渲染/绘画风格 (非写实), 用前按需过滤.

## 下载

见 scripts/download_kaggle.sh. 需要 Kaggle API token:
  ~/.kaggle/kaggle.json  (从 kaggle.com -> Account -> Create New API Token 获得)

## 布局 (同 pico_image_download 约定)

data/ docs/ logs/ outputs/ scripts/ src/
