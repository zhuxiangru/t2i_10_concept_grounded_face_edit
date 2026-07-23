# pico_image_download

Download src images for the pico/* subsets (pico/sft, pico/preference,
pico/multi-turn) of GPT-Image-1.5M. These are the only subsets with publicly
fetchable Flickr URLs in `src_image_ref`. Other subsets (hqedit, omniedit,
ultraedit) need a separate HF dataset download path.

## Layout

```
pico_image_download/
├── scripts/
│   └── run_download.sh         wrapper with smoke / keep / llm / all presets
├── src/
│   └── download_pico_images.py main downloader (threaded, resumable, retry)
├── outputs/                    image dirs + manifest.jsonl + errors.jsonl
└── logs/                       runtime logs (you redirect here yourself)
```

## Inputs

The downloader reads from existing labeled jsonl files in
`filter_user_text_experiments/data/`:

* `hc_keep.jsonl`         25,657 rule-kept pico records (always ready)
* `hc_mini_labeled.jsonl` LLM-labeled pico records (filter `hc_llm.is_human_centric=true`)

Both are filtered to pico-only and to URLs that start with `http`.

## Output structure (per run)

```
outputs/<mode>/
├── images/<uid>.jpg     image files (also .png/.webp depending on URL)
├── manifest.jsonl       one row per attempted download: {uid, url, path, status, http_code, bytes, error}
└── errors.jsonl         only failed rows (subset of manifest)
```

## Resume semantics

* On startup, the downloader scans `images/` and skips uids whose file exists.
* Failed records (in `errors.jsonl`) are NOT written to `images/`, so re-running
  the same command will retry them automatically.
* Multiple runs writing to the same `--output_dir` is safe (atomic rename per file).

## Quick start

```bash
cd pico_image_download

# 1. Smoke test (50 images, ~30s)
bash scripts/run_download.sh smoke

# 2. Full rule-keep set (~25,657 images, ~30 min @ 16 threads)
bash scripts/run_download.sh keep

# 3. LLM-passed pico (~40,829 images)
bash scripts/run_download.sh llm

# 4. Everything (rule-keep + LLM, ~66,486 images, deduped)
bash scripts/run_download.sh all
```

Pass through args after the mode:

```bash
bash scripts/run_download.sh smoke --max_records 10 --concurrency 8
```

## Failure modes to expect

Flickr URLs go stale. Common errors:
* `HTTP 404` — image was deleted by the owner. Permanent.
* `HTTP 403` — rate-limited or geo-blocked. Often clears on retry.
* `Timeout`  — slow Flickr CDN region. Retried automatically.

After a run, check the breakdown:

```bash
python3 -c "
import json, collections
c = collections.Counter()
for line in open('outputs/keep/manifest.jsonl'):
    c[json.loads(line)['status']] += 1
print(dict(c))
"
```

Re-run the same command to retry the `error` rows; the `images/` skip-list
already protects the successful ones.
