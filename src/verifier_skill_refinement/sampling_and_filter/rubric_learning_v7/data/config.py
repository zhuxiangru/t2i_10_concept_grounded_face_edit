"""Dataset manifest configuration for v7.

`TEST_MANIFEST` points at the candidate groups actually available upstream
(29 groups / 290 candidates / 16 unique source images), built by
`scripts.build_candidate_manifest`.

`TRAIN_MANIFEST` stays unset on purpose: with only 16 unique source images a
source-disjoint split would leave ~8 groups per side, which cannot support
training or a trustworthy held-out evaluation. Split by `source_uid` once more
candidate data exists -- never by group, since several groups share a source
image. Do not fill this in by pointing at a historical single-target manifest.
"""

from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent

TRAIN_MANIFEST = None
TEST_MANIFEST = str(_DATA_DIR / "candidate_groups_all.jsonl")