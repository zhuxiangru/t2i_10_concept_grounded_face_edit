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
"${PYTHON_BIN:-python3}" -B src/check_parquet.py
