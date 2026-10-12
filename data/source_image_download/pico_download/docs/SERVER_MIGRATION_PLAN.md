# Pico 图片下载 — 服务器迁移与工作计划

> **归档文档（2026-06 之前）。** 记录当时迁移到 dell 服务器的方案，文中路径为当时的
> 目录结构（`pico_image_download/`、`outputs/oi_all/` 等），现已合并重构为
> `pico_download/`。当前用法见项目根目录 `README.md`。

迁移本地 `pico_image_download/` 到服务器跑全量下载（数十 GB 输出，本地磁盘紧张）。
本文档是给"换机器后冷启动"准备的，包含：背景、文件清单、打包/上传命令、
跑前 sanity check、可执行的任务序列、断点续传规则。

---

## 0. 背景速览（30 秒上下文）

**项目**：human-centric 图像编辑数据集构建。复用 (src + instruction)，用
GPT-Image 重生成 tgt → 用于 BAGEL 训练数据的 motivation 验证。

**数据漏斗（截至 2026-05-29）**：

| 阶段 | 数量 |
|---|---|
| unified_instructions.jsonl | 2,174,385 |
| rule_keep（直接保留） | 25,657 |
| rule_pending（送 LLM） | 717,931 |
| LLM 已跑 | 229,211（pico 全部 + 部分 hqedit/omniedit/ultraedit） |
| LLM 判 hc=true | 94,103（41% 通过率） |
| **当前 human-centric 总池** | **119,760** |

