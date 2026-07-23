# Snapshot P6.10 (2026-07-21)

**Subtask decomposition in Detector (FAILED)**

Detector SOP 加 subtask 分解 (每 subtask 1 个 DP1_execution ROI)。失败 (改 Detector SOP 引发 ~80/96 case Detector 输出漂移), 后续回退。

本快照由对话历史 (Claude Code jsonl) 里 Write/Edit 的 `toolUseResult` 权威全文 + structuredPatch 链式重建，
已逐文件校验：每个文件内容都对应历史时间线里一个真实存在的 verified state。

## 文件清单 (provenance)

| 文件 | 目录 | bytes | 来源时间戳 | 类型 |
|---|---|---|---|---|
| `aggregator.py` | orchestrator/ | 11576 | 2026-07-16T10:34:31 | POST-patch |
| `change_type_classifier.py` | tools/ | 5912 | 2026-07-21T02:21:33 | POST-write |
| `cv2_crop.py` | tools/ | 3744 | 2026-07-15T11:55:03 | POST-write |
| `dp1_execution_mini.md` | sop/ | 2074 | 2026-07-15T12:57:16 | POST-write |
| `dp3_scope_mini.md` | sop/ | 1942 | 2026-07-15T12:57:48 | POST-write |
| `dp4_preserve_mini.md` | sop/ | 6655 | 2026-07-21T02:18:55 | POST-patch |
| `dp5_body_skin_mini.md` | sop/ | 2182 | 2026-07-15T13:37:45 | POST-write |
| `dp6_spatial_mini.md` | sop/ | 3598 | 2026-07-21T02:19:26 | POST-patch |
| `dp7_world_knowledge_mini.md` | sop/ | 2375 | 2026-07-15T13:36:30 | POST-write |
| `dp8_stylize_mini.md` | sop/ | 2401 | 2026-07-15T13:36:59 | POST-write |
| `dp9_local_texture_mini.md` | sop/ | 1843 | 2026-07-15T13:38:35 | POST-write |
| `judge_uid.py` | orchestrator/ | 22962 | 2026-07-21T05:10:46 | POST-patch |
| `mllm_crop_judge.py` | tools/ | 7296 | 2026-07-20T16:17:15 | POST-patch |
| `mllm_roi_detect.py` | tools/ | 12993 | 2026-07-17T06:06:31 | POST-patch |
| `mpf_classifier.py` | tools/ | 9270 | 2026-07-19T23:50:23 | POST-patch |
| `roi_detector.md` | sop/ | 13300 | 2026-07-21T14:07:47 | POST-patch |

## 该版本尚不存在的文件

- `roi_success_criteria.py` — roi_success_criteria 在 P6.12 才引入
