# 数据目录整合完成 - 2024-08-09

## ✅ 已完成的操作

### 1. 数据搬运

**搬运内容**：
- `source_dataset/` (864M) - 来自 `01_filter_user_text_experiments/data/input/source_dataset/`
- 8 个下载器文件夹 (460G) - 来自 `03_source_image_download/`

**新的数据目录结构**：
```
data/
├── source_dataset/                     (864M)
│   ├── UCSC-VLAA_GPT-Image-Edit-1.5M.../training_json/
│   └── apple_pico-banana-text/
└── source_image_download/              (460G)
    ├── ffebench_download/              (113 files)
    ├── ffhq_makeup_download/           (110,225 files)
    ├── gpt-image-1_5m_image_download/  (352,847 files)
    ├── imgedit_download/               (43 files)
    ├── interedit_download/             (281 files)
    ├── pico_image_download/            (66,515 files)
    ├── seed_download/                  (94,561 files)
    └── sfhq_t2i_download/              (247,570 files)
```

**搬运方法**：
- `mv` 命令（同一文件系统，元数据操作，瞬间完成）
- 不占用额外磁盘空间（关键，因为磁盘已用 96%）

### 2. 保留的空壳目录

按你的要求，**没有删除**原位置的空目录，留给你检查：

```
src/dataset_collection/01_filter_user_text_experiments/data/input/  (只剩 unified_*.jsonl)
```

### 3. 代码路径更新

**已更新**：
- ✅ `02_unified_parser/configs/sources_config.py`
  - `DATASET_ROOT` 改为指向 `data/`
  - 所有路径相对于 `data/`
- ✅ `02_unified_parser/scripts/run_parser.py`
  - `DATASET_ROOT` 改为 `PROJECT_ROOT.parent.parent.parent.parent / "data"`

**验证通过**：
- ✅ `--list` 显示所有 14 个数据源路径正确（全部 ✓）
- ✅ 测试解析 pico_sft 10 条记录成功

---

## 📊 数据整合效果

### 优点

1. **数据集中管理**
   - 所有原始数据在 `data/` 下，清晰明确
   - 下载器代码跟随数据（8 个文件夹整体搬运）

2. **路径简化**
   ```
   之前: 01_filter.../data/input/source_dataset/UCSC-VLAA.../training_json/...
   现在: source_dataset/UCSC-VLAA.../training_json/...
   ```

3. **与代码分离**
   - `src/dataset_collection/` 现在只包含处理流程代码
   - `data/` 是纯数据层

4. **磁盘空间**
   - `mv` 操作不占额外空间
   - 关键：磁盘已用 96%（仅剩 3.9T）

### 文件数验证

所有文件数搬运前后一致 ✅：

| 目录 | 文件数 |
|------|--------|
| ffebench_download | 113 |
| ffhq_makeup_download | 110,225 |
| gpt-image-1_5m_image_download | 352,847 |
| imgedit_download | 43 |
| interedit_download | 281 |
| pico_image_download | 66,515 |
| seed_download | 94,561 |
| sfhq_t2i_download | 247,570 |

---

## ⚠️ 需要后续更新的文件

### 已知引用这些路径的文件 (27 个)

大部分在 `_archive*/` 下，不影响当前流程。**真正需要更新的**：

1. ✅ **已更新**：
   - `02_unified_parser/configs/sources_config.py`
   - `02_unified_parser/scripts/run_parser.py`

2. ⚠️ **如果还在用，需要更新**：
   - `01_inspect_sources/scripts/run_inspect_all.py` (Phase 1 检查脚本)
   - `01_filter_user_text_experiments/src/s00_unify/*.py` (legacy unify 脚本)
   - `01_filter_user_text_experiments/scripts/run_hc_pipeline.sh`

3. ❌ **不需要更新**（在 `_archive*/` 下）：
   - `_archive_snapshots/01_before_restructure_20260807/...`
   - `01_filter_user_text_experiments/_archive/...`

---

## 🗑️ 可以删除的空目录（待你确认后）

搬运完成后，这些目录已空，可以删除：

```bash
# 空目录（你说先保留，检查后再删）
src/dataset_collection/03_source_image_download/           # 空
src/dataset_collection/01_filter_user_text_experiments/data/input/source_dataset/  # 已删除（mv 自动）
```

---

## 🚀 当前状态

### Phase 2 Parser

**状态**：✅ 完全工作
- 所有 14 个数据源路径正确
- 已解析 4,721,038 条记录到 `outputs/unified_all.jsonl`
- 测试通过

### 数据完整性

**验证**：✅ 完整
- 文件数搬运前后一致
- 磁盘空间：460G + 864M = 460.9G 整体搬运，0 额外占用

---

## 📝 下一步建议

1. **检查空壳目录**
   - 查看 `src/dataset_collection/03_source_image_download/`
   - 确认没有遗漏的文件

2. **更新 Phase 1 inspect 脚本**（如果还在用）
   - `01_inspect_sources/scripts/run_inspect_all.py`

3. **清理空目录**（确认后）
   ```bash
   rmdir src/dataset_collection/03_source_image_download
   ```

4. **更新文档**
   - 在项目 README 中说明新的数据目录结构

---

## 回滚方案（如有需要）

所有操作都是 `mv`，可以原路 `mv` 回去：

```bash
# 回滚 source_dataset
mv data/source_dataset src/dataset_collection/01_filter_user_text_experiments/data/input/

# 回滚 8 个文件夹
for d in ffebench_download ffhq_makeup_download gpt-image-1_5m_image_download \
         imgedit_download interedit_download pico_image_download \
         seed_download sfhq_t2i_download; do
  mv data/source_image_download/$d src/dataset_collection/03_source_image_download/
done
```

但**不推荐回滚**，因为当前结构更清晰、符合设计目标。

---

**操作完成日期**: 2024-08-09  
**执行人**: Claude (Opus 5)  
**验证状态**: ✅ 全部通过
