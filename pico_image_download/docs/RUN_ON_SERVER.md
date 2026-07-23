# 服务器跑 pico 图片下载 — 操作手册

服务器：`dell@10.176.40.139`
工作目录：`/data1/zxr/data/pico_image_download/`
Python 环境：`/data2/zxr/envs/bagel/bin/python`（wrapper 已自动用，不要手动调 `python3`）

冷启动？只需要看这一份文档。

---

## 0. 进服务器

```bash
ssh dell@10.176.40.139
cd /data1/zxr/data/pico_image_download
```

---

## 1. 三种下载预设（任选其一）

### 选项 1：rule-keep 全量（25,657 条，约 30 分钟）

最稳的入门选项。`hc_keep.jsonl` 里 PICO 论文 14 类直接保留的记录。

```bash
nohup bash scripts/run_download.sh keep --concurrency 16 > logs/keep.log 2>&1 &
echo $! > logs/keep.pid
echo "PID: $(cat logs/keep.pid)"

# 监控（Ctrl+C 退出 tail，不停下载）
tail -f logs/keep.log
```

### 选项 2：LLM-pass 全量（40,829 条，约 50 分钟）

LLM 二筛通过的 pico 记录（`hc_llm.is_human_centric=true`）。

> ⚠️ **`hc_mini_labeled.jsonl` 不带 `src_image_ref` 字段**（LLM 标注阶段被剥掉了）。
> wrapper 自动用 `unified_instructions.jsonl` 反查 url 补上，路径优先用
> `/data1/zxr/data/data/unified_instructions.jsonl`。
> 启动时会看到 `backfilling src_image_ref for N records ...` 卡 30-60 秒
> （扫 1 GB unified），属正常，之后才进入下载循环。
>
> 如果 unified 不在默认位置，可以手动指定：
> ```bash
> UNIFIED=/your/path/unified_instructions.jsonl bash scripts/run_download.sh llm
> ```

```bash
nohup bash scripts/run_download.sh llm --concurrency 16 > logs/llm.log 2>&1 &
echo $! > logs/llm.pid
tail -f logs/llm.log
```

### 选项 3：合并 keep + LLM（66,486 条去重，约 80 分钟）⭐ 推荐一键跑

`all` 模式先 keep 再 llm，写到同一个 `outputs/all/images/`，按 uid 自动去重。
LLM 那一步同样会自动从 unified 反查 url。

> ⚠️ **如果你已经分别跑过 keep 或 llm**，那些图存在 `outputs/keep/`、`outputs/llm/`
> 里。`all` 模式用的是独立的 `outputs/all/images/`，会**不识别已下成果，从 0 重下**。
> 想保留已下，请先把它们硬链接进 all：
> ```bash
> mkdir -p outputs/all/images
> ln outputs/keep/images/* outputs/all/images/ 2>/dev/null || true
> ln outputs/llm/images/*  outputs/all/images/ 2>/dev/null || true
> ls outputs/all/images/ | wc -l
> ```
> 硬链接不占额外磁盘，`all` 启动时会把它们当成"已下载"跳过。

```bash
nohup bash scripts/run_download.sh all --concurrency 16 > logs/all.log 2>&1 &
echo $! > logs/all.pid
tail -f logs/all.log
```

---

## 2. 中途监控

把 `<MODE>` 替换为 `keep` / `llm` / `all`：

```bash
# 后台进程是否还活着
ps -p $(cat logs/<MODE>.pid) && echo "running" || echo "stopped"

# 已下多少图
ls outputs/<MODE>/images/ | wc -l

# 进度条最新一行
tail -1 logs/<MODE>.log

# 错误状态分布（status: ok / http_error / empty_body / error）
python3 -c "
import json, collections
c = collections.Counter()
for line in open('outputs/<MODE>/manifest.jsonl'):
    c[json.loads(line)['status']] += 1
print(dict(c))
"
```

---

## 3. 中途出错？

直接重跑同一条 `nohup bash scripts/run_download.sh ...` 命令。

