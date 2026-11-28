# ImgEdit Historical Records

The three multi-turn image groups listed below have been moved in full back to
`imgedit_download/outputs/`, including both image roles and their original pairing
JSONL files. There is no second image copy in this archive.

Restored multi-turn groups:

- `results_content_memory_part2`
- `results_content_understanding_part2`
- `results_version_backtracking_part0`

These subsets can use an edited image as an input. Active B/05 contains only cases
with an image matching an actual natural-image reference from the seven reference
subsets. The selected `real_image_ref` points to that case's own matching src/tgt.
Counts are 2,077 Content_memory, 2,143 Content_understanding, and 8,561
Version_backtracking. Full historical B/05 and C/05 files remain archived;
old C/05 scores have not been restored for the new natural-image selection.

The four Add subsets were previously retired, then restored to active
`outputs/` after confirming that their natural image is the Add target.
Their old processed records remain here as historical backups; active Add
records and scores are under B/05 and C/05.

The existing download plans and source parquet files still describe the original
downloads. They are provenance data, not an active selection list for these subsets.

`processed_records/` contains the published B/05 and C/05 JSONL files for these
retired images. Its stages are `B05/00_resolve_local_path`,
`C05/01_resolution_measuring`, and `C05/02_aesthetic_scoring`; each has the
`add`, `content_memory`, `content_understanding`, and `version_backtracking`
subsets. The archived Add B/05 file has 39,687 historical records. The three multi-turn subsets contain
8,737, 8,567, and 8,911 records respectively. C/06 has no published JSONL for
these four subsets. B/04 source records and immutable download plans remain in
their original locations for provenance.

The B/05 resolver reapplies the installed multi-turn matching selection on a
rerun. C/05 and C/06 `imgedit all` include the restored
Add and provenance-filtered Hybrid subsets. Existing B/05 summary files
describe the earlier full run; consult the active JSONL and the Hybrid
selection report for current counts.
The downloader validates the restored multi-turn groups in the active outputs
tree; the full pairing files and receipts still describe all downloaded cases.

`hybrid_full/processed_records/` holds the original 8,539-record Hybrid B/05
and C/05 stage files before provenance filtering. Active stage files contain
2,915 traced Hybrid records, including four with missing targets. The
per-record source-file hashes and matching reference subsets are in
`../data/hybrid_traceable_selection.jsonl`; see `../README.md` for the
selection rule and overlapping match counts. Raw Hybrid downloads remain
under the active `outputs/` tree as acquisition records, not as a curated
selection.
