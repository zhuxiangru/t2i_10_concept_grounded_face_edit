#!/bin/bash
# Download SFHQ-T2I from Kaggle. Requires ~/.kaggle/kaggle.json (chmod 600).
set -e
cd "$(dirname "$0")/.."
SLUG="selfishgene/sfhq-t2i-synthetic-faces-from-text-2-image-models"

if ! python3 -c "import kaggle" 2>/dev/null; then
  echo "[INFO] installing kaggle cli..."
  pip install -q kaggle
fi
if [ ! -f "$HOME/.kaggle/kaggle.json" ]; then
  echo "[ERROR] missing ~/.kaggle/kaggle.json — put your Kaggle API token there (chmod 600)."
  exit 1
fi
chmod 600 "$HOME/.kaggle/kaggle.json" 2>/dev/null || true

echo "[INFO] downloading $SLUG -> outputs/ (~24.5 GB)"
python3 -m kaggle datasets download -d "$SLUG" -p outputs/ --unzip
echo "[DONE] listing outputs:"
ls -la outputs/ | head
