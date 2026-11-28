cd /home/featurize/work/t2i_10_concept_grounded_face_edit/nonpico_image_download

python - <<'PY'
from pathlib import Path

targets = {
  "ultraedit": 2969,
  "hqedit_edit": 13225,
  "hqedit_generate": 13147,
  "omniedit_original": 247460,
  "omniedit_complex": 61248,
  "omniedit_rewrite": 14751,
}

root = Path("outputs/oi_nonpico")
exts = {".jpg", ".jpeg", ".png"}

for subset, total in targets.items():
  d = root / subset
  n = sum(
      1 for p in d.iterdir()
      if p.is_file() and p.suffix.lower() in exts
  ) if d.exists() else 0
  left = total - n
  pct = 100 * n / total
  print(f"{subset:18s} {n:8d} / {total:<8d}  left={left:8d}  {pct:6.2f}%")
PY
