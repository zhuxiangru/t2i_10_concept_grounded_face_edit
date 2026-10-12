# Featurize 迁移与运维手册

> **归档文档（2026-06 之前）。** 记录当时迁移到 Featurize 的过程，文中路径为当时的
> 目录结构（`pico_image_download/`、`outputs/oi_all/` 等），现已合并重构为
> `pico_download/`（源图 `outputs/source_images/`、生成图 `outputs/target_images/`）。
> 当前用法见项目根目录 `README.md`。

把 OGEF 项目的工作环境从 dell 服务器迁到 featurize GPU 云的完整说明。
这份文档既是迁移记录，也是"换机器后冷启动"的入口——任何时候 ssh 进
featurize 想接着干活，先读这一份。

---

## 0. 项目背景（30 秒上下文）

**目标**：构建 human-centric 图像编辑数据集（复用 src + instruction，
用 GPT-Image 重新生成 tgt）。

**当前阶段**：src 图片已经下完（66,486 张），下一步是用 GPT-Image API
重新生成 tgt 图片。

**漏斗**：
```
unified_instructions.jsonl  2,174,385 条
   ├── rule_keep            25,657
   ├── rule_pending → LLM   717,931 (已跑 ~26.6 万)
   │     └── hc=true        ~94k (40.9% 通过率)
   └── rule_drop            1,430,797
最终 human-centric 池: 119,760 条
   └── 可下载 src 图（pico/*）: 66,486 张 ← 我们当前的成果
```

---

## 1. 三台机器的角色分工

| 机器 | 用途 | 状态 |
|---|---|---|
| **本地 Mac** | 写代码、调试、看文档 | 磁盘紧张（剩 ~2 GB），数据**不要**回传到这里 |
| **dell 服务器** (`dell@10.176.40.139`) | 历史工作机，跑过 rule_filter / hc_filter / 第一轮 src 下载 | 数据完整保留作云端备份；磁盘 97% 满 |
| **featurize** (`featurize@workspace.featurize.cn:26448`) | **现工作机**，从这里开始所有新任务 | 6.3 TB 空闲磁盘 |

---

## 2. SSH 进 Featurize

```bash
ssh -p 26448 featurize@workspace.featurize.cn
# 密码: 1c8496fa
cd /home/featurize/work/t2i_10_concept_grounded_face_edit
```

如果你 Mac 上装了 sshpass：
```bash
sshpass -p '1c8496fa' ssh -p 26448 featurize@workspace.featurize.cn
```

或用 expect 脚本（见 §8 配套脚本）。

---

## 3. Featurize 上的目录布局

```
/home/featurize/work/t2i_10_concept_grounded_face_edit/
├── README.md
├── code/
├── docs/
│
├── filter_user_text_experiments/       ← LLM 文本筛选 (rule + LLM 二筛)
│   ├── src/
│   ├── scripts/
│   ├── data/
│   │   ├── unified_instructions.jsonl  (2.0 GB) 总输入
│   │   ├── hc_keep.jsonl               (45 MB) 规则保留 25,657 条
│   │   ├── hc_pending.jsonl            (657 MB) 待 LLM 二筛
│   │   ├── hc_mini_labeled.jsonl       (465 MB) LLM 已标注 ~26.6w 条
│   │   ├── source_dataset/             pico + UCSC-VLAA 原始数据
│   │   └── v2/                         以前版本
│   └── ...
│
├── pico_image_download/                ← src 图片下载工具与产物
│   ├── README.md
│   ├── data/
│   │   └── train-images-boxable-with-rotation.csv  (609 MB) Open Images 映射
│   ├── src/
│   │   ├── download_pico_images.py     (Flickr 路径，已弃用)
│   │   └── download_via_openimages.py  (Open Images S3 路径，主用)
│   ├── scripts/
│   │   ├── run_oi.sh                   smoke / keep / llm / all 一键 wrapper
│   │   ├── run_download.sh             Flickr wrapper（保留作历史）
│   │   └── fetch_oi_csv.sh             下 Open Images 元数据 CSV
│   ├── docs/
│   │   ├── RUN_VIA_OPENIMAGES.md       Open Images 路径手册（推荐）
│   │   ├── RUN_ON_SERVER.md            Flickr 路径手册（已废弃）
│   │   ├── SERVER_MIGRATION_PLAN.md    早期 dell 服务器迁移记录
│   │   └── upstream/
│   │       ├── pico_banana_400k_README.md       Apple 官方 README 镜像
│   │       └── apple_map_openimage_url_to_local.py  Apple 官方 mapping 脚本
│   └── outputs/
│       ├── oi_all/                     ★主结果★
│       │   ├── images/      (66,486 张 .jpg, ~20 GB)
│       │   ├── manifest.jsonl          每条尝试一行
│       │   └── errors.jsonl            失败 (实际为 0)
│       └── oi_smoke/                   30 张 smoke 结果
│
├── motivation_baselines_experiments/   motivation 实验
└── ...
```

