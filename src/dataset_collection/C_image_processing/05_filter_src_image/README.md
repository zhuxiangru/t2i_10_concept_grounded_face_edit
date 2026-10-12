# 05_filter_src_image

**纯图像质量筛选**：分辨率 + 美学分，筛的是 `src_image`（自然摄影图）。

## 为什么先筛源图

源图差，编辑结果一定差，重新生成多少次都救不回来。

---

## 三步：先测量，后筛选

```
01 measure_resolution    量 size（width/height/short_side）   全量进 → 全量出
02 score_images          打 aesthetic_score                    全量进 → 全量出
03 select_by_threshold   按两条线切出 keep 名单                只剩过线的  ← 06 读这个
```

**01 和 02 只测量、不筛选，输入多少条就写出多少条。所有阈值判断集中在 03。**

这么拆是因为 02 很贵：46,396 张图过 CLIP ViT-L/14，CPU 上要 7~8 小时。如果阈值写在
02 里，每换一个数就得重跑一遍。拆开之后测量值存一次就不动，**改阈值只重跑 03，秒级出结果**，
可以拿同一份 02 产物反复试不同的线。

03 的输出格式和 02 完全一致，只是少了没过线的行 —— 下游不需要认识任何新字段。

### 断点续传

01 和 02 都是**追加写 + 按 uid 跳过已完成的**，中断了重跑同一条命令即可。

用 uid 不用图片名：一张图对应多条记录是常态（multi-turn 34,296 条只有 21,731 张图），
拿图片名当续传 key，中断续跑会把共用同一张图的其它记录当成"已完成"静默漏掉。

---

## ⚠ 这个图池的长边被封顶在 1024

**定分辨率阈值之前必须知道的一件事。** 源图走 Open Images 的 S3 `train/` 桶
（`download_via_openimages.py:63`），那个发行版按最长边 1024 统一缩过，我们本地没有二次 resize。
46,396 张唯一图里：

```
长边 == 1024 :  45,929 张  (98.99%)
长边  < 1024 :     446 张  ( 0.96%)
长边  > 1024 :      21 张  ( 0.05%)   ← 桶里混进来的未缩原图，6000x4000 那种
```

直接后果，全量 79,124 条记录的短边分布：

| 短边阈值 | 保留条数 | 占比 | |
|---|---:|---:|---|
| >= 512 | 78,488 | 99.20% | |
| >= 768 | 30,904 | 39.06% | 唯一有区分度的档位 |
| >= 1024 | 3,148 | 3.98% | **全是 1024x1024 正方形**，正压在线上 |
| >= 1280 | 36 | 0.05% | 只是那 21 张漏网原图 |

短边分位（sft）：p50=685、p75=768、p90=802、p95=969、p99=1024。

两条推论：

1. **>= 1024 的阈值不再是分辨率筛选，是长宽比筛选。** 长边钉死在 1024，短边要到 1024
   只有一种可能 —— 正方形。1024 这一档 1,808 张唯一图，尺寸**全部**是 1024x1024，一张不差。
2. **1280 筛出的是下载管线的噪声**，不是高质量图。36 条记录来自 21 张漏网未缩原图。

所以有意义的分辨率线只存在于 1024 以下。ImgEdit 的 1280 在这个池子上没有意义。

## ⚠ 阈值不要照抄 ImgEdit 的 4.75 / 1280

ImgEdit 筛源图的条件是**短边 > 1280px、美学分 > 4.75**。两个数字都不能直接套：

- **1280** —— 见上一节，在这个池子上只留 0.05%。
- **4.75** —— ImgEdit 的池子是 `laion2B-en-aesthetic`，那个子集**本身就是按 V2 打分 ≥4.75
  预先切好的**，进门就已经过线了。我们的池子没经过这道预筛，同一个数字含义不同。

### 图像编辑任务里源图和目标图的美学线通常不同

这段是定线时的背景论证，不是当前取值 —— **当前取值以 `scripts/run.sh` 顶部为准**。

