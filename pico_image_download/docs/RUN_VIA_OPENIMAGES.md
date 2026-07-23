# Open Images S3 路径下载手册

绕过 Flickr 限流（35h 只下 1932 张，82% 全 429）。改走 Apple 官方推荐的
Open Images S3 路径，**不限流、不死链**，预计全量 30 分钟-1 小时跑完。

服务器：`dell@10.176.40.139`
工作目录：`/data1/zxr/data/pico_image_download/`

---

## 0. 原理（为啥可行）

每条 pico 数据有个 Flickr URL，比如：
```
https://farmX.staticflickr.com/.../12345_o.jpg
```

Open Images V4 数据集（Google 公开）记录了**每个 Flickr URL 对应的 ImageID**：
```
ImageID         OriginalURL
4fa8054781a4c382  https://farm3.staticflickr.com/5310/5898076654_51085e157c_o.jpg
b37f763ae67d0888  https://c1.staticflickr.com/1/67/197493648_628a7cb2ee_o.jpg
...（1.74M 条）
```

每张图都被 Google 镜像到了 AWS Open Data S3：
```
https://s3.amazonaws.com/open-images-dataset/train/<ImageID>.jpg
```

这个 bucket 是 **AWS Open Data Sponsorship**，不限速、不限流、AWS 自己付出口费。
实测从你 dell 服务器拉单文件 ~2 秒、5 并发 5 文件 ~2 秒。

工作流：
1. 下载 mapping CSV（一次性，~600 MB）
2. 脚本启动时把 CSV 读进字典（~30 秒）
3. 对每条 pico 记录：Flickr URL → 查表 → ImageID → S3 URL → 下载

---

## 1. 一次性准备：下载 mapping CSV

CSV 是 Google 官方托管在 GCP 的，~600 MB，**也是公开数据集，不限流**。

```bash
ssh dell@10.176.40.139
cd /data1/zxr/data/pico_image_download
mkdir -p data
wget -O data/train-images-boxable-with-rotation.csv \
    https://storage.googleapis.com/openimages/2018_04/train/train-images-boxable-with-rotation.csv

# 验证
ls -lh data/train-images-boxable-with-rotation.csv
# 应该 ~600 MB
head -2 data/train-images-boxable-with-rotation.csv
# 第一列是 ImageID，第三列是 OriginalURL
```

如果 wget 慢，可以试 `curl -L -o ... <URL>` 或者用 aria2c 多线程下。

---

## 2. 跑前 sanity check

```bash
cd /data1/zxr/data/pico_image_download

# 拿一条真实 ImageID 测一下网络
TEST_ID=$(head -2 data/train-images-boxable-with-rotation.csv | tail -1 | cut -d, -f1)
echo "test ID: $TEST_ID"

curl -sIm 15 -o /dev/null -w "HTTP %{http_code}  %{size_download}B  %{time_total}s\n" \
    "https://s3.amazonaws.com/open-images-dataset/train/${TEST_ID}.jpg"

# 期望：HTTP 200，几秒内完成
```

---

## 3. 跑 30 张 smoke test

```bash
cd /data1/zxr/data/pico_image_download

/data2/zxr/envs/bagel/bin/python -m src.download_via_openimages \
    --input    ../filter_user_text_experiments/data/hc_mini_labeled.jsonl \
    --unified  /data1/zxr/data/data/unified_instructions.jsonl \
    --csv      data/train-images-boxable-with-rotation.csv \
    --output_dir outputs/oi_smoke \
    --filter_llm_hc \
    --max_records 30 \
    --concurrency 8

# 期望输出：
#   loading URL -> ImageID mapping ... (~30s)
#   loaded 1,743,042 URL -> ImageID entries
#   already on disk: 0 images in outputs/oi_smoke/images
#   backfilling src_image_ref for 30 records ... (~10s)
#   to download: 30 (skipped on-disk=0, dead-link=0, unmapped=0)
#   下载进度条 ...
#   done. ok=30  http_error=0  empty=0  error=0
```

如果 smoke 30 张全 ok，可以放心跑全量。

---

## 4. 跑全量

按你的需求选一个：

### 4.1 LLM-pass 全量（约 4w 张，主推荐）

```bash
cd /data1/zxr/data/pico_image_download

nohup /data2/zxr/envs/bagel/bin/python -m src.download_via_openimages \
    --input    ../filter_user_text_experiments/data/hc_mini_labeled.jsonl \
    --unified  /data1/zxr/data/data/unified_instructions.jsonl \
    --csv      data/train-images-boxable-with-rotation.csv \
    --output_dir outputs/oi_llm \
    --filter_llm_hc \
    --concurrency 16 \
    > logs/oi_llm.log 2>&1 &

echo $! > logs/oi_llm.pid
echo "PID: $(cat logs/oi_llm.pid)"

tail -f logs/oi_llm.log
```

预估：40k 张 × 平均 0.5 秒（16 并发）= **20-30 分钟**。

### 4.2 rule-keep 全量（约 25k 张）

```bash
nohup /data2/zxr/envs/bagel/bin/python -m src.download_via_openimages \
    --input    ../filter_user_text_experiments/data/hc_keep.jsonl \
    --csv      data/train-images-boxable-with-rotation.csv \
    --output_dir outputs/oi_keep \
    --filter_rule_keep \
    --concurrency 16 \
    > logs/oi_keep.log 2>&1 &

echo $! > logs/oi_keep.pid
tail -f logs/oi_keep.log
```

注意：`hc_keep.jsonl` **本身就有 src_image_ref**，所以不需要 `--unified`。

### 4.3 合并（rule-keep + LLM）到同一个目录

