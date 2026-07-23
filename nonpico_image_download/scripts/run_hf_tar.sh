#!/usr/bin/env bash
# encoding=utf-8
#
# Stream-download src images from HuggingFace tar.gz parts (non-pico subsets).
# Never writes the full tar to disk — chains all parts via HTTP and pipes
# through tarfile.
#
# Modes:
#   ultraedit      4 parts (~80 GB streaming, ~1 GB output)   - smallest, smoke test
#   hqedit_edit    33 parts (~660 GB streaming, ~5 GB output) - HQ edit subset
#   hqedit_generate same parts as hqedit_edit, different uids - reuse parts!
#   omniedit_complex     175 parts (~3.5 TB streaming, ~20 GB output)
#   omniedit_original    same parts as complex, different uids
#   omniedit_rewrite     same parts as complex, different uids
#
# Disk peak: ~1 KB working buffer + output dir size (no tar on disk).

set -euo pipefail

cd "$(dirname "$0")/.."

MODE="${1:-ultraedit}"
shift || true

# Pick python (featurize default)
if [[ -x /environment/miniconda3/bin/python ]]; then
    PY=/environment/miniconda3/bin/python
else
    PY=python3
fi

T10_DATA="../filter_user_text_experiments/data"
NEEDIDS_DIR="$T10_DATA/output/04_need_ids"
OUT_BASE="outputs/oi_nonpico"

case "$MODE" in
  ultraedit)
    SUBSET=ultraedit
    TSV="$NEEDIDS_DIR/ultraedit.tsv"
    OUT="$OUT_BASE/ultraedit"
    ;;
  hqedit_edit)
    SUBSET=hqedit
    TSV="$NEEDIDS_DIR/hqedit_edit.tsv"
    OUT="$OUT_BASE/hqedit_edit"
    ;;
  hqedit_generate)
    SUBSET=hqedit
    TSV="$NEEDIDS_DIR/hqedit_generate.tsv"
    OUT="$OUT_BASE/hqedit_generate"
    ;;
  omniedit_original)
    SUBSET=omniedit
    TSV="$NEEDIDS_DIR/omniedit_original.tsv"
    OUT="$OUT_BASE/omniedit_original"
    ;;
  omniedit_complex)
    SUBSET=omniedit
    TSV="$NEEDIDS_DIR/omniedit_complex.tsv"
    OUT="$OUT_BASE/omniedit_complex"
    ;;
  omniedit_rewrite)
    SUBSET=omniedit
    TSV="$NEEDIDS_DIR/omniedit_rewrite.tsv"
    OUT="$OUT_BASE/omniedit_rewrite"
    ;;
  *)
    echo "usage: $0 {ultraedit|hqedit_edit|hqedit_generate|omniedit_original|omniedit_complex|omniedit_rewrite}"
    exit 1
    ;;
esac

[[ -f "$TSV" ]] || { echo "missing TSV: $TSV"; exit 1; }

echo "[run] subset:     $SUBSET"
echo "[run] tsv:        $TSV (lines: $(wc -l < "$TSV"))"
echo "[run] output_dir: $OUT"
echo

"$PY" -m src.download_hf_tar_window \
    --subset "$SUBSET" \
    --tsv "$TSV" \
    --output_dir "$OUT" \
    "$@"
