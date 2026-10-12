#!/bin/bash
# Download Inter-Edit-Train metadata only (no image shards).
MIRROR=https://hf-mirror.com/datasets/a1557811266/Inter-Edit-Train/resolve/main
cd "$(dirname "$0")/.."
mkdir -p data/metadata
wget -q -c "$MIRROR/README.md" -O data/README.upstream.md
wget -q -c "$MIRROR/manifest.json" -O data/manifest.json
ok=0; fail=0
for i in $(seq -f "%05g" 0 274); do
  f="train-$i-of-00275.jsonl.gz"
  if wget -q -c "$MIRROR/metadata/$f" -O "data/metadata/$f"; then
    ok=$((ok+1))
  else
    fail=$((fail+1)); echo "FAIL $f"
  fi
  if [ $((ok % 25)) -eq 0 ]; then echo "progress: $ok ok, $fail fail"; fi
done
echo "done: $ok ok, $fail fail"
# validate: every gz decompresses, count total lines
python3 - <<'PYEOF'
import gzip, glob
total = 0
bad = []
files = sorted(glob.glob('data/metadata/*.jsonl.gz'))
for p in files:
    try:
        with gzip.open(p, 'rt') as f:
            total += sum(1 for _ in f)
    except Exception as e:
        bad.append((p, str(e)))
print('files:', len(files), 'total records:', total, 'bad:', bad[:5])
PYEOF
