"""UID → (src_path, tgt_path) 解析。

从 scripts/test_roi_detect_smoke5b.py 抽出来的：这是生产依赖（run_train96 等
runner 都要用），不该住在 smoke test 文件里。

数据集布局:
    pico_*  → PICO_SRC_ROOT/{uid}.jpg
    其余     → GIE_SRC_ROOT/{subset}/{uid}.jpg  (subset 需要从 slash 形式转下划线)
    tgt     → TGT_ROOT/{op}/attempts/generator/gpt-image-2/round0/png/{uid}.png
"""
from __future__ import annotations

from pathlib import Path

# sampling_and_filter/
ROOT = Path(__file__).parent.parent.parent

DATA_ROOT = Path(
    "/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download"
)

PICO_SRC_ROOT = DATA_ROOT / "pico_image_download/outputs/oi_all/images"
GIE_SRC_ROOT = DATA_ROOT / "gpt-image-1_5m_image_download/outputs/oi_nonpico"
TGT_ROOT = ROOT / "outputs"

TGT_TEMPLATE = "attempts/generator/gpt-image-2/round0/png"

# blinded_input 里 source_subset 缺失/对不上时的兜底扫描顺序
_SUBSET_FALLBACKS = [
    "omniedit_complex",
    "omniedit_original",
    "omniedit_rewrite",
    "omniedit",
]


def resolve_paths(uid: str, op: str, source_subset: str) -> tuple[str, str]:
    """Return (src_path, tgt_path) for a UID.

    blinded_input `source_subset` uses slash form like 'omniedit/rewrite', but
    on disk the folders use underscore ('omniedit_rewrite'). Fallback: scan all
    subset folders for uid.
    """
    if uid.startswith("pico_"):
        src = PICO_SRC_ROOT / f"{uid}.jpg"
        if not src.exists():
            raise FileNotFoundError(f"src not found: {src}")
    else:
        candidates = []
        if source_subset:
            candidates.append(source_subset.replace("/", "_"))  # 'omniedit/rewrite' → 'omniedit_rewrite'
            candidates.append(source_subset)                    # raw
        candidates.extend(_SUBSET_FALLBACKS)
        src = None
        for cand in candidates:
            p = GIE_SRC_ROOT / cand / f"{uid}.jpg"
            if p.exists():
                src = p
                break
        if src is None:
            # last resort: recursive scan
            hits = list(GIE_SRC_ROOT.glob(f"*/{uid}.jpg"))
            if hits:
                src = hits[0]
            else:
                raise FileNotFoundError(
                    f"src not found for {uid} under {GIE_SRC_ROOT} "
                    f"(tried subsets: {candidates})"
                )

    tgt = TGT_ROOT / op / TGT_TEMPLATE / f"{uid}.png"
    if not tgt.exists():
        raise FileNotFoundError(f"tgt not found: {tgt}")
    return str(src), str(tgt)
