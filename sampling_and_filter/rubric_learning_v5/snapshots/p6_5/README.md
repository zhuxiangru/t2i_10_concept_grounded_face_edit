# Snapshot P6.5 (2026-07-17)

**BASELINE (train96 51/92)**

Detector 多跑 + bbox IoU 合并; mllm_crop_judge.rejudge_reflection (Loop 1)。DP4 是主要误判源 (28/39 false-fail)。这是 train96 首个正式 baseline。

本快照由对话历史 (Claude Code jsonl) 里 Write/Edit 的 `toolUseResult` 权威全文 + structuredPatch 链式重建，
已逐文件校验：每个文件内容都对应历史时间线里一个真实存在的 verified state。

## 文件清单 (provenance)

| 文件 | 目录 | bytes | 来源时间戳 | 类型 |
|---|---|---|---|---|
| `aggregator.py` | orchestrator/ | 11576 | 2026-07-16T10:34:31 | POST-patch |
| `cv2_crop.py` | tools/ | 3744 | 2026-07-15T11:55:03 | POST-write |
| `dp1_execution_mini.md` | sop/ | 2074 | 2026-07-15T12:57:16 | POST-write |
| `dp3_scope_mini.md` | sop/ | 1942 | 2026-07-15T12:57:48 | POST-write |
| `dp4_preserve_mini.md` | sop/ | 4658 | 2026-07-16T11:17:08 | POST-patch |
| `dp5_body_skin_mini.md` | sop/ | 2182 | 2026-07-15T13:37:45 | POST-write |
| `dp6_spatial_mini.md` | sop/ | 2595 | 2026-07-16T11:17:25 | POST-patch |
| `dp7_world_knowledge_mini.md` | sop/ | 2375 | 2026-07-15T13:36:30 | POST-write |
| `dp8_stylize_mini.md` | sop/ | 2401 | 2026-07-15T13:36:59 | POST-write |
| `dp9_local_texture_mini.md` | sop/ | 1843 | 2026-07-15T13:38:35 | POST-write |
| `judge_uid.py` | orchestrator/ | 6687 | 2026-07-15T13:24:45 | POST-write |
| `mllm_crop_judge.py` | tools/ | 7976 | 2026-07-17T09:39:21 | POST-patch |
| `mllm_roi_detect.py` | tools/ | 12993 | 2026-07-17T06:06:31 | POST-patch |
| `roi_detector.md` | sop/ | 7282 | 2026-07-15T18:02:24 | POST-patch |

## 该版本尚不存在的文件

- `change_type_classifier.py` — change_type_classifier 在 P6.9 才引入
- `mpf_classifier.py` — MPF Classifier 在 P6.6 才引入
- `roi_success_criteria.py` — roi_success_criteria 在 P6.12 才引入
