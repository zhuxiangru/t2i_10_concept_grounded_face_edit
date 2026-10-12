# v7 Data Status

`candidate_groups_all.jsonl` is the current v7 evaluation manifest, built by
`scripts/build_candidate_manifest.py` from the 07 step's `hc_labeled.jsonl`
(the authoritative upstream output — do not hand-edit either file):

- 29 groups, 290 candidate images, 16 unique source images
- only 29 of 79,124 upstream records have been through candidate generation
- every group is labelled `split="test"`

## Split

With 16 unique source images, a source-disjoint split would leave ~8 groups per
side, which is too few to train or evaluate on. So `config.py` sets:

```python
TRAIN_MANIFEST = None                            # no training split yet
TEST_MANIFEST = "data/candidate_groups_all.jsonl"
```

Do not point `TRAIN_MANIFEST` at a historical single-target manifest. When more
candidate data lands, split by `source_uid` — `validate_manifests` rejects a
manifest pair that leaks a source across train and test, because the judge
would otherwise see the same scene on both sides.

## Labels

The manifest deliberately contains **no** `preference_rank` / `is_winner`
fields. There are no human preference labels yet, and inventing them would make
top-1 accuracy meaningless. Keeping labels out of the scored manifest also keeps
the selection run blind to them.

Once the 29 groups are annotated, put the labels in a separate file and join
them only at evaluation time:

```bash
python -m rubric_learning_v7.scripts.eval_candidate_selection \
    rubric_learning_v7/data/candidate_groups_all.jsonl \
    --selection rubric_learning_v7/rounds/candidate_selection.jsonl \
    --labels-manifest rubric_learning_v7/data/candidate_labels.jsonl
```

Use `scripts/build_pairwise_annotation.py` to generate the browser annotation
page. It compares every candidate pair and supports `all_bad` for pairs where
both images have obvious failures. At the end of a group, choosing
`all_bad` excludes that group from the generated preference labels instead of
forcing a bad candidate to rank first. `scripts/analyze_pairwise_labels.py`
converts the raw browser export to `preference_rank` / `is_winner` fields.

## Group schema

```
group_id, split, source_uid, src_path, instruction, op, source_subset,
real_image_ref, candidates[{candidate_id, tgt_path}]
```

`op` comes from `hc_pre_operation_type` and is `""` on 17 of the 29 groups; it
only feeds `stylize_detect.stylized_by_op`, which would crash on `None`.
