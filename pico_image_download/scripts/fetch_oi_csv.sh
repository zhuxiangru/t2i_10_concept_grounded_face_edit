#!/usr/bin/env bash
# encoding=utf-8
#
# One-time fetch of Open Images V4 metadata CSV (~600 MB).
# This file maps Flickr URLs to ImageIDs.

set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p data
DEST="data/train-images-boxable-with-rotation.csv"
URL="https://storage.googleapis.com/openimages/2018_04/train/train-images-boxable-with-rotation.csv"

if [[ -f "$DEST" ]]; then
    SIZE=$(du -h "$DEST" | cut -f1)
    echo "$DEST already exists ($SIZE)"
    head -1 "$DEST"
    exit 0
fi

echo "downloading Open Images metadata CSV (~600 MB) ..."
echo "  URL : $URL"
echo "  dest: $DEST"
echo

if command -v aria2c >/dev/null 2>&1; then
    aria2c --dir=data --out="$(basename "$DEST")" \
           --max-connection-per-server=8 --split=8 \
           --auto-file-renaming=false "$URL"
elif command -v wget >/dev/null 2>&1; then
    wget -O "$DEST.tmp" "$URL" && mv "$DEST.tmp" "$DEST"
else
    curl -L -o "$DEST.tmp" "$URL" && mv "$DEST.tmp" "$DEST"
fi

echo
ls -lh "$DEST"
echo "first row (header):"
head -1 "$DEST"
echo
LINES=$(wc -l < "$DEST")
echo "total rows: $LINES (expect ~1,743,043)"
