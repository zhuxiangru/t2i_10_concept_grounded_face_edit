# Agreement Report

- Judge output: `rounds/round2/judge_agentloop_v3.jsonl` (240 records)
- Annotations: `rounds/round2/annotations.json` (240 records)

## Overall

| Metric | Value |
|---|---|
| Total judged | 237 |
| Matched (agreement) | 114 / 237 = **48.1%** |
| Skipped (human label != pass/fail) | 3 |
| Missing from judge output | 0 |

## Confusion Matrix

| | human=pass | human=fail |
|---|---:|---:|
| **judge=pass** | TP 82 | FP 102 |
| **judge=fail** | FN 21 | TN 32 |

## Per-op agreement

| Op | Matched / Total | Agreement |
|---|---:|---:|
| accessory_edit | 11/20 | 55.0% |
| age_gender | 8/20 | 40.0% |
| body_edit | 10/20 | 50.0% |
| clothing_edit | 7/20 | 35.0% |
| face_edit | 10/19 | 52.6% |
| hair_edit | 9/20 | 45.0% |
| identity_swap | 10/19 | 52.6% |
| multi_person_edit | 11/20 | 55.0% |
| other_human | 11/20 | 55.0% |
| pose_action | 5/19 | 26.3% |
| stylize_preserve_id | 8/20 | 40.0% |
| stylize_symbolic | 14/20 | 70.0% |

## Border case (min ∈ [5, 6]) breakdown

- Border samples: 37
- Matched at border: 16 (43.2%)
- Diverged at border: 21 (56.8%)

Interpretation: border cases are where min score sits on the pass/fail threshold; high border-diverge rate suggests calibration around the 5-mark is fragile.

## Divergences (123 total)

