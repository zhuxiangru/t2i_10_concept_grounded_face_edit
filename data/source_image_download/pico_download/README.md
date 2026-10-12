# pico_download

pico-banana-400k 人物相关记录的图片下载工具 + 图池。

源图和生成图两条链路合在一个项目里 —— 它们读同一批 `hc_labeled.jsonl`、用同一个筛选条件
（`label.is_human_centric=true`），永远一起用。

| | 来源 | 数量 | 体积 |
|---|---|---:|---:|
| 源图 | Open Images S3（自然摄影图） | 49,302 | 15G |
| 生成图 | Apple CDN（nano-banana = Gemini-2.5-Flash-Image） | 58,315 | 82G |

License: CC BY-NC-ND 4.0，仅非商业研究。

## 结构

```
pico_download/
├── src/
│   ├── download_via_openimages.py   源图下载器
│   ├── download_pico_tgt.py         生成图下载器
│   └── backfill_src_from_hc.py      历史补漏脚本，见文末
├── scripts/
│   ├── run_download_src.sh        源图 wrapper
│   └── run_download_tgt.sh          生成图 wrapper
├── data/
│   └── train-images-boxable-with-rotation.csv   609MB，URL→ImageID 映射
├── docs/
├── logs/
└── outputs/                         ← 图池，可整体搬走
    ├── source_images/<ImageID>.jpg
    ├── target_images/generator/nano-banana/round0/png/
    │   ├── positive-edit/           sft + preference
    │   └── multi-turn/              多轮最终图
    └── manifests/
```

`outputs/` 是候选池，不是最终数据集。选定的训练对请另建目录，从这里拷贝
（同分区可用硬链接，不额外占空间）。

`target_images` 路径里的 `generator/nano-banana/round0/` 记录「谁生成的、第几轮」。
将来用别的模型重新生成，平级新建 `<model>/`，互不覆盖。

## 用法

```bash
cd data/source_image_download/pico_download

# 源图
bash scripts/run_download_src.sh smoke     # 30 张冒烟
bash scripts/run_download_src.sh all       # 三个子集全量

# 生成图
bash scripts/run_download_tgt.sh smoke
bash scripts/run_download_tgt.sh all
```

两边都可断点续传，重复跑同一条命令是安全的。模式后面的参数会透传给 Python：

```bash
bash scripts/run_download_src.sh sft --concurrency 8 --timeout 300
```

源图首次运行若 CSV 不存在，脚本会自动 wget（609MB，一次性）。

看进度（进度条用 `\r`，要转成 `\n` 才看得清）：

```bash
tail -c 500 logs/xxx.log | tr '\r' '\n' | tail -3
```

## 监控与排错

```bash
# 后台进程还在不在
pgrep -af "download_via_openimages|download_pico_tgt"

# 已下张数
ls outputs/source_images | wc -l
find outputs/target_images -name '*.png' | wc -l

# 错误状态分布
python3 -c "
import json, collections
c = collections.Counter()
for line in open('outputs/manifests/src_manifest.jsonl'):
    if line.strip(): c[json.loads(line)['status']] += 1
print(dict(c))
"

# 跑之前先验网络（拿一条真实 ImageID 测）
curl -sI https://s3.amazonaws.com/open-images-dataset/train/000729e74f9c0aa0.jpg | head -2
```

| 症状 | 处理 |
|---|---|
| `unmapped` 很多 | Flickr URL 不在 Open Images CSV 里。检查 CSV 是不是下全了（应 609MB / 174 万行），明细见 `outputs/manifests/unmapped_urls.jsonl` |
| 网络超时 / 5xx | 已自动指数退避重试。大图（数 MB）慢是正常的，可加 `--timeout 300 --max_retries 8` |
| 想重试 404/410 死链 | 默认跳过，加 `--retry_dead` 强制重试 |
| `truncated` | Content-Length 对不上，已自动重试；持续出现说明源站有问题 |

重跑同一条命令即可续传，已下好的会跳过。

## 为什么源图不直连 Flickr