---

## 4. Python 环境

| 项 | 值 |
|---|---|
| 默认 Python | `/environment/miniconda3/bin/python` (Python 3.11.8) |
| requests | 2.31.0 ✅ |
| tqdm | 4.65.0 ✅ |
| GPU | ⚠️ 这台 nvidia-smi 不工作，**没有 GPU**（CPU-only 镜像） |

**重要**：所有脚本里写的 `python3` 默认就走这个 conda 环境，不需要 source
任何东西。如果以后切到带 GPU 的镜像，路径会变（要重新探测）。

如果脚本里写死了 `/data2/zxr/envs/bagel/bin/python`（dell 上的路径），
要改成 `/environment/miniconda3/bin/python` 或简单的 `python3`。

---

## 5. 已完成的事（按时间顺序）

| 阶段 | 状态 | 输出 |
|---|---|---|
| 1. unify 9 个子集到 unified_instructions.jsonl | ✅ | 2,174,385 条 |
| 2. rule filter 筛 human-centric | ✅ | hc_keep 25,657 + hc_pending 717,931 |
| 3. LLM 二筛（GPT-5.4-mini） | 🟡 部分完成 | 已跑 ~26.6w / 71.7w，hc=true 94k |
| 4. Flickr 路径下 src 图 | ❌ 失败弃用 | 限流严重，35h 只下 ~1900 张 |
| 5. **Open Images S3 路径下 src 图** | ✅ 完美 | **66,486 张，零失败** |
| 6. GPT-Image 生成 tgt | ⬜ 下一步 | 待开始 |

---

## 6. 接下来的任务

### 6.1 Smoke test 验证环境（必做，验证迁移成功）

```bash
ssh -p 26448 featurize@workspace.featurize.cn
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download

# 跑 5 张图的 smoke（如果 oi_smoke 已经存在，skip 已下，重跑只验证代码可跑）
bash scripts/run_oi.sh smoke --max_records 5
# 期望：to download 0（5 张已经在 oi_smoke 里，断点续传跳过）
# 或: to download 5, ok=5

# 验证主集是否完整
ls outputs/oi_all/images/ | wc -l    # 期望 66486
du -sh outputs/oi_all/images/         # 期望 ~20G
```

### 6.2 sample_for_smoke：从 66486 张里采样

挑出对你 motivation 最有用的 N 条（按 operation_type 排除 stylize_symbolic）：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/filter_user_text_experiments
python3 -m src.sample.sample_for_smoke \
    --keep    data/hc_keep.jsonl \
    --labeled data/hc_mini_labeled.jsonl \
    --unified data/unified_instructions.jsonl \
    --n       200 \
    --out     data/smoke_200.jsonl