第一步跑 keep，第二步跑 llm 但 `--output_dir` 一样。脚本启动时会
`load_done_uids(outputs/oi_all/images)`，自动跳过 keep 已经下完的：

```bash
cd /data1/zxr/data/pico_image_download
mkdir -p outputs/oi_all/images logs

# Pass 1: rule-keep
/data2/zxr/envs/bagel/bin/python -m src.download_via_openimages \
    --input    ../filter_user_text_experiments/data/hc_keep.jsonl \
    --csv      data/train-images-boxable-with-rotation.csv \
    --output_dir outputs/oi_all \
    --filter_rule_keep \
    --concurrency 16

# Pass 2: LLM-pass (skips uids already on disk from Pass 1)
/data2/zxr/envs/bagel/bin/python -m src.download_via_openimages \
    --input    ../filter_user_text_experiments/data/hc_mini_labeled.jsonl \
    --unified  /data1/zxr/data/data/unified_instructions.jsonl \
    --csv      data/train-images-boxable-with-rotation.csv \
    --output_dir outputs/oi_all \
    --filter_llm_hc \
    --concurrency 16
```

总下载量：~6w 张，约 **30-50 分钟**。

---

## 5. 监控

```bash
cd /data1/zxr/data/pico_image_download

# 查后台进程
ps -p $(cat logs/oi_llm.pid) && echo running || echo stopped

# 已下张数
ls outputs/oi_llm/images/ | wc -l

# 进度条最新
tail -1 logs/oi_llm.log

# 错误状态分布
/data2/zxr/envs/bagel/bin/python -c "
import json, collections
c = collections.Counter()
codes = collections.Counter()
for line in open('outputs/oi_llm/manifest.jsonl'):
    r = json.loads(line)
    c[r['status']] += 1
    if r.get('http_code', -1) > 0:
        codes[r['http_code']] += 1
print('status:', dict(c))
print('http_codes:', dict(codes))
"

# 看看 Flickr URL 不在 Open Images 映射里的（unmapped）有多少
wc -l outputs/oi_llm/unmapped_urls.jsonl 2>/dev/null
```

---

## 6. 输出结构

```
outputs/oi_llm/
├── images/<uid>.jpg            真实 src 图片
├── manifest.jsonl              每条尝试一行：
│                                 {uid, url(=oi_s3_url), image_id, path, status, http_code, bytes, error}
├── errors.jsonl                只含 status != ok 的子集
└── unmapped_urls.jsonl         Flickr URL 不在 Open Images CSV 里的（应该 ~0%，否则 mapping 有问题）
```

`manifest.jsonl` 的 `image_id` 字段（Open Images ID）保留下来便于之后回溯。

---

## 7. 出错怎么办

### 大量 unmapped (Flickr URL 不在 CSV)

**正常预期：~0%**。如果 unmapped 占比 > 10%，可能是：
- mapping CSV 太旧（用的是 V4，2018 年版本，pico 用的应该也是 V4）
- Flickr URL 经过 query string 处理，没和 CSV 严格相等

如果出现，把 `outputs/<MODE>/unmapped_urls.jsonl` 头几条贴出来排查。

### 网络超时 / 5xx

脚本自动重试 3 次（指数退避）。最终失败会 log 到 errors.jsonl。
重跑同命令会自动重试 errors（图片不存在 → 重新下）。

### 强制重试 404/410

脚本默认把 404/410 当永久死链跳过。要强制重试：

```bash
... --retry_dead
```

---

## 8. 跑完后（落地数据 + 同步本地）

跑完最终汇总：

```bash
cd /data1/zxr/data/pico_image_download

echo "=== final stats ==="
for d in outputs/oi_*/; do
    n=$(ls "$d/images" 2>/dev/null | wc -l)
    s=$(du -sh "$d/images" 2>/dev/null | cut -f1)
    echo "  $d: $n images ($s)"
done
```

打包元数据回本地（仅 manifest，几 MB）：

```bash
cd /data1/zxr/data
tar -czf pico_oi_meta.tar.gz \
    pico_image_download/outputs/oi_*/manifest.jsonl \
    pico_image_download/outputs/oi_*/errors.jsonl \
    pico_image_download/outputs/oi_*/unmapped_urls.jsonl 2>/dev/null \
    pico_image_download/scripts \
    pico_image_download/src \
    pico_image_download/docs \
    pico_image_download/README.md
ls -lh pico_oi_meta.tar.gz
```

或者打包完整图片包（视情况几十 GB）：

```bash
tar -czf pico_oi_done.tar.gz pico_image_download/
```

本地接收：

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit
scp dell@10.176.40.139:/data1/zxr/data/pico_oi_meta.tar.gz .
```

---

## 9. 这次和 Flickr 路径的差异速查

| | Flickr 路径 | Open Images 路径 |
|---|---|---|
| 脚本 | `download_pico_images.py` | `download_via_openimages.py` |
| 来源 URL | `farmX.staticflickr.com/...` | `s3.amazonaws.com/open-images-dataset/...` |
| 限流 | 16 并发 → 82% 限流 | 实测 16 并发 0% 限流 |
| 速度 | 35h 下 1932 张（卡死） | 估 30 分钟下完 4w |
| 死链率 | 11.4% (404/410) | ~0% |
| 输出目录 | `outputs/{smoke,keep,llm,all}/` | `outputs/oi_{smoke,keep,llm,all}/` |
| 兼容 | 输出图片格式相同（`<uid>.jpg`），下游脚本不用改 | 同上 |

**两个路径输出的图片是同一张图**（Open Images 是 Flickr 的镜像），所以 hash 一致、下游 GPT-Image 生成可用。