**输入原图**（阈值可低）：原图的作用是提供真实场景、多样主体结构和上下文真实性，不是展示美感。
现实照片（随手拍的宠物、杂乱桌面、光线一般的街景）美学分集中在 4.25~4.6。卡太高（>5.0）会让
模型丢掉对"日常平庸场景"的理解力。常见做法是底线过滤，只剔掉极度模糊、严重噪点、文字失真的那
5%~10%。

**输出/目标图**（阈值要高）：目标图直接决定生成结果的上限。目标图美学分偏低，模型会连带学会
输出光影平淡、构图混乱的图。常见做法是 ≥4.75 或 ≥5.0。

美学分候选线砍掉多少（**2000 张随机采样**，全量数据要等 02 跑完才有）：

| 阈值 | 砍掉 | 占比 | 保留 |
|---|---:|---:|---:|
| < 4.0 | 42 | 2.1% | 1,958 |
| < 4.25 | 133 | 6.7% | 1,867 |
| < 4.5 | 342 | 17.1% | 1,658 |
| < 4.75 ← laion2B-en-aesthetic 子集下界 | 708 | 35.4% | 1,292 |
| < 5.0 ← SD v1 训练集用的线 | 1,179 | 59.0% | 821 |
| < 5.25 | 1,589 | 79.5% | 411 |
| < 5.5 | 1,844 | 92.2% | 156 |
| < 6.0 | 1,990 | 99.5% | 10 |
| < 6.5 ← 学界常用的「高美学」线 | 2,000 | 100.0% | 0 |

---

## 美学模型是什么

**LAION-Aesthetic Predictor V2**，LAION 用来从 LAION-5B 切出 LAION-Aesthetics 子集的那把尺子，
ImgEdit 报的分也是它，分数可比：

```
图 → OpenAI CLIP ViT-L/14 图像塔 → image embedding (768维, L2归一化)
   → MLP （sac+logos+ava1-l14-linearMSE.pth） 768→1024→128→64→16→1 → 1-10 分
```

`.pth` 里只有 MLP 头（所以才 3.6M），训练数据是 AVA + SAC + LAION-Logos 的人工美学评分。
只用图像塔，不需要 caption（文本塔实测 0 次调用，挂 forward hook 验过）。

---

## 用法

```bash
cd src/dataset_collection/C_image_processing/05_filter_src_image

bash scripts/run_online.sh              # 只跑一次：建 conda 环境 + 装依赖 + 下模型
bash scripts/run.sh pico sft            # 单个子集
bash scripts/run.sh pico all            # sft + preference + multi-turn
```

`run_online.sh` 是**唯一联网的地方**；`run.sh` 和 python 代码完全离线。

阈值改 `scripts/run.sh` 顶部的 `MIN_SHORT_SIDE` / `MIN_AESTHETIC_SCORE`，也可以用环境变量覆盖：

```bash
MIN_SHORT_SIDE=768 MIN_AESTHETIC_SCORE=5.0 bash scripts/run.sh pico all
```

### 耗时

| 步骤 | 量 | 耗时 |
|---|---:|---|
| 01 量分辨率 | 79,124 条 / 46,396 张图 | 约 2 分钟 |
| 02 美学打分 | 46,396 张图过 CLIP | **CPU 7~8 小时**，GPU 快得多 |
| 03 按阈值切 | 79,124 条 | 秒级 |

02 在 CPU 上实测 1.5~1.9 img/s，而且**长跑会劣化**（`logs/score_sample2000.log` 那次跑到
一半从 1.7 img/s 掉到 10 s/img）。建议放到有 GPU 的机器上跑，或者后台跑 + 靠断点续传分段。

`--device` 默认 `auto`，`--num_workers` 默认按设备自动选（CPU 给 2，GPU 给 8）。

### 单独跑某一步

```bash
conda activate imgqual   # 或直接用 /environment/miniconda3/envs/imgqual/bin/python
```

（`conda activate` 是 shell 函数，脚本里得先 `source /environment/miniconda3/etc/profile.d/conda.sh`。）

