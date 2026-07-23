# target_image_generation

Generate target (edited) images via OpenAI-compatible **gpt-image-2** edit API,
given (uid, src_path, instruction) triplets.

This is the next step after `pico_image_download/` and
`nonpico_image_download/` finish — those collect the **src** images. This
project produces the **tgt** images and writes a manifest tying everything
together.

## Layout

```
target_image_generation/
├── README.md                         this file
├── docs/
│   └── (pending)
├── src/
│   └── generate_targets.py           main script
├── scripts/
│   └── run_generate.sh               wrapper (smoke2 / smoke30 / full)
├── outputs/<mode>/
│   ├── <uid>.png                    generated tgt
│   ├── manifest.jsonl               every attempt: uid, status, latency, bytes, ...
│   └── errors.jsonl                 just the failures (subset of manifest)
└── logs/                             nohup output goes here
```

## Input format

`data/samples_for_gpt.jsonl` — each line is one JSON record:

```json
{"uid": "pico_xxx",
 "src_path": "/abs/or/relative/path/to/<uid>.jpg",
 "instruction": "change the woman's hair to red curls",
 "source_subset": "pico/sft",
 "_operation_type": "hair_edit",
 "_category": "hair"}
```

Required: `uid`, `src_path`, `instruction`. Other fields are optional and
preserved in the manifest.

## Quick start

```bash
# 1. Set your vectorengine.ai key
export OPENAI_API_KEY=sk-...

# 2. Verify your input is in data/samples_for_gpt.jsonl

# 3. Smoke (2 records, ~$0.10)
bash scripts/run_generate.sh smoke2

# 4. Larger smoke (30 records, ~$1.50)
bash scripts/run_generate.sh smoke30

# 5. Full run after smoke passes
bash scripts/run_generate.sh full
```

## Output format

`outputs/<mode>/<uid>.png` — generated 1024×1024 PNG.

`outputs/<mode>/manifest.jsonl`:
```json
{"uid": "pico_xxx", "status": "ok", "path": "outputs/smoke2/pico_xxx.png",
 "bytes": 1234567, "latency_s": 12.4}
{"uid": "pico_yyy", "status": "http_error", "http_code": 400,
 "error": "HTTP 400: content_policy_violation"}
```

## Resume

Re-running `bash scripts/run_generate.sh smoke30` will:
1. Scan `outputs/smoke30/` for existing `<uid>.png`
2. Skip those uids
3. Generate only the missing ones

Failed uids (no `.png` written) are retried automatically on re-run.

## Cost estimate

Per gpt-image-2 docs (high quality, 1024×1024): **~$0.04 / image**.

| Mode | N | Estimated cost |
|---|---|---|
| smoke2 | 2 | $0.08 |
| smoke30 | 30 | $1.20 |
| full (~5k samples) | 5000 | ~$200 |

## Backend

Default: **vectorengine.ai mirror** (`https://www.nbwcode.top/v1`),
OpenAI-compatible. Override with `OPENAI_BASE_URL` env var or `--base_url`.

## Concurrency

Conservative defaults to avoid 429:
- smoke2: 1
- smoke30: 3
- full: 3

If you hit rate limits, the script auto-retries with 30-120s exponential
backoff. Adjust via `--concurrency N`.
