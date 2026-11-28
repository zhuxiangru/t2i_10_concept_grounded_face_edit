# ImgEdit 归档配对图尺寸核查

运行：

```bash
python3 -B imgedit_download/scripts/analyze_archived_pair_dimensions.py
```

输入为归档的 C/05 美学打分记录和归档图片。多轮任务取 `origin_0` 与
`final_image_ref`，Add 取源图与第一个目标图。源图尺寸沿用 C/05 的 Pillow
测量值，目标图尺寸重新读取文件头。结果见 `pair_dimensions_summary.json` 和
逐条的 `pair_dimensions.csv`。

| 类别 | 完整配对 | 源图宽度是 8 的倍数 | 目标图宽度是 8 的倍数 | 两图尺寸相同 |
|---|---:|---:|---:|---:|
| content_memory | 8,737 | 32.09% | 39.45% | 92.64% |
| content_understanding | 8,567 | 100.00% | 65.71% | 65.71% |
| version_backtracking | 8,911 | 100.00% | 31.75% | 31.75% |
| add | 39,687 | 100.00% | 32.04% | 32.04% |

四类共 65,902 对，源图和目标图高度全部为 1024。`content_understanding`、
`version_backtracking`、`add` 的每一对都满足
`source_width = target_width - target_width % 8`，即目标宽度比源图宽
0–7 像素。这是非常稳定的尺寸处理痕迹，不能据此把某一侧判为自然图像或
AI 生成图像。`content_memory` 有 92.64% 的配对尺寸完全相同，其余目标图
比源图窄 1–7 像素。

按“非 8 对齐更像自然图像”的假设，version_backtracking 和 add 的目标图
更常非对齐，但 content_understanding 的结果反而指向目标图，而非源图；
content_memory 的两侧差异很小。这说明尺寸规则无法验证四类图片的来源
判断。后续应结合上游数据说明和逐图目视核查。

题述的数论也有两处错误：`767 = 13 × 59`，`1537 = 29 × 53`。
奇数或非 8 对齐宽度可能来自自动缩放、裁切、边缘扩展或保存流程，
不能据此推断人工操作。
