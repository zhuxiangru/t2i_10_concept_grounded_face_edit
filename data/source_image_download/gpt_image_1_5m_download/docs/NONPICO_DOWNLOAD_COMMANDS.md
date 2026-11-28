# Non-PICO Source Image Download Commands

This directory records the commands used to download source images for the non-PICO subsets under:

```bash
/home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download
```

Run all commands from that directory unless noted otherwise.

## Current layout

Output root:

```bash
outputs/oi_nonpico/
```

Target counts:

```text
ultraedit             2969
hqedit_edit          13225
hqedit_generate      13147
omniedit_original   247460
omniedit_complex     61248
omniedit_rewrite     14751
```

## Recommended progress check

Use this instead of `ls | wc -l`, because subset directories also contain `manifest.jsonl` and sometimes `errors.jsonl`.

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

python - <<'PY'
from pathlib import Path

targets = {
    "ultraedit": 2969,
    "hqedit_edit": 13225,
    "hqedit_generate": 13147,
    "omniedit_original": 247460,
    "omniedit_complex": 61248,
    "omniedit_rewrite": 14751,
}

root = Path("outputs/oi_nonpico")
exts = {".jpg", ".jpeg", ".png"}

for subset, total in targets.items():
    d = root / subset
    n = sum(
        1 for p in d.iterdir()
        if p.is_file() and p.suffix.lower() in exts
    ) if d.exists() else 0
    left = total - n
    pct = 100 * n / total
    print(f"{subset:18s} {n:8d} / {total:<8d}  left={left:8d}  {pct:6.2f}%")
PY
```

Process check:

```bash
pgrep -af 'download_hf_tar_window|download_omniedit_parquet_merged|run_omniedit_parquet_merged'
```

Disk check:

```bash
df -h /home/featurize/work
du -sh outputs/oi_nonpico/ outputs/oi_nonpico/_parquet_tmp_omniedit_merged 2>/dev/null
```

## UltraEdit

UltraEdit uses the HF tar streaming downloader.

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

nohup bash scripts/run_hf_tar.sh ultraedit \
    > logs/hf_ultraedit.log 2>&1 &
```

Equivalent direct command:

```bash
nohup python -m src.download_hf_tar_window \
    --subset ultraedit \
    --tsv ../filter_user_text_experiments/data/output/04_need_ids/ultraedit.tsv \
    --output_dir outputs/oi_nonpico/ultraedit \
    > logs/hf_ultraedit.log 2>&1 &
```

## HQ-Edit edit subset

HQ-Edit source images are downloaded through the HF tar streaming downloader. The parquet route is not used for HQ-Edit because its parquet schema/ids do not match the needed source references.

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

nohup bash scripts/run_hf_tar.sh hqedit_edit \
    > logs/hf_hqedit_edit.log 2>&1 &
```

Equivalent direct command:

```bash
nohup python -m src.download_hf_tar_window \
    --subset hqedit \
    --tsv ../filter_user_text_experiments/data/output/04_need_ids/hqedit_edit.tsv \
    --output_dir outputs/oi_nonpico/hqedit_edit \
    > logs/hf_hqedit_edit.log 2>&1 &
```

## HQ-Edit generate subset

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

nohup bash scripts/run_hf_tar.sh hqedit_generate \
    > logs/hf_hqedit_generate.log 2>&1 &
```

Equivalent direct command:

```bash
nohup python -m src.download_hf_tar_window \
    --subset hqedit \
    --tsv ../filter_user_text_experiments/data/output/04_need_ids/hqedit_generate.tsv \
    --output_dir outputs/oi_nonpico/hqedit_generate \
    > logs/hf_hqedit_generate.log 2>&1 &
```

## OmniEdit original / complex / rewrite

Use the merged parquet downloader for OmniEdit. It downloads each OmniEdit parquet once and writes hits into all requested subset directories.

Recommended command:

```bash
cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

nohup bash scripts/run_omniedit_parquet_merged.sh \
    --start 0 --prefetch 1 \
    > logs/parquet_merged.log 2>&1 &
echo $! > logs/parquet_merged.pid
```

Resume from a known parquet index:

```bash
nohup bash scripts/run_omniedit_parquet_merged.sh \
    --start <PARQUET_INDEX> --prefetch 1 \
    > logs/parquet_merged.log 2>&1 &
echo $! > logs/parquet_merged.pid
```

Current run used this restart point after earlier tar/parquet partial work:

```bash
nohup bash scripts/run_omniedit_parquet_merged.sh \
    --start 102 --prefetch 1 \
    > logs/parquet_merged.log 2>&1 &
echo $! > logs/parquet_merged.pid
```

Direct command equivalent:

```bash
nohup python -m src.download_omniedit_parquet_merged \
    --subsets omniedit_original,omniedit_complex,omniedit_rewrite \
    --start 102 --prefetch 1 \
    > logs/parquet_merged.log 2>&1 &
echo $! > logs/parquet_merged.pid
```

Watch latest merged parquet progress:

```bash
tail -f logs/parquet_merged.log
```

Short status tail:

```bash
tail -40 logs/parquet_merged.log | tr '\r' '\n' | tail -20
```

## Notes

- The tar downloader writes images atomically and skips any UID whose image already exists on disk.
- The merged parquet downloader also skips existing UID images and appends successful writes to each subset's `manifest.jsonl`.
- `--prefetch 1` double-buffers parquet downloading and row-group reading. It is the default speed-up setting used for the current OmniEdit run.
- Do not judge completion with `ls outputs/oi_nonpico/<subset> | wc -l`; that counts metadata files too.
- If a process dies, inspect the latest log and current image counts before restarting. Restart from the last failed or partially processed parquet index when using the merged parquet downloader.
- For OmniEdit, prefer the merged parquet downloader over three independent tar runs. It saves bandwidth by reading each parquet once and serving original/complex/rewrite together.
