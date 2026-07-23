# Snapshot P6.6 (2026-07-18)

**MPF Classifier + Router**

引入 mpf_classifier.py (M/P/F 三分) + judge_uid orchestrator 重写 (Phase A→Classifier→Router→D)。text/sign ROI 拆分; edit-object vs physical-carrier 原则。Loop1 rejudge_reflection 废弃。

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
| `judge_uid.py` | orchestrator/ | 13781 | 2026-07-18T12:34:09 | POST-patch |
| `mllm_crop_judge.py` | tools/ | 4838 | 2026-07-18T12:57:27 | POST-patch |
| `mllm_roi_detect.py` | tools/ | 12993 | 2026-07-17T06:06:31 | POST-patch |
| `mpf_classifier.py` | tools/ | 9617 | 2026-07-18T13:35:25 | POST-patch |
| `roi_detector.md` | sop/ | 10030 | 2026-07-18T13:34:59 | POST-patch |

## 该版本尚不存在的文件

- `change_type_classifier.py` — change_type_classifier 在 P6.9 才引入
- `roi_success_criteria.py` — roi_success_criteria 在 P6.12 才引入