- 已下载的 `<uid>.jpg` 会被自动跳过（按文件存在性）
- **HTTP 404/410（永久死链）默认会跳过**——脚本启动时读 `errors.jsonl` 过滤
- timeout / 5xx / connection error 仍会自动重试
- manifest.jsonl 是 append-only，不要手动清

> 注意：断点续传是**按 `outputs/<MODE>/images/` 目录扫描**的。
> 如果你换了 mode（比如先 keep 再 all），各自的 `images/` 目录是隔离的，
> 已下文件不会自动跨 mode 复用。需要时用硬链接合并（见 §1 选项 3）。

> 想强制重试 404/410（比如 Flickr 改过 URL 规则）：
> ```bash
> bash scripts/run_download.sh keep --retry_dead
> ```

---

## 4. 跑完后打包回本地

### 4.1 选 A：只回传元数据（manifest 几 MB，最小集）

适合只要 manifest + 代码改动，图片留在服务器后续在服务器跑 GPT-Image：

```bash
cd /data1/zxr/data
tar -czf pico_image_download_meta.tar.gz \
    pico_image_download/outputs/*/manifest.jsonl \
    pico_image_download/outputs/*/errors.jsonl \
    pico_image_download/scripts \
    pico_image_download/src \
    pico_image_download/README.md \
    pico_image_download/docs
ls -lh pico_image_download_meta.tar.gz
```

### 4.2 选 B：完整文件夹（含图片，30-70 GB）

```bash
cd /data1/zxr/data
tar -czf pico_image_download_done.tar.gz pico_image_download/
ls -lh pico_image_download_done.tar.gz
```

体积参考：
| mode | 图片体积 |
|---|---|
| keep | ~30 GB |
| llm  | ~50 GB |
| all  | ~70 GB |

### 4.3 本地接收 + 覆盖

```bash
cd /Users/zhuxiangru/Documents/workspace/t2i_10_concept_grounded_face_edit

scp dell@10.176.40.139:/data1/zxr/data/pico_image_download_done.tar.gz .
# 或者只要 meta：
# scp dell@10.176.40.139:/data1/zxr/data/pico_image_download_meta.tar.gz .

rm -rf pico_image_download/                   # 覆盖前清空（**确认服务器版本是最新再删**）
tar -xzf pico_image_download_done.tar.gz      # 解压回原位
ls -lh pico_image_download/outputs/
```

---

## 5. 关键提醒

- **wrapper 里 python 路径已改成** `/data2/zxr/envs/bagel/bin/python`。不要用裸 `python3`（PEP 668 + 系统 Python 3.12，装不了 tqdm）。
- **/data1 磁盘 97% 已满，488G 空闲**。`all` 全量预算 70 GB，能跑但别同时再开别的占空间任务。
- **Flickr 死链是常态**，预期 ~60% 成功率（404/410）。重跑同命令会自动重试 error 类的（不会重下 ok 的）。
- **smoke test 6/10 已通过**（在 `outputs/smoke_server/`），网络出口能访问 Flickr CDN，可以直接跑全量。

---

## 6. 文件位置速查

```
/data1/zxr/data/
├── pico_image_download/                       下载脚本 + 输出
│   ├── README.md                              脚本使用说明
│   ├── docs/
│   │   ├── SERVER_MIGRATION_PLAN.md           迁移流程（已完成）
│   │   └── RUN_ON_SERVER.md                   ← 本文档
│   ├── scripts/run_download.sh                wrapper（python 已指向 bagel env）
│   ├── src/download_pico_images.py            主脚本
│   ├── outputs/                               下载输出（每个 mode 一个子目录）
│   │   └── smoke_server/                      smoke test 结果
│   └── logs/                                  你 nohup 的日志
└── filter_user_text_experiments/data/
    ├── hc_keep.jsonl                          45 MB  rule-keep 输入
    └── hc_mini_labeled.jsonl                  185 MB LLM-labeled 输入
```

---

## 7. 上下文重启贴这段（给未来的 Claude）

> 我在 dell@10.176.40.139 服务器 `/data1/zxr/data/pico_image_download/` 跑
> pico 图片下载。文档在 `docs/RUN_ON_SERVER.md`，照里面的步骤走。当前问
> 题：[具体问题]。