| # | uid | op | human | judge | min_m | min_p | border | type |
|---|---|---|---|---|---:|---:|---|---|
| 1 | `gie_10df5aeb6514ae5c` | accessory_edit | fail | pass | 6 | 6 | ✓ | false-pass |
| 2 | `gie_2729e26cda9d80a5` | accessory_edit | pass | fail | 1 | 5 |  | false-fail |
| 3 | `gie_6ce9e6ff7b692a40` | accessory_edit | pass | fail | 9 | 3 |  | false-fail |
| 4 | `gie_8dd8e7fe6d41af5c` | accessory_edit | fail | pass | 9 | 5 | ✓ | false-pass |
| 5 | `gie_a094072f9e66e5cd` | accessory_edit | pass | fail | 1 | 6 |  | false-fail |
| 6 | `gie_f2bf66acab72d660` | accessory_edit | fail | pass | 8 | 6 | ✓ | false-pass |
| 7 | `gie_ffee72e587e924e7` | accessory_edit | fail | pass | 9 | 8 |  | false-pass |
| 8 | `pico_c6f0351f6ebeda83` | accessory_edit | fail | pass | 8 | 7 |  | false-pass |
| 9 | `pico_e777d37dfe789cf6` | accessory_edit | pass | fail | 2 | 8 |  | false-fail |
| 10 | `gie_7e8a01ed2e6f161e` | age_gender | fail | pass | 9 | 8 |  | false-pass |
| 11 | `gie_bab713dab558151f` | age_gender | fail | pass | 9 | 5 | ✓ | false-pass |
| 12 | `gie_e58e2dcfa2519d06` | age_gender | fail | pass | 9 | 9 |  | false-pass |
| 13 | `gie_e9332f9bcba38994` | age_gender | fail | pass | 9 | 9 |  | false-pass |
| 14 | `pico_057bad62f7efdcf8` | age_gender | fail | pass | 8 | 8 |  | false-pass |
| 15 | `pico_3b4506cc25133329` | age_gender | fail | pass | 8 | 8 |  | false-pass |
| 16 | `pico_402d1db22620810e` | age_gender | pass | fail | 9 | 3 |  | false-fail |
| 17 | `pico_5183682ffc7db91b` | age_gender | fail | pass | 8 | 5 | ✓ | false-pass |
| 18 | `pico_8a0834177b351201` | age_gender | fail | pass | 9 | 5 | ✓ | false-pass |
| 19 | `pico_b262ec1017c20fe1` | age_gender | fail | pass | 8 | 9 |  | false-pass |
| 20 | `pico_d8b1e41dec319fd4` | age_gender | fail | pass | 9 | 5 | ✓ | false-pass |
| 21 | `pico_f886cde28a064174` | age_gender | fail | pass | 9 | 9 |  | false-pass |
| 22 | `gie_0d0694b0320b8516` | body_edit | fail | pass | 9 | 8 |  | false-pass |
| 23 | `gie_587e17043d5dbe0f` | body_edit | fail | pass | 5 | 5 | ✓ | false-pass |
| 24 | `gie_5a003f3ec5e0cb7c` | body_edit | pass | fail | 2 | 8 |  | false-fail |
| 25 | `gie_5feae63169994571` | body_edit | fail | pass | 8 | 8 |  | false-pass |
| 26 | `gie_623bcfd29449519f` | body_edit | fail | pass | 6 | 8 | ✓ | false-pass |
| 27 | `gie_7294cbbf754d7341` | body_edit | fail | pass | 9 | 8 |  | false-pass |
| 28 | `gie_7b20af52586548d2` | body_edit | fail | pass | 8 | 5 | ✓ | false-pass |
| 29 | `gie_bf5c882f54198164` | body_edit | pass | fail | 1 | 8 |  | false-fail |
| 30 | `gie_fa0bfbda6b157233` | body_edit | fail | pass | 7 | 9 |  | false-pass |
| 31 | `pico_5e4c38c8f6e847ec` | body_edit | fail | pass | 8 | 9 |  | false-pass |
| 32 | `gie_1a458c81a3584e26` | clothing_edit | fail | pass | 6 | 5 | ✓ | false-pass |
| 33 | `gie_2e3163b87148aaaf` | clothing_edit | fail | pass | 9 | 9 |  | false-pass |
| 34 | `gie_38a2eee53db2a4b9` | clothing_edit | fail | pass | 9 | 8 |  | false-pass |
| 35 | `gie_491a39bbd9b05dcc` | clothing_edit | fail | pass | 8 | 5 | ✓ | false-pass |
| 36 | `gie_7250508b53da8151` | clothing_edit | fail | pass | 9 | 9 |  | false-pass |
| 37 | `gie_7abcb1fdbbeee408` | clothing_edit | fail | pass | 9 | 8 |  | false-pass |
| 38 | `gie_7be2c72144b37d83` | clothing_edit | fail | pass | 9 | 8 |  | false-pass |
| 39 | `gie_ade53d12455fe95e` | clothing_edit | fail | pass | 6 | 9 | ✓ | false-pass |
| 40 | `gie_d7adf8353afa1a92` | clothing_edit | fail | pass | 8 | 9 |  | false-pass |
| 41 | `gie_e74ff6054b7d9135` | clothing_edit | fail | pass | 9 | 9 |  | false-pass |
| 42 | `pico_25d9ff87030c5dcf` | clothing_edit | pass | fail | 9 | 3 |  | false-fail |
| 43 | `pico_7899ea45fb455d03` | clothing_edit | fail | pass | 9 | 9 |  | false-pass |
| 44 | `pico_e28e7c94004b2c96` | clothing_edit | fail | pass | 9 | 8 |  | false-pass |
| 45 | `gie_7201a1789f287ce8` | face_edit | fail | pass | 8 | 9 |  | false-pass |
| 46 | `pico_1740a8b8b3faf08b` | face_edit | fail | pass | 9 | 8 |  | false-pass |
| 47 | `pico_386e78a6fb1fd773` | face_edit | fail | pass | 9 | 8 |  | false-pass |
| 48 | `pico_40f43fe646ae7a73` | face_edit | pass | fail | 8 | 3 |  | false-fail |
| 49 | `pico_469e4ae159151cd7` | face_edit | fail | pass | 7 | 7 |  | false-pass |
| 50 | `pico_527610dc428889d9` | face_edit | fail | pass | 5 | 7 | ✓ | false-pass |
| 51 | `pico_7dff9f12c4cadba9` | face_edit | pass | fail | 3 | 4 |  | false-fail |
| 52 | `pico_8d4df54921dda8a1` | face_edit | fail | pass | 8 | 7 |  | false-pass |
| 53 | `pico_f5cf28a4d1b2b50c` | face_edit | fail | pass | 9 | 9 |  | false-pass |
| 54 | `gie_2b5ef384e6acbcce` | hair_edit | pass | fail | 5 | 3 |  | false-fail |
| 55 | `gie_835c66ed4f2d33b5` | hair_edit | fail | pass | 9 | 7 |  | false-pass |
| 56 | `gie_9d3d1eae5cac8482` | hair_edit | fail | pass | 9 | 7 |  | false-pass |
| 57 | `gie_a2917bfcbe01de3d` | hair_edit | fail | pass | 8 | 8 |  | false-pass |
| 58 | `gie_b41aab7fac997187` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 59 | `gie_b59e2c72400343e0` | hair_edit | fail | pass | 9 | 9 |  | false-pass |
| 60 | `gie_bc56ec2285dea830` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 61 | `gie_c38cbc25ee0ae31c` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 62 | `gie_db1ba3935268e606` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 63 | `gie_e3c8d0ac62de6dc5` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 64 | `pico_145e939b71979139` | hair_edit | fail | pass | 9 | 8 |  | false-pass |
| 65 | `gie_195d0833dced1c21` | identity_swap | pass | fail | 9 | 4 |  | false-fail |
| 66 | `gie_3543d7eac5adfa97` | identity_swap | pass | fail | 6 | 3 |  | false-fail |
| 67 | `gie_49edbc949b5e7328` | identity_swap | fail | pass | 9 | 5 | ✓ | false-pass |
| 68 | `gie_55547b64e81dfc85` | identity_swap | fail | pass | 9 | 8 |  | false-pass |
| 69 | `gie_61d51415afc79a89` | identity_swap | pass | fail | 6 | 3 |  | false-fail |
| 70 | `gie_6ccdaed5163917b1` | identity_swap | fail | pass | 9 | 9 |  | false-pass |
| 71 | `gie_9579fbe282cf8425` | identity_swap | fail | pass | 9 | 8 |  | false-pass |
| 72 | `gie_b08e3a1c3e858c11` | identity_swap | fail | pass | 9 | 9 |  | false-pass |
| 73 | `pico_9f364391430a22e8` | identity_swap | fail | pass | 9 | 8 |  | false-pass |
| 74 | `gie_0877c5adc696f3a4` | multi_person_edit | fail | pass | 9 | 8 |  | false-pass |
| 75 | `gie_19804a65e0277e25` | multi_person_edit | fail | pass | 9 | 9 |  | false-pass |
| 76 | `gie_21b6f4a722371172` | multi_person_edit | fail | pass | 9 | 9 |  | false-pass |
| 77 | `gie_747c459bcb8a8106` | multi_person_edit | fail | pass | 8 | 9 |  | false-pass |
| 78 | `gie_93f10692f9ff3f1a` | multi_person_edit | fail | pass | 9 | 9 |  | false-pass |
| 79 | `gie_a478bc5f0070d701` | multi_person_edit | fail | pass | 9 | 9 |  | false-pass |
| 80 | `gie_b00c35c1332b89f9` | multi_person_edit | fail | pass | 9 | 9 |  | false-pass |
| 81 | `gie_cd16135908079a72` | multi_person_edit | fail | pass | 8 | 9 |  | false-pass |
| 82 | `pico_70b2e151effb77bd` | multi_person_edit | fail | pass | 7 | 8 |  | false-pass |
| 83 | `gie_0710368e138c5e4d` | other_human | fail | pass | 9 | 9 |  | false-pass |
| 84 | `gie_5094a81f687e9da4` | other_human | fail | pass | 9 | 8 |  | false-pass |
| 85 | `gie_5ec52547e2999999` | other_human | fail | pass | 9 | 8 |  | false-pass |
| 86 | `gie_67f758118ec850f4` | other_human | fail | pass | 9 | 9 |  | false-pass |
| 87 | `gie_684f34d594e79cde` | other_human | fail | pass | 9 | 9 |  | false-pass |
| 88 | `gie_da22555bcce455ee` | other_human | pass | fail | 9 | 2 |  | false-fail |
| 89 | `gie_ff7c9006ffe60953` | other_human | pass | fail | 3 | 8 |  | false-fail |
| 90 | `pico_ae06dde0bc62e33f` | other_human | fail | pass | 8 | 8 |  | false-pass |
| 91 | `pico_d87338af1a309cb6` | other_human | pass | fail | 4 | 8 |  | false-fail |
| 92 | `gie_03e96c798015bdc8` | pose_action | fail | pass | 7 | 9 |  | false-pass |
| 93 | `gie_387421373eb4cf24` | pose_action | pass | fail | 4 | 6 |  | false-fail |
| 94 | `gie_6160fe54f333b1b0` | pose_action | fail | pass | 9 | 3 |  | false-pass |
| 95 | `gie_66c79c79f972637a` | pose_action | fail | pass | 8 | 9 |  | false-pass |
| 96 | `gie_765401319833b232` | pose_action | pass | fail | 4 | 9 |  | false-fail |
| 97 | `gie_99ee3401d98ac11f` | pose_action | fail | pass | 9 | 9 |  | false-pass |
| 98 | `gie_af37cb1e14c6b296` | pose_action | fail | pass | 8 | 8 |  | false-pass |
| 99 | `gie_e19c2f2717cb367d` | pose_action | pass | fail | 9 | 3 |  | false-fail |
| 100 | `gie_f6553fe794a01a39` | pose_action | fail | pass | 9 | 6 | ✓ | false-pass |
| 101 | `pico_0b8c850a9018f9fa` | pose_action | fail | pass | 6 | 9 | ✓ | false-pass |
| 102 | `pico_397c79bb3e9e5b48` | pose_action | fail | pass | 8 | 8 |  | false-pass |
| 103 | `pico_653979c400159934` | pose_action | fail | pass | 8 | 8 |  | false-pass |
| 104 | `pico_cdaa26172f3be0e0` | pose_action | fail | pass | 9 | 9 |  | false-pass |
| 105 | `pico_d96b2ada26b3df53` | pose_action | fail | pass | 8 | 9 |  | false-pass |
| 106 | `pico_04d7fb6bb5f47a6d` | stylize_preserve_id | fail | pass | 9 | 8 |  | false-pass |
| 107 | `pico_31a4d0cea0b0f04f` | stylize_preserve_id | fail | pass | 7 | 8 |  | false-pass |
| 108 | `pico_344515d5666278bc` | stylize_preserve_id | fail | pass | 9 | 5 | ✓ | false-pass |
| 109 | `pico_3b37bc08a1589214` | stylize_preserve_id | fail | pass | 9 | 9 |  | false-pass |
| 110 | `pico_48eba201a9e48443` | stylize_preserve_id | fail | pass | 8 | 8 |  | false-pass |
| 111 | `pico_7782c149344c7ce4` | stylize_preserve_id | fail | pass | 9 | 9 |  | false-pass |
| 112 | `pico_81a900e746d76ee5` | stylize_preserve_id | fail | pass | 8 | 9 |  | false-pass |
| 113 | `pico_8988f5ea706aa6f7` | stylize_preserve_id | fail | pass | 9 | 9 |  | false-pass |
| 114 | `pico_97df4b1d7094f40e` | stylize_preserve_id | fail | pass | 9 | 9 |  | false-pass |
| 115 | `pico_a61903fde04a411d` | stylize_preserve_id | fail | pass | 9 | 6 | ✓ | false-pass |
| 116 | `pico_a9fbecf1338bf290` | stylize_preserve_id | fail | pass | 8 | 8 |  | false-pass |
| 117 | `pico_abbc10e8bfe25320` | stylize_preserve_id | fail | pass | 9 | 8 |  | false-pass |
| 118 | `pico_080f76579c05acfe` | stylize_symbolic | fail | pass | 9 | 5 | ✓ | false-pass |
| 119 | `pico_41616974372f10d2` | stylize_symbolic | fail | pass | 9 | 8 |  | false-pass |
| 120 | `pico_61a8ec4eac1cea2b` | stylize_symbolic | fail | pass | 9 | 7 |  | false-pass |
| 121 | `pico_8ddf4dd377e49a20` | stylize_symbolic | pass | fail | 6 | 4 |  | false-fail |
| 122 | `pico_9916483a3c4066eb` | stylize_symbolic | fail | pass | 9 | 8 |  | false-pass |
| 123 | `pico_fff4a0734912aca0` | stylize_symbolic | fail | pass | 8 | 6 | ✓ | false-pass |

Wrote 123 divergences to `rounds/round2/divergences_v3.jsonl` (for downstream HTML review)
