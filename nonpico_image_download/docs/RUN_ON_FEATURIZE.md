# 在 Featurize 上跑 nonpico_image_download — 操作手册

冷启动（换机器或上下文重启）后只需读这一份就够。

服务器：`featurize@workspace.featurize.cn:26448`
工作目录：`/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/`
Python：`/environment/miniconda3/bin/python`（已带 requests + tqdm）

---

## 0. 进 Featurize

```bash
ssh -p 26448 featurize@workspace.featurize.cn
# 密码：1c8496fa
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download
```

---

## 1. 第一次运行：smoke test（ultraedit）

ultraedit 是最小子集（4 parts × 20 GB = 80 GB），用来验证流式下载链路通畅。

```bash
mkdir -p logs
nohup bash scripts/run_hf_tar.sh ultraedit > logs/hf_ultraedit.log 2>&1 &
echo $! > logs/hf_ultraedit.pid

# 监控（Ctrl+C 退出 tail，不停下载）
tail -f logs/hf_ultraedit.log
```

**期望结果**（约 4 小时跑完）：
```
✅ DONE: subset=ultraedit
  tar members scanned:   ~10,000
  refs hit (in tsv):      2,969
  newly extracted:        2,969
  output dir:             outputs/oi_nonpico/ultraedit
```

跑完后看几张图：
```bash
ls outputs/oi_nonpico/ultraedit/ | head -3
# gie_0022807024634332.jpg
# gie_002f86eb66ef1247.jpg
# gie_00318b4f8792b689.jpg

file outputs/oi_nonpico/ultraedit/$(ls outputs/oi_nonpico/ultraedit/ | head -1)
# JPEG image data, ...
```

---

## 2. 全量下载（按子集大小依次启动）

由于 HF 下载慢（5-8 MB/s），不要一次性并发跑多个子集（带宽分摊更慢）。**串行跑**：

```bash
# 1. ultraedit（最小，~4 小时）
nohup bash scripts/run_hf_tar.sh ultraedit > logs/hf_ultraedit.log 2>&1 &

# 等 ultraedit 完成后

# 2. hqedit_edit（中型，~30 小时）
nohup bash scripts/run_hf_tar.sh hqedit_edit > logs/hf_hqedit_edit.log 2>&1 &

# 3. hqedit_generate（同样的 part 文件，但用不同的 ID 列表，~30 小时）
nohup bash scripts/run_hf_tar.sh hqedit_generate > logs/hf_hqedit_generate.log 2>&1 &

# 4. omniedit_original（最大，~7 天）
nohup bash scripts/run_hf_tar.sh omniedit_original > logs/hf_omniedit_original.log 2>&1 &

# 5. omniedit_complex
nohup bash scripts/run_hf_tar.sh omniedit_complex > logs/hf_omniedit_complex.log 2>&1 &

# 6. omniedit_rewrite
nohup bash scripts/run_hf_tar.sh omniedit_rewrite > logs/hf_omniedit_rewrite.log 2>&1 &
```

> **提醒**：hqedit 那 33 个 part 会被下载两次（一次为 hqedit_edit，一次为 hqedit_generate）。同理 omniedit 175 个 part 会被下载三次。这是已知低效；要优化看 README §"Optimization"。

---

## 3. 中途监控

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

# 进度（最新一行，含字节数 + 速度）
tail -1 logs/hf_<subset>.log

# 已下图片数
ls outputs/oi_nonpico/<subset>/ | wc -l

# 后台进程是否还活着
ps -p $(cat logs/hf_<subset>.pid) && echo running || echo stopped

