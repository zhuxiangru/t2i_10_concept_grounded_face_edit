#!/bin/bash
MIRROR=https://hf-mirror.com/datasets/sysuyy/ImgEdit/resolve/main
cd "$(dirname "$0")/.."
ok=0; fail=0
while read -r f; do
  [ -z "$f" ] && continue
  out="data/parquet/$(basename "$f")"
  if wget -q -c "$MIRROR/$f" -O "$out"; then
    ok=$((ok+1)); echo "ok  $(basename "$f")"
  else
    fail=$((fail+1)); echo "FAIL $f"
  fi
done < data/parquet_list.txt
echo "done: $ok ok, $fail fail"
python3 - <<'PYEOF'
import glob, pyarrow.parquet as pq
files = sorted(glob.glob('data/parquet/*.parquet'))
total = 0; bad = []
for p in files:
    try:
        total += pq.ParquetFile(p).metadata.num_rows
    except Exception as e:
        bad.append((p, str(e)))
print('parquet files:', len(files), 'total rows:', total, 'bad:', bad[:5])
PYEOF