```

输出 `smoke_200.jsonl` 含 (uid, instruction, src_image_ref) 三元组，每个
operation_type 类别均匀分配名额。

### 6.3 GPT-Image 生成 tgt

```bash
# 还没写，预计：
#   src_path = pico_image_download/outputs/oi_all/images/<uid>.jpg
#   prompt   = instruction
#   model    = gpt-image-2-2025-... (具体型号待定)
# 输出   :  outputs/gen_tgt/images/<uid>.jpg
```

写新脚本前先和我商量。

---

## 7. 维护与同步

### 7.1 把 featurize 上的更新同步到 dell（保险备份）

featurize 是工作机，dell 是备份。如果 featurize 上有新数据想推回 dell：

```bash
# 在 dell 上拉
ssh dell@10.176.40.139
mkdir -p /data1/zxr/featurize_backup
rsync -av --progress -e "ssh -p 26448" \
    featurize@workspace.featurize.cn:/home/featurize/work/t2i_10_concept_grounded_face_edit/ \
    /data1/zxr/featurize_backup/
```

但 dell 磁盘已 97% 满，**只同步代码 + manifest，不同步图片**：

```bash
rsync -av --progress -e "ssh -p 26448" \
    --exclude 'outputs/*/images' \
    --exclude '*.tar.gz' \
    featurize@workspace.featurize.cn:/home/featurize/work/t2i_10_concept_grounded_face_edit/ \
    /data1/zxr/featurize_backup/
```

### 7.2 把 featurize 上的代码改动拉回本地 Mac（用于 git diff / 看代码）

```bash
# 在本地 Mac
cd /Users/zhuxiangru/Documents/workspace
rsync -av --progress -e "ssh -p 26448" \
    --include 'pico_image_download/src/***' \
    --include 'pico_image_download/scripts/***' \
    --include 'pico_image_download/docs/***' \
    --include 'filter_user_text_experiments/src/***' \
    --include 'filter_user_text_experiments/scripts/***' \
    --exclude 'outputs/*/images/*' \
    --exclude '*.jsonl' \
    featurize@workspace.featurize.cn:/home/featurize/work/t2i_10_concept_grounded_face_edit/ \
    t2i_10_concept_grounded_face_edit/
```

---

## 8. 配套脚本

为了避免每次手敲密码，本地 Mac 上有个 expect 包装可用（仅用于探测命令）：

```bash
cat > /tmp/feat_run.exp << 'EOF'
#!/usr/bin/expect -f
set timeout 60
spawn ssh -o StrictHostKeyChecking=accept-new -o LogLevel=error -p 26448 \
    featurize@workspace.featurize.cn [lrange $argv 0 end]
expect {
    "*?assword:*" { send "1c8496fa\r"; exp_continue }
    "*yes/no*" { send "yes\r"; exp_continue }
    eof
}
EOF
chmod +x /tmp/feat_run.exp

# 用法：
/tmp/feat_run.exp "ls /home/featurize/work/t2i_10_concept_grounded_face_edit/pico_image_download/outputs/oi_all/images/ | wc -l"
```

---

## 9. 上下文重启时贴这段（给未来的 Claude）

> 我在 featurize@workspace.featurize.cn:26448（密码 1c8496fa）上接着做
> OGEF 数据集构建。工作目录 `/home/featurize/work/t2i_10_concept_grounded_face_edit/`。
> 已完成 src 图下载 66486 张（在 `pico_image_download/outputs/oi_all/images/`）。
> 详细文档在 `pico_image_download/docs/MIGRATE_TO_FEATURIZE.md`。
> 当前问题：[具体问题]

---

## 10. 紧急回滚

如果 featurize 实例挂了或被重置，所有数据可以从 dell 重新拉一份：

```bash
# 在 dell 上重新打包并传到 featurize（参照 dell 上 /data1/zxr/data/pico_image_download 的内容）
ssh dell@10.176.40.139
cd /data1/zxr/data
ls pico_oi_*.tar.gz
# 重新跑 §3 的 scp 链路即可
```

dell 上 `/data1/zxr/data/pico_image_download/` 是完整副本，可以无损恢复。
