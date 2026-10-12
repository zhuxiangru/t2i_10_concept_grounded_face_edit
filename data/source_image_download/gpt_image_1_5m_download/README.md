# nonpico_image_download

> 命名说明 (2026-07-29): 本目录对应 **GPT-Image-Edit-1.5M** 的非 pico 子集
> (hqedit / omniedit / ultraedit). 不叫 gpt-image-400k —— 400K 是 Pico-Banana
> 的量级. 目录名保持 nonpico 不变: 绝对路径与 outputs/oi_nonpico/ 已被下游
> manifest / 文档引用, 物理改名会断链.

Download src images for **non-pico** subsets of GPT-Image-Edit-1.5M
(hqedit / omniedit / ultraedit) by **streaming** HuggingFace tar.gz parts
through Python without ever writing the full tar to disk.

> Sister project: `pico_image_download/` handles the pico/* subsets via
> Open Images S3 mirror. This project handles everything else.

## Why streaming

The dataset has 175 omniedit parts × 20 GB = **3.5 TB**. Cat'ing them into a
single tar.gz would require ~7 TB peak disk. Featurize's free tier caps at
350 GB. So we never write the tar to disk — we chain all part URLs end-to-end
via HTTP and pipe through Python's `tarfile` (mode='r|gz' = streaming).

**Disk peak**: ~1 KB working buffer + `outputs/` size only.

## Layout

```
nonpico_image_download/
├── README.md                          # this file
├── docs/
│   └── RUN_ON_FEATURIZE.md            # operator manual
├── src/
│   └── download_hf_tar_streaming.py   # streaming downloader
├── scripts/
│   └── run_hf_tar.sh                  # one-key wrapper
├── data/                              # (empty; ID lists live in filter_user_text)
├── outputs/oi_nonpico/<subset>/       # extracted src images
│   ├── ultraedit/<uid>.jpg
│   ├── hqedit_edit/<uid>.jpg
│   ├── ...
└── logs/                              # nohup logs (you tee here)
```

## Inputs

ID candidate lists (TSV: `uid \t ref_in_tar`) live in
`../filter_user_text_experiments/data/output/04_need_ids/`:

| TSV | Records | HF parts streamed |
|---|---|---|
| `ultraedit.tsv` | 2,969 | 4 (~80 GB) |
| `hqedit_edit.tsv` | 13,225 | 33 (~660 GB) |
| `hqedit_generate.tsv` | 13,147 | 33 (same parts as hqedit_edit, 87% ref overlap) |
| `omniedit_original.tsv` | 247,460 | 175 (~3.5 TB) |
| `omniedit_complex.tsv` | 61,248 | 175 (same parts) |
| `omniedit_rewrite.tsv` | 14,751 | 175 (same parts) |
| **Total** | **352,800 uids** | up to ~4.2 TB streamed, ~120 GB extracted |

**Important**: `hqedit_edit` and `hqedit_generate` share the same 33 tar.gz
parts (87% of refs overlap). Same for omniedit_original/complex/rewrite
sharing the same 175 parts. To save bandwidth, you'd ideally combine the
ID lists and stream each archive only once. Current wrapper streams them
separately — see "Optimization" below.

## Quick start

```bash
ssh -p 26448 featurize@workspace.featurize.cn
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

# Smoke test: smallest subset (~80 GB streaming, ~1 GB output)
nohup bash scripts/run_hf_tar.sh ultraedit > logs/hf_ultraedit.log 2>&1 &
echo $! > logs/hf_ultraedit.pid

tail -f logs/hf_ultraedit.log
```

After ultraedit succeeds, run the others:

```bash
nohup bash scripts/run_hf_tar.sh hqedit_edit       > logs/hf_hqedit_edit.log 2>&1 &
nohup bash scripts/run_hf_tar.sh hqedit_generate   > logs/hf_hqedit_generate.log 2>&1 &
nohup bash scripts/run_hf_tar.sh omniedit_original > logs/hf_omniedit_original.log 2>&1 &
nohup bash scripts/run_hf_tar.sh omniedit_complex  > logs/hf_omniedit_complex.log 2>&1 &
nohup bash scripts/run_hf_tar.sh omniedit_rewrite  > logs/hf_omniedit_rewrite.log 2>&1 &
```

## Resume semantics

- **Filesystem-level resume**: Re-running the same wrapper command is safe.
  The script scans `outputs/<subset>/` and skips uids whose `<uid>.jpg`
  already exists. Network stream restarts from part001 every time, but only
  missing files get written.
- **No mid-stream resume**: If the network drops mid-stream, you lose progress
  on the current part. Re-run the whole subset; existing files are kept.

## Monitoring

```bash
# Latest progress line
tail -1 logs/hf_<subset>.log

# How many images downloaded so far
ls outputs/oi_nonpico/<subset>/ | wc -l

# Process alive?
ps -p $(cat logs/hf_<subset>.pid) && echo running || echo stopped
```

## Speed expectations

Featurize → HuggingFace measured at ~5-8 MB/s (much slower than
Open Images S3 at ~87 MB/s). At 6 MB/s:

- ultraedit (80 GB): **~4 hours**
- hqedit (660 GB): **~30 hours**
- omniedit (3.5 TB): **~7 days**

Total sequential: **~10 days**.

## Optimization (TODO)

Currently each subset streams its own copy of the parts. Big wins available:

1. **Merge hqedit_edit + hqedit_generate**: build one combined ref→uids dict
   covering both, stream the 33 hqedit parts **once**. Halves hqedit time.
2. **Merge omniedit 3 subsets**: stream 175 omniedit parts once. Cuts
   omniedit time from ~21 days down to ~7 days.

Implementation: extend wrapper with `--mode hqedit_all` / `omniedit_all`,
which loads multiple TSVs into the same dict.

## Output naming convention

Same as `pico_image_download/`: `outputs/oi_nonpico/<subset>/<uid>.jpg`,
where `uid` matches the unified jsonl. Multiple uids can share the same
underlying tar member (e.g., hqedit_edit and hqedit_generate sometimes
reference the same `input/00069251.png`); each uid gets its own copy.
