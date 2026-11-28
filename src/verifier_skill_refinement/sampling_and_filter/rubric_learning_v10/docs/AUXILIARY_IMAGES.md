# Six auxiliary image tools

All tools take source and target image paths and return a BGR `uint8` image.
If image sizes differ, target is resized to the source grid with bilinear
interpolation. There is no registration, camera-motion compensation or crop.

| Saved role | Module / function in `src.orchestrator.tools` | What the image shows |
| --- | --- | --- |
| `chroma_change` | `chroma_change.create_chroma_change` | Lab a/b difference magnitude; INFERNO palette, display saturates at 30. Does not show hue direction. |
| `overlay_brightness` | `lightness_change.create_lightness_change` | Signed Lab L difference: warm means lighter, cool means darker; display saturates at magnitude 25. |
| `canny_overlay` | `canny_overlay.create_canny_overlay` | Source edges red, target edges cyan, coincident edges white; source background at 28% brightness. |
| `overlay_color` | `blend.create_blend` | Equal-weight blend; double outlines can help locate displacement. |
| `diff_heatmap` | `difference_heatmap.create_difference_heatmap` | Mean absolute channel difference, normalized by this pair's maximum, with the HOT palette. |
| `canny_black` | `canny_black.create_canny_black` | The same red/cyan/white edges on black, using Canny thresholds 40 and 120. |

Display saturation values and Canny thresholds are image-construction settings,
not pass/fail thresholds. A bright heatmap can result from tiny differences
because it is normalized per pair. Edge differences can reflect contrast changes
as well as movement. Colorless inputs still produce all six views; a black view
can be a valid low/zero-difference result and does not mean the file is missing.

Use the tools to locate a possible change, then confirm it in the original
source/target and check the instruction and allowed changes. A highlighted region
alone cannot justify failure. These tools do not supply quality verdicts or prove
that a difference is noticeable to a human.

## Current callers

- `AuxiliaryImageGenerator` writes or reuses all six files in the order above.
  Its default is JPEG quality 90; `image_format="png"` selects PNG. Original
  source/target files are separate and are not rewritten by this class.
- The Judge receives source, target, then all six views. Questions and metadata
  do not select a subset of tools.
- `annotation.build_human_review --include-tools` reuses the generator, validates
  each stored image, and records paths, formats and hashes in a human-only
  manifest. A failed tool build does not publish the review page.
- `annotation.pairwise_annotation_server` exposes the same six functions at
  `/viz`; its page also serves question annotation. Numeric metrics and SIFT
  routes are unavailable.
- Both reports read the selected candidate’s saved `image_paths`. Missing or invalid
  files are shown explicitly, without regeneration.

See [annotation instructions](../annotation/README.md) and
[report commands](RUNNING.md). Existing review packages are not rewritten.

## Independent tool CLI

Run inside `rubric_learning_v10/`:

```bash
python -m src.orchestrator.tools.chroma_change source.jpg target.png chroma.png
python -m src.orchestrator.tools.blend source.jpg target.png blend.png
```

Each of the six modules accepts `source target output.png` and optional
`--overwrite`. The CLI writes PNG only; JPEG support belongs to the generator
and review builder. Parent output directories must exist. The CLI refuses to
replace either input, including aliases through symlinks or hard links.

`_visualization_common.py` contains only shared image reading, resizing, Lab
conversion, edge drawing, PNG encoding and CLI handling. Retired alignment,
registration, detection, numeric metrics and batch business logic are removed.

## 可配置的辅助图输入

`FullJudgeOnePair.judge_one_pair()`、`SimpleJudgeOnePair.judge_one_pair()` 和
`run_one_sample()` 均接受 `auxiliary_tools`：

- `None`（默认）：使用全部六张辅助图，保持原行为。
- `[]`：只输入 source 和 target，不生成辅助图。
- 工具名列表：只生成或复用、发送所选辅助图，例如
  `['chroma_change', 'overlay_brightness']`。

可用工具名：`chroma_change`、`overlay_brightness`、`canny_overlay`、
`overlay_color`、`diff_heatmap`、`canny_black`。未知名称和重复名称会报错；
实际图片顺序固定为 source、target，再按上述工具顺序排列，不受列表顺序影响。
提示词按实际输入重建图片编号与说明；Full 模式的答案审查、修改也使用同一套图片。
直接调用答案生成器时，可在 `image_paths` 中只传 source/target 和需要的辅助图角色。

训练时复用已有问题的调用示例（通常只需一次回答请求，保留网络/格式重试）：

```python
result, success, reason = SimpleJudgeOnePair().judge_one_pair(
    instruction=instruction,
    src_path=src_path,
    tgt_path=tgt_path,
    auxiliary_image_dir=auxiliary_image_dir,
    question_infos=question_infos,
    auxiliary_tools=[],
)
```

命令行省略 `--auxiliary-tools` 使用全部辅助图；只写 `--auxiliary-tools`
不跟工具名则禁用辅助图；`--auxiliary-tools chroma_change overlay_brightness`
表示只用两张。增量复用已有结果时，调用方仍需保证辅助图配置与历史评估一致。
