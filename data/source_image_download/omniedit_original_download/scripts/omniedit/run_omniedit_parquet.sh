#!/usr/bin/env bash
# encoding=utf-8
#
# Download src images from OmniEdit-Filtered-1.2M parquet files.
# Per-file: wget -c parquet -> read omni_edit_id + src_img -> save matched -> delete.
#
# Modes:
#   omniedit_original   247,460 uids
#   omniedit_complex     61,248 uids
#   omniedit_rewrite     14,751 uids

set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")/../.."

MODE="${1:-omniedit_complex}"
shift || true

if [[ -x /environment/miniconda3/envs/system/bin/python ]]; then
    PY=/environment/miniconda3/envs/system/bin/python
elif [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

NEEDIDS_DIR="../filter_user_text_experiments/data/output/04_need_ids"
OUT_BASE="outputs/source_images"

case "$MODE" in
  omniedit_original)
    TSV="$NEEDIDS_DIR/omniedit_original.tsv"
    OUT="$OUT_BASE/omniedit"
    ;;
  omniedit_complex)
    TSV="$NEEDIDS_DIR/omniedit_complex.tsv"
    OUT="$OUT_BASE/omniedit"
    ;;
  omniedit_rewrite)
    TSV="$NEEDIDS_DIR/omniedit_rewrite.tsv"
    OUT="$OUT_BASE/omniedit"
    ;;
  *)
    echo "usage: $0 {omniedit_original|omniedit_complex|omniedit_rewrite} [extra args]"
    exit 1
    ;;
esac

[[ -f "$TSV" ]] || { echo "missing TSV: $TSV"; exit 1; }

# Verify pyarrow
$PY -c 'import pyarrow' 2>/dev/null || {
    echo "[fatal] pyarrow not in $PY -- try /environment/miniconda3/envs/system/bin/python"
    exit 1
}

echo "[run] python:     $PY"
echo "[run] tsv:        $TSV (lines: $(wc -l < "$TSV"))"
echo "[run] output_dir: $OUT"
echo

"$PY" -m src.omniedit.download_omniedit_parquet \
    --tsv "$TSV" \
    --output_dir "$OUT" \
    "$@"
