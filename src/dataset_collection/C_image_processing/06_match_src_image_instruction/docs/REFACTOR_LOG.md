# 重构日志：去掉 reuse_scan_root 缓存机制，统一为 output_scan_root

## ✅ 全部完成（01-05）

### 01_classify_instruction_in_taxonomy.py

**重构内容：**
1. ✅ 统一 JSONL 工具函数
2. ✅ 实现"输入多少条，输出就多少条"逻辑
3. ✅ 断点续传：基于 `classify_info` 字段完整性
4. ✅ 优化变量名：`filtered_records` → `passed_records`，`cut` → `filter_stats`

**新增字段：** `r["classify_info"]`
**保留机制：** `--dedup_scan_root`（跨 subset 去重）

---

### 02_judge_image_quality.py

**重构内容：**
1. ✅ 统一 JSONL 工具函数
2. ✅ 实现交集/差集逻辑，断点续传基于 `image_info` 字段完整性
3. ✅ 移除 `by_image.jsonl` 图级缓存文件，改为 `output_scan_root` 统一扫描
4. ✅ `is_human_centric` 判断改为先检查 `label` 字段存在性，再检查布尔值

**新增字段：** `r["image_info"]`
**移除：** `--image_cache_scan_root`、`by_image.jsonl`

---

### 03_judge_valid_instruction.py

**重构内容：**
1. ✅ 统一 JSONL 工具函数
2. ✅ 交集/差集逻辑 + 断点续传
3. ✅ 跨 subset 复用：`load_seen_uid_to_judge_info()`，键改为 `uid`（原来是 `(image, instructions)` pair）
4. ✅ 移除 `--reuse_scan_root`，改为 `--output_scan_root`
5. ✅ `is_human_centric` 判断改为 label 字段检查

**新增字段：** `r["judge_info"]`

---

### 04_fix_invalid_instruction.py

**重构内容：**
1. ✅ 统一 JSONL 工具函数
2. ✅ 交集/差集逻辑 + 断点续传
3. ✅ 跨 subset 复用：`load_seen_uid_to_fix_info()`，键为 `uid`
4. ✅ 移除 `--reuse_scan_root`，改为 `--output_scan_root`
5. ✅ 移除 `--is_human_centric_threshold` 参数

**新增字段：** `r["fix_info"]`、`r["reverse_info"]`

---

### 05_verify_reverse_instruction.py

**重构内容：**
1. ✅ 统一 JSONL 工具函数
2. ✅ 交集/差集逻辑 + 断点续传
3. ✅ 跨 subset 复用：`load_seen_realimg_instruct_pair_to_verify_info()`
4. ✅ 移除 `--reuse_scan_root`，改为 `--output_scan_root`
5. ✅ 移除 `--is_human_centric_threshold` 参数

**新增字段：** `r["verify_info"]`

---

## 输出目录结构（重组后）

旧结构带阈值档目录（`512_5_5/`、`1024_5_5/`、`6/`），已通过一次性迁移脚本合并为：

```
outputs/<step>/<source_name>/<subset>/hc_labeled.jsonl
```

`by_edit.jsonl` 和 `by_image.jsonl` 已标记为 `.bak`，不再生成。

## 断点续传主键

| 步骤 | 主键 |
|------|------|
| 01 | `uid`（`classify_info` 完整性检查） |
| 02 | `uid`（`image_info` 完整性检查） |
| 03 | `uid`（`judge_info` 完整性检查） |
| 04 | `uid`（`fix_info` + `reverse_info` 完整性检查） |
| 05 | `uid`（`verify_info` 完整性检查） |

