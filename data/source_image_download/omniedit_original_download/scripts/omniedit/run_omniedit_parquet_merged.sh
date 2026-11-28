#!/usr/bin/env bash
# encoding=utf-8
#
# Run the merged OmniEdit parquet downloader.
# Single process, downloads each parquet ONCE, serves multiple subsets.

set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")/../.."

if [[ -x /environment/miniconda3/envs/system/bin/python ]]; then
    PY=/environment/miniconda3/envs/system/bin/python
elif [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

$PY -c 'import pyarrow' 2>/dev/null || {
    echo "[fatal] pyarrow not in $PY"
    exit 1
}

# Default: all 3 omniedit subsets in one pass
SUBSETS="${SUBSETS:-omniedit_original,omniedit_complex,omniedit_rewrite}"

echo "[run] python:  $PY"
echo "[run] subsets: $SUBSETS"
echo

"$PY" -m src.omniedit.download_omniedit_parquet_merged \
    --subsets "$SUBSETS" \
    "$@"