**为什么先下 pico**：只有 pico/* 三个子集的 `src_image_ref` 是 Flickr 公网
URL，能直接 HTTP GET。其他子集（hqedit/omniedit/ultraedit）的 src 是 HF tar
里的相对路径，需要先下完整 HF 数据集，那是另一条路径。

**pico 可下载池**：
- `hc_keep.jsonl` 中 pico/* = 25,657 条
- `hc_mini_labeled.jsonl` 中 pico/* + hc=true = 40,829 条
- 合并去重 ≈ **66,486 条**
- 预期成功率 60%（其余是 Flickr 死链 404/410），最终 ~40k 张本地图

---

## 1. 文件清单（要打包带走的）

### 必须带

```
pico_image_download/                  # 整个文件夹，约 7 MB（含 smoke 测试输出）
├── README.md                         # 使用说明（用法 / 错误处理）
├── scripts/
│   └── run_download.sh               # 4 种预设：smoke / keep / llm / all
├── src/
│   └── download_pico_images.py       # 主脚本：threaded + resume + retry
├── outputs/
│   └── smoke/                        # 本地已跑过的 10 张 smoke（可保留作对照）
│       ├── images/                   # 6 张 JPEG
│       ├── manifest.jsonl
│       └── errors.jsonl
└── logs/                             # 空，留给跑日志
```

### 必须带（输入数据，路径相对引用）

```
filter_user_text_experiments/data/
├── hc_keep.jsonl                     # 45 MB  rule-keep 25,657 条
└── hc_mini_labeled.jsonl             # 180 MB LLM 标注 229,211 条
```

下载脚本默认从 `../filter_user_text_experiments/data/` 读，所以两个目录的
**相对位置必须保持**。

### 不必带

- `unified_instructions.jsonl`（1+ GB，下载阶段不需要）
- `hc_pending.jsonl`（200 MB，下载阶段不需要）
- 其他 LLM 中间产物

---

## 2. 打包命令（在本地跑）

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit

# 打包成 tar.gz（约 80 MB 压缩后）
tar -czf pico_dl.tar.gz \
    pico_image_download/ \
    filter_user_text_experiments/data/hc_keep.jsonl \
    filter_user_text_experiments/data/hc_mini_labeled.jsonl

ls -lh pico_dl.tar.gz   # 确认体积
```

---

## 3. 上传到服务器

```bash
# 用你常用的 scp / rsync。例：
scp pico_dl.tar.gz user@server:~/

# 服务器上解压（保留目录结构）
ssh user@server
mkdir -p ~/t2i_pico_dl
cd ~/t2i_pico_dl
tar -xzf ~/pico_dl.tar.gz

# 解压后应该看到：
#   pico_image_download/
#   filter_user_text_experiments/data/hc_keep.jsonl
#   filter_user_text_experiments/data/hc_mini_labeled.jsonl
```

---

## 4. 服务器侧依赖准备

```bash
cd ~/t2i_pico_dl/pico_image_download

# Python 3.8+ 即可。两个依赖：
pip install requests tqdm

# sanity check
python3 -c "import requests, tqdm; print('deps OK')"
```

---

## 5. 跑前 sanity check（30 秒）

```bash
cd ~/t2i_pico_dl/pico_image_download

# 5.1 输入文件就位
ls -lh ../filter_user_text_experiments/data/hc_keep.jsonl
ls -lh ../filter_user_text_experiments/data/hc_mini_labeled.jsonl
# 应该 45M + 180M

# 5.2 跑 10 张 smoke 验证网络出口能访问 Flickr
bash scripts/run_download.sh smoke --max_records 10
# 期望：6/10 成功（其他 404/410 是 Flickr 死链）
# 如果 0/10 成功 → 检查代理/防火墙，Flickr 是否被墙

# 5.3 检查输出
ls outputs/smoke/images/   # 应有 5-7 张 JPEG
file outputs/smoke/images/*.jpg | head -3   # 应是 JPEG image data
```

---

## 6. 任务序列（按顺序跑）

### 阶段 A：rule-keep 全量（25,657 条）

```bash
cd ~/t2i_pico_dl/pico_image_download

# 后台跑，日志写到 logs/
nohup bash scripts/run_download.sh keep > logs/keep.log 2>&1 &
echo "PID=$!" > logs/keep.pid

# 监控
tail -f logs/keep.log
# 中途 Ctrl+C 不影响，重跑同命令会跳过已下完的（按 images/<uid>.jpg 文件存在性）
```

预计：30 分钟（16 并发） → 约 15,000 张图（60% 成功率） → 磁盘 ~30 GB。

### 阶段 B：LLM-pass 全量（40,829 条）

```bash
nohup bash scripts/run_download.sh llm > logs/llm.log 2>&1 &
echo "PID=$!" > logs/llm.pid

tail -f logs/llm.log
```

预计：50 分钟 → 约 24,000 张图 → 磁盘 ~50 GB。

### 阶段 C（可选）：合并 keep + LLM 输出到一个 dir

```bash
# 一次跑完两批，输出统一在 outputs/all/
nohup bash scripts/run_download.sh all > logs/all.log 2>&1 &
```

跟 A+B 等价，但好处是同一个 `outputs/all/images/` 不重复（按 uid 去重）。

### 阶段 D：失败清单 retry

```bash
# 看每种状态的数量
python3 -c "
import json, collections
c = collections.Counter()
for line in open('outputs/keep/manifest.jsonl'):
    c[json.loads(line)['status']] += 1
print(dict(c))
"

# 直接重跑同一命令 → 自动跳过 ok 的，重试 error 的（404/410 会再次失败但不会卡住）
nohup bash scripts/run_download.sh keep > logs/keep_retry.log 2>&1 &
```

---

## 7. 输出结构（每个 mode 一个目录）

```
outputs/<mode>/                       # mode ∈ {smoke, keep, llm, all}
├── images/<uid>.jpg                  # 真实图片，扩展名按 URL 推断
├── manifest.jsonl                    # 每条尝试一行：{uid, url, path, status, http_code, bytes, error}
└── errors.jsonl                      # 只含 status != "ok" 的子集
```

`status` 取值：
- `ok`         成功
- `http_error` HTTP 4xx/5xx 非可重试（如 404、410，Flickr 死链）
- `empty_body` 200 但响应为空
- `error`      网络异常（超时、连接重置等），retry 用尽后落地

---

## 8. 断点续传规则（重要）

脚本启动时做两件事：
1. 扫描 `outputs/<mode>/images/`，把所有 `<uid>.<ext>` 加入 done 集合。
2. 遍历输入 jsonl，跳过 done 集合里的 uid。

所以：
- **同命令重跑** → 已成功的不重下，错误的自动重试。
- **改并发数重跑** → 安全。
- **同一 output_dir 跑两批不同输入**（如先 keep 再 llm）→ 共用 images dir，按 uid 去重。
- **不要手动删 manifest.jsonl 但保留 images/** → 重跑会跳过下载但 manifest 不补回去；如果重生成 manifest 需求强烈，删 manifest.jsonl 重跑（图片不会重下）。

---

## 9. 关键参数

```
scripts/run_download.sh <mode> [extra args passed to python]
```

可调旋钮：
- `--concurrency N`     默认 16，可以加到 32 试试，注意被 Flickr 限流
- `--timeout N`         默认 30 秒，慢网络可调到 60
- `--max_retries N`     默认 3，单条最多重试 3 次（指数退避）
- `--max_records N`     早停，调试用

例：
```bash
bash scripts/run_download.sh keep --concurrency 32 --timeout 60
```

---

## 10. 完事后回传到本地

下载完后，本地一般只需要 `manifest.jsonl + errors.jsonl`（用于下一阶段
GPT-Image 生成）；图片留在服务器，等下一步跑 GPT-Image 也在服务器跑。

如果一定要回传图片：

```bash
# 服务器上：
cd ~/t2i_pico_dl/pico_image_download
tar -czf images_keep.tar.gz outputs/keep/images/
# 体积约 30-50 GB，建议直接走对象存储

# 或只回传 manifest（几 MB）：
scp outputs/keep/manifest.jsonl  user@local:~/path/
scp outputs/keep/errors.jsonl    user@local:~/path/
```

---

## 11. 上下文重启时该说什么（给未来的 Claude）

把这一段贴进新会话开头：

> 我在服务器上接着跑 pico 图片下载。本地有 `pico_image_download/` 文件夹
> （threaded downloader + resume + 4 种 mode 的 wrapper）和
> `filter_user_text_experiments/data/hc_keep.jsonl` (25,657 rule-keep) +
> `hc_mini_labeled.jsonl` (40,829 LLM-pass pico)。已跑 smoke test，6/10 成
> 功率正常。现在要跑 keep / llm / all 全量。文档在
> `pico_image_download/docs/SERVER_MIGRATION_PLAN.md`，照里面的阶段 A/B/C
> 走。问题：[当前你遇到的具体问题]。

---

## 附：文件大小预算

| 文件 | 体积 |
|---|---|
| pico_image_download/ 源代码 + 6 张 smoke | 7 MB |
| hc_keep.jsonl | 45 MB |
| hc_mini_labeled.jsonl | 180 MB |
| **打包 tar.gz** | **~80 MB** |
| | |
| 服务器跑完 keep 阶段 | ~30 GB |
| 服务器跑完 llm 阶段 | ~50 GB |
| 服务器跑完 all 阶段 | ~70 GB（去重后） |

服务器侧建议留 100 GB 空闲磁盘起步。
