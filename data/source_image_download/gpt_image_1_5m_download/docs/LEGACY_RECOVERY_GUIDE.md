> 历史恢复指南：不代表当前下载范围。当前项目决定以 SOURCE_IMAGE_PROVENANCE_DECISION.md 为准；旧路径由兼容链接支持。

# GPT-Image-Edit 图片下载与恢复

本目录保存 GPT-Image-Edit-1.5M 中 **OmniEdit、UltraEdit** 的下载程序和筛选清单。
本次已删除 `outputs/source_images/` 与 `outputs/target_images/` 中的图片，并删除两个子集的旧 `manifest.jsonl` 下载记录。恢复依据是保留的 `data/need_ids/*.tsv`；重新抽取图片时会自动生成新的下载记录。

## 一键重新下载、抽取

在下面的目录运行：

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/gpt_image_1_5m_download
bash scripts/run_download_images.sh
```

该入口会通过 `nohup` 在后台分别启动 UltraEdit、OmniEdit 下载任务，自动创建源图和目标图目录。
**入口约 30 秒后返回，只表示任务已经启动，不表示图片已经恢复完成。不要重复启动同一子集。**

程序下载 Hugging Face 数据集 `UCSC-VLAA/GPT-Image-Edit-1.5M` 的 `gpt-edit/` 压缩包分卷，
按 TSV 清单抽取 `input/` 和 `output/` 图片。目标图是上游已经生成的 GPT-Image-1 编辑结果，
本地只下载、解包，不调用图片生成 API。

也可以只运行一个子集（以下命令前台运行；不要与一键入口同时执行）：

```bash
bash scripts/run_hf_tar.sh ultraedit
bash scripts/run_hf_tar.sh omniedit
```

## 恢复后的目录结构

```text
gpt_image_1_5m_download/
├── README.md
├── data/
│   └── need_ids/
│       ├── omniedit.tsv
│       └── ultraedit.tsv
├── scripts/
│   ├── run_download_images.sh       # 一键启动两个子集
│   ├── run_hf_tar.sh                # 单个子集的入口
│   └── make_need_tsv.py             # 根据筛选结果重新生成清单
├── src/
│   └── download_hf_tar_window.py    # 下载分卷并抽取图片
├── logs/
│   ├── hf_omniedit.log
│   └── hf_ultraedit.log
└── outputs/
    ├── source_images/
    │   ├── omniedit/
    │   │   ├── <原始图片ID>.jpg
    │   │   └── manifest.jsonl       # 重新抽取时自动生成，包含源图/目标图记录
    │   └── ultraedit/
    │       ├── <原始图片ID>.jpg
    │       └── manifest.jsonl
    ├── target_images/
    │   ├── omniedit/
    │   │   └── <原始图片ID>.jpg
    │   └── ultraedit/
    │       └── <原始图片ID>.jpg
    └── manifests/                 # 原有历史元数据，清理不涉及
```

发生写入错误时，源图子目录还会生成 `errors.jsonl`。
文件名取上游路径的 basename，并使用 `.jpg` 后缀；程序直接保存原始图片字节，不重新编码，
因此后缀不一定等于图片内部格式。同一子集的 input/output 保存到不同目录。

## 必须保留的恢复文件

- `data/need_ids/omniedit.tsv`、`data/need_ids/ultraedit.tsv`：决定恢复哪些图片，当前已同时包含 input 和 output。
- `scripts/`、`src/`：保留现有下载程序。

**使用现有 TSV 恢复，无需重新跑筛选，也无需重新生成 TSV。**
只有确实要根据筛选结果更新清单时，才执行下面的命令（会覆盖现有清单，需先另行备份）：

```bash
python3 scripts/make_need_tsv.py --out_dir data/need_ids --with_output
```

重新生成清单需要原来的 `hc_labeled.jsonl` 输入。必须使用 `--with_output`，否则只列源图。

## 恢复范围与例外

2026-10-27 清理前按文件名核对：

| 子集 | 现存源图 | 现存目标图 | 源图中不在当前清单的数量 |
|---|---:|---:|---:|
| UltraEdit | 3,995 | 3,744 | 251 |
| OmniEdit | 285,039 | 251,475 | 8,477 |

- 现存目标图全部被当前清单覆盖。
- 现存源图中有 **8,728 张**不在当前清单：8,725 张已被人物筛选排除，另 3 张未在当前筛选元数据中定位。
- 这 8,728 张不属于本次一键恢复范围；清理后直接运行现有脚本不会恢复它们。
- 当前清单还包含清理前尚未落盘的图片。因此恢复目标是“清单所列图片”，不是按原来文件总数复刻目录。
- 清单按实际输出文件名去重后，每侧目标数：UltraEdit 3,744 张、OmniEdit 291,116 张。
- 当前恢复方案基于本地代码与清单核对；尚未通过完整重新下载验证，上游文件必须继续可访问。

## 运行环境、流量与中断

需要 Bash、Python 3，以及可用的 `hf` 命令或 `wget`。下载器优先使用 `hf download`，
没有 `hf` 时回退到 `wget -c`。单子集入口优先使用 `/environment/miniconda3/bin/python`，
不存在时使用 `python3`。现有总入口写死了上述项目路径；迁移机器后需修改其中的 `cd`。

OmniEdit 共 175 个分卷，脚本估算约 3.5TB 下载流量；UltraEdit 共 4 个分卷，约 80GB。
程序边下载边抽取，已消费的分卷会删除，不需要把全部上游包同时存到磁盘。
但必须为恢复后的图片及多个约 20GB 的临时分卷预留空间；两个子集并行时临时占用也会叠加。
默认临时目录分别是 `/tmp/gie_parts_omniedit`、`/tmp/gie_parts_ultraedit`。

中断后，先确认旧任务已经退出，再重跑同一入口。程序按磁盘上图片是否存在跳过已抽取图片，
恢复不依赖旧 manifest；旧记录已删除，重新抽取成功的图片会写入新的 `manifest.jsonl`。后续中断续跑时，新记录继续追加。不过压缩流仍需从开头重新遍历，
已消费并删除的分卷可能需要重新下载；这不是整个压缩流的任意位置续传。

## 查看进度与核验完整性

```bash
tail -n 30 logs/hf_ultraedit.log
tail -n 30 logs/hf_omniedit.log
```

不要仅凭入口返回或日志出现 `DONE` 判断完整。下载任务结束后，在本目录运行以下只读检查，
两侧的 `missing` 都为 0 才表示清单对应文件全部存在；这不替代图片内容完整性校验。

```bash
python3 - <<'PY_CHECK'
from pathlib import Path
import os

for subset in ('ultraedit', 'omniedit'):
    expected = {'source_images': set(), 'target_images': set()}
    with open(f'data/need_ids/{subset}.tsv') as f:
        for line in f:
            if not line.strip():
                continue
            _, ref = line.rstrip().split('\t', 1)
            side = 'target_images' if '/output/' in ref else 'source_images'
            expected[side].add(Path(ref).stem + '.jpg')
    for side, names in expected.items():
        folder = Path('outputs') / side / subset
        actual = {e.name for e in os.scandir(folder) if e.is_file()} if folder.is_dir() else set()
        print(subset, side, 'expected=', len(names), 'missing=', len(names - actual))
PY_CHECK
```
