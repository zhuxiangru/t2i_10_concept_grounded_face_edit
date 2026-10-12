# Rubric-Learning Progress

## Overall agreement

| round | rubric label | n | agree | agreement% | claude pass% | human pass% | claude=PASS,human=FAIL | claude=FAIL,human=PASS |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | round0 | 119 | 55 | 46.2% | 89.9% | 51.3% | 55 | 9 |
| 1 | gpt54 | 119 | 63 | 52.9% | 5.9% | 51.3% | 1 | 55 |
| 2 | round2_v6_OOD | 236 | 129 | 54.7% | 61.4% | 43.2% | 75 | 32 |

## Per-op agreement % per round

| op | r0 | r1 | r2 |
|---|---:|---:|---:|
| accessory_edit | 66.7% (6/9) | 44.4% (4/9) | 75.0% (15/20) |
| age_gender | 70.0% (7/10) | 40.0% (4/10) | 50.0% (10/20) |
| body_edit | 70.0% (7/10) | 40.0% (4/10) | 65.0% (13/20) |
| clothing_edit | 40.0% (4/10) | 60.0% (6/10) | 60.0% (12/20) |
| face_edit | 50.0% (5/10) | 50.0% (5/10) | 63.2% (12/19) |
| hair_edit | 30.0% (3/10) | 70.0% (7/10) | 40.0% (8/20) |
| identity_swap | 20.0% (2/10) | 80.0% (8/10) | 61.1% (11/18) |
| multi_person_edit | 70.0% (7/10) | 40.0% (4/10) | 55.0% (11/20) |
| other_human | 20.0% (2/10) | 70.0% (7/10) | 60.0% (12/20) |
| pose_action | 40.0% (4/10) | 20.0% (2/10) | 42.1% (8/19) |
| stylize_preserve_id | 20.0% (2/10) | 80.0% (8/10) | 35.0% (7/20) |
| stylize_symbolic | 60.0% (6/10) | 40.0% (4/10) | 50.0% (10/20) |

## Delta vs round 0

| round | agreement% | Δ vs r0 |
|---:|---:|---:|
| 0 | 46.2% | 0.0 pp |
| 1 | 52.9% | +6.7 pp |
| 2 | 54.7% | +8.5 pp |