```bash
# 01 量分辨率
python3 -m src.measure_resolution \
    --input_file       .../05_post_processing/outputs/00_resolve_local_path/.../hc_labeled.jsonl \
    --input_image_dir  .../pico_download/outputs/source_images \
    --image_key        real_image_ref \
    --output_file      outputs/01_resolution_measuring/pico-banana-400k/pico/sft/hc_labeled.jsonl

# 02 美学打分
python3 -m src.score_images \
    --input_file       outputs/01_resolution_measuring/pico-banana-400k/pico/sft/hc_labeled.jsonl \
    --input_image_dir  .../pico_download/outputs/source_images \
    --image_key        real_image_ref \
    --output_file      outputs/02_aesthetic_scoring/pico-banana-400k/pico/sft/hc_labeled.jsonl

# 03 换个阈值重切（不用重跑 01/02）
python3 -m src.select_by_threshold \
    --input_file          outputs/02_aesthetic_scoring/pico-banana-400k/pico/sft/hc_labeled.jsonl \
    --min_short_side      768 \
    --min_aesthetic_score 5.0 \
    --output_file         outputs/03_select/pico-banana-400k/pico/sft/hc_labeled.jsonl
```

`select_by_threshold` 会打印每道闸各砍了多少：非人像 / 短边不足 / 美学分不足。

### 参数

| | 01 | 02 | 03 |
|---|---|---|---|
| `--input_file` | 必填 | 必填 | 必填 |
| `--output_file` | 必填 | 必填 | 必填 |
| `--input_image_dir` | 必填 | 必填 | — |
| `--image_key` | `real_image_ref` | `real_image_ref` | — |
| `--uid_key` | `uid` | `uid` | — |
| `--min_short_side` | — | — | 必填 |
| `--min_aesthetic_score` | — | — | 必填 |
| `--batch_size` | — | 16 | — |
| `--device` | — | `auto` | — |
| `--num_workers` | — | 0（自动） | — |
| `--weights` | — | `data/huggingface_models/...` | — |

---

## 输入输出

输入是 `B_instruction_processing/05_post_processing` 的 `00_resolve_local_path` 产物
（URL 已解析成本地图片文件名，存在 `real_image_ref` 字段）。

三个子集共 **79,124 条**，对应 **46,396 张唯一图**：

| 子集 | 条数 | 唯一图 |
|---|---:|---:|
| sft | 35,872 | 33,414 |
| preference | 8,956 | 8,833 |
| multi-turn | 34,296 | 21,742 |

01 / 02 往记录里加的字段：

```json
"real_image_ref_info": {
    "size": {"width": 1024, "height": 683, "short_side": 683},
    "aesthetic_score": 4.9312
}
```

03 的输出是 02 的子集，字段完全相同。

**注意 `label.is_human_centric` 这道闸在 03 里，但当前输入上它砍 0 条** —— 上游
`hc_labeled.jsonl` 已经全筛成 `true` 了（79,124 条全是 True，无 False、无缺字段）。
留着是为了以后接别的数据集时不漏。

---

## 状态

- [x] 01 量分辨率 `measure_resolution.py` —— 全量跑完，79,124 条
- [x] 02 美学打分 `score_images.py` —— 代码就绪，**全量待跑（等 GPU 机器）**
- [x] 03 按阈值切 `select_by_threshold.py`
- [x] conda 环境 `imgqual` + 模型权重
- [x] 分辨率线 —— 见上文，1024 以上无意义
- [ ] **美学线待定** —— 等 02 全量分布出来再拍板，现在只有 2000 张采样表
- [ ] 其他数据集（imgedit / interedit / omniedit 源图尚未下载）

## 相关

- 源图 / tgt 图下载：`data/source_image_download/pico_download/README.md`
- 上游（URL → 本地路径）：`data/source_instruction_download/source_instruction_coarse_processing/B_instruction_processing/05_post_processing/`
- 下游（图文一致性，读 `outputs/03_select/`）：`../06_match_src_image_instruction/`
