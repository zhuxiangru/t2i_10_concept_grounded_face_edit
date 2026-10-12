# 数据扩充计划 (2026-07-29)

第一档/第二档共 5 个新数据集, 每个一个顶层目录, 布局沿用
pico_image_download / nonpico_image_download 约定.

| 目录 | 数据集 | 档位 | human 筛选 | 配对 | instruction | license |
|---|---|---|---|---|---|---|
| ffhq_makeup_download | FFHQ-Makeup (18K id x 6) | 1 | 不需要(全真人脸) | bare-makeup 对 | 无(需模板生成) | CC-BY-NC-SA 4.0 |
| seed_download | SEED 20K 子集 | 1 | 不需要(全真人脸) | 序列编辑+mask+prompt | 有 | 未明示(FFHQ/CelebA 衍生) |
| interedit_download | Inter-Edit-Train (1.1M) | 2 | 需要 | src-tgt-mask+bbox | 有(中英) | 未标注 |
| imgedit_download | ImgEdit (1.2M) | 2 | 需要 | src-tgt | 有 | 无 license 文件(LAION 衍生) |
| ffebench_download | FFE-Bench human split (100) | 2 | 取 human split | 无 GT(出题集) | 有 | Apache 2.0 |

处理顺序 (先筛 instruction 再下图, 沿用现有 pipeline):

1. ffebench_download: 全量拉 parquet [DONE]. **泄漏决策: 整体锁 held-out 评测集,
   不进开发/训练**; 开发用表情指令按其 12 类 taxonomy + 自有源图重新合成并加强度词.
2. ffhq_makeup_download: hf-mirror 整包下载 FFHQ-Makeup.zip.
3. seed_download: Google Drive 20K 子集, featurize 不可达, 本地中转上传.
4. interedit_download: metadata-first -> unify -> hc 规则筛 -> LLM 二筛 -> 反查 shard 选择性下载.
5. imgedit_download: parquet + recap_mask 检测框粗筛 -> LLM 二筛 -> 选择性拉分片.

命名说明: nonpico_image_download 实际对应 GPT-Image-Edit-1.5M 的
hqedit/omniedit/ultraedit 子集 (Pico-Banana 才是 400K 量级), 目录名保持不变 ——
绝对路径与 outputs/oi_nonpico/ 已被下游 manifest 引用, 物理改名会断链.