指令里存的是 Flickr URL，但直连会被限流 —— 实测 35h 只下 1932 张，82% 全 429。
改走 Apple 官方推荐的 Open Images S3 镜像：Flickr URL 经官方 CSV 映射到 ImageID，
再从 `s3.amazonaws.com/open-images-dataset` 取图。该 bucket 是 AWS Open Data
Sponsorship，不限流、不死链，实测 16 并发 0% 限流。

生成图则是 Apple CDN 直连，路径里是 `pico-banana-300k`（历史命名，不是笔误）。

## 覆盖情况

对应 `label.is_human_centric=true` 的 79,124 条记录：

| | 需要 | 已有 | 覆盖 |
|---|---:|---:|---|
| 源图（去重后唯一） | 46,396 | 49,302 | 100% |
| 生成图 | 58,315 | 58,315 | 100% |

按子集：sft 35,872 / preference 8,956 / multi-turn 22,449。

源图盘上比需要的多 2,906 张，是早期批次遗留，不属于当前流水线所需。

## 怎么定位一张图

**一律用相对路径拼，不要读 manifest 的 `path` 字段** —— 那是派生数据，目录一改就失效
（历史上已失效过两次）。

```python
# 源图：记录里是 Flickr URL，要经 Open Images CSV 中转
#   src_image_ref → (CSV: OriginalURL→ImageID) → ImageID
src_path = f"outputs/source_images/{image_id}.jpg"

# 生成图：记录里已是相对路径，去掉开头的 images/ 即可
#   sft/preference → tgt_image_ref[0]      multi-turn → final_image_ref
tgt_path = f"outputs/target_images/generator/nano-banana/round0/png/{tgt_rel.replace('images/', '', 1)}"
```

## 一张源图对应多条记录

同一张源图最多配 9 条不同指令，所以 79,124 条记录只对应 46,396 张唯一源图。
下载器按 ImageID 去重，磁盘只存一份（日志里的 `dup-refs collapsed`）。

**做训练对时主键必须是记录的 `uid`**，图片路径只是属性 —— 用图片名当主键会把 9 条塌成 1 条。

生成图相反：每条编辑一张，不可去重。

## manifest

`outputs/manifests/` 下，纯记录，下载逻辑不依赖它们（源图续传扫目录，生成图续传读 manifest）。

| 文件 | 来源 | 备注 |
|---|---|---|
| `src_manifest.jsonl` | 主批 66,486 | 含 `uid` + `image_id` |
| `src_backfill_manifest.jsonl` | 早期补漏 8,433 | 无 `uid` / `http_code` |
| `tgt_manifest.jsonl` | 58,315 | 22,443 行无 `path` |

### src_manifest 不能删

最早那批图曾用 `pico_<uid_hash>.jpg` 命名，这个 hash **不等于** ImageID，且生成规则
没有任何地方记录 —— 从 uid、URL、ImageID 都推不回去。`src_manifest.jsonl` 里
`uid` 和 `image_id` 并存，是这批旧文件名的唯一反查表：

```bash
grep -m1 '"uid": "pico_70d9be8c58346314"' outputs/manifests/src_manifest.jsonl
# -> "image_id": "000729e74f9c0aa0"
```

## 已知缺口

multi-turn 只下了 `final_image_ref`（最终图），`intermediate_images` 里的中间轮次
（一条最多 3 张）**没有下载**。只做「原图→最终结果」不受影响；要做逐轮监督则需补下。

## 为什么留着 backfill_src_from_hc.py

一次性补漏脚本：当年输入换成新流水线的 `hc_labeled.jsonl` 后，旧批只覆盖 81.8%，
它补了缺的 8,433 张。缺口早已补完，日常下载不会调用它。

留着是因为手上可能还有 `pico_<uid_hash>.jpg` 命名的残余文件（备份、别的机器），
需要反查真实 ImageID 时它和 `src_manifest.jsonl` 配套能用。

> 注：该脚本的 docstring 停留在「两种命名共存」的年代，现在磁盘已统一为 `<ImageID>.jpg`。