# 看错误（如果有）
grep -i 'error\|exception\|failed' logs/hf_<subset>.log | head
```

---

## 4. 中途出错怎么办

### 4.1 网络中断 / 进程被 kill

直接重跑同条命令。脚本会扫 `outputs/<subset>/` 跳过已存在的 `<uid>.jpg`，
只下载缺失的。

```bash
# 重跑同一个子集（断点续跑）
nohup bash scripts/run_hf_tar.sh ultraedit > logs/hf_ultraedit_retry.log 2>&1 &
```

注意：流式下载 **没有 byte-level resume**，每次重跑都从 part001 从头流，
但只解出还缺的文件。所以频繁中断会浪费带宽。

### 4.2 磁盘满了

featurize 350 GB 限额。监控：
```bash
df -h /home/featurize/work | tail -1
```

如果接近上限：
- 检查是不是有什么意外在写盘（streaming 不会）
- 看 `outputs/oi_nonpico/` 总占用：`du -sh outputs/oi_nonpico/`
- 全量预算 ~120 GB，加上 pico 的 20 GB = ~140 GB，应该够

### 4.3 HF 限速 / 拒绝连接

`download_hf_tar_streaming.py` 内置 5 次重试（指数退避）。如果一直失败：
```bash
# 看具体错误
grep -A 2 'attempt.*failed' logs/hf_<subset>.log | tail -10
```

考虑等几分钟再试，或者换 HF 镜像（修改 `HF_BASE` 常量）。

---

## 5. 完成后的验证

```bash
# 1. 数量对得上 TSV 行数（少数可能因为 tar 内文件缺失）
for s in ultraedit hqedit_edit hqedit_generate omniedit_original omniedit_complex omniedit_rewrite; do
  expected=$(wc -l < ../filter_user_text_experiments/data/output/04_need_ids/${s}.tsv)
  actual=$(ls outputs/oi_nonpico/$s/ 2>/dev/null | wc -l)
  echo "  $s: $actual / $expected"
done

# 2. 空间占用
du -sh outputs/oi_nonpico/*

# 3. 抽样查看图片是否合法
for f in $(ls outputs/oi_nonpico/ultraedit/ | head -3); do
  file outputs/oi_nonpico/ultraedit/$f
done
```

---

## 6. 6 种模式速查

| 模式 | TSV 行数 | HF 流量 | 输出 | 估时（6 MB/s）|
|---|---|---|---|---|
| `ultraedit` | 2,969 | ~80 GB | ~1 GB | 4 h |
| `hqedit_edit` | 13,225 | ~660 GB | ~5 GB | 30 h |
| `hqedit_generate` | 13,147 | ~660 GB | ~5 GB | 30 h |
| `omniedit_original` | 247,460 | ~3.5 TB | ~80 GB | 7 d |
| `omniedit_complex` | 61,248 | ~3.5 TB | ~20 GB | 7 d |
| `omniedit_rewrite` | 14,751 | ~3.5 TB | ~5 GB | 7 d |

---

## 7. 关键文件位置

```
/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/
├── README.md                                  设计文档
├── docs/RUN_ON_FEATURIZE.md                   ← 你正在读的文件
├── scripts/run_hf_tar.sh                      wrapper（6 种模式）
├── src/download_hf_tar_streaming.py           核心流式下载
├── outputs/oi_nonpico/<subset>/<uid>.jpg      最终图片
└── logs/hf_<subset>.log + .pid                运行日志和 PID
```

```
../filter_user_text_experiments/data/output/04_need_ids/
├── ultraedit.tsv          (2,969 lines)
├── hqedit_edit.tsv        (13,225 lines)
├── hqedit_generate.tsv    (13,147 lines)
├── omniedit_original.tsv  (247,460 lines)
├── omniedit_complex.tsv   (61,248 lines)
└── omniedit_rewrite.tsv   (14,751 lines)
```

---

## 8. 上下文重启时贴这段（给未来的 Claude）

> 我在 featurize@workspace.featurize.cn:26448（密码 1c8496fa）上跑非 pico
> 子集的 src 图流式下载。代码和文档在
> `/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download/`。
> 操作手册：`docs/RUN_ON_FEATURIZE.md`。当前问题：[具体问题]。
