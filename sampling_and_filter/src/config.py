# encoding=utf-8
"""Subset name → local download dir mapping.

PICO src images live in pico_image_download/outputs/oi_all/images/<uid>.jpg
(no per-subset subdir).

Non-PICO src images live in nonpico_image_download/outputs/oi_nonpico/<dir>/<uid>.jpg
where <dir> is given below.
"""

# All paths relative to the project root
# /home/featurize/work/t2i_10_concept_grounded_face_edit/
PICO_SRC_ROOT = "pico_image_download/outputs/oi_all/images"

NONPICO_SRC_ROOT = "nonpico_image_download/outputs/oi_nonpico"
NONPICO_SUBSET_DIR = {
    "omniedit/original":  "omniedit_original",
    "omniedit/complex":   "omniedit_complex",
    "omniedit/rewrite":   "omniedit_rewrite",
    "hqedit/edit":        "hqedit_edit",
    "hqedit/generate":    "hqedit_generate",
    "ultraedit":          "ultraedit",
}

PICO_SUBSETS = {"pico/sft", "pico/multi-turn", "pico/preference"}


def src_path_for(uid, source_subset):
    """Return local <subset>/<uid>.jpg-style path string (relative to project root)."""
    if source_subset in PICO_SUBSETS:
        return "{}/{}.jpg".format(PICO_SRC_ROOT, uid)
    sub_dir = NONPICO_SUBSET_DIR.get(source_subset)
    if sub_dir is None:
        return None
    return "{}/{}/{}.jpg".format(NONPICO_SRC_ROOT, sub_dir, uid)


# Filtering rules from docs/SAMPLING_FILTER_DECISION.md
# (subset, op) pairs to drop. Empty op set means "drop the whole subset".
DROP_RULES = [
    ("omniedit/original", {"face_edit"}),
    ("hqedit/edit", None),  # drop all
]


def is_dropped(source_subset, operation_type):
    for sub, ops in DROP_RULES:
        if source_subset != sub:
            continue
        if ops is None:
            return True
        if operation_type in ops:
            return True
    return False
