# 重构计划：移除--reuse_scan_root并统一数据存储

## 核心原则（已确定，所有步骤遵循）

1. **输入多少条，输出就多少条** —— 不满足筛选条件的记录原样写出，不删除
2. **统一交集/差集逻辑** —— 先写已有且完整的（交集），再追加处理新的（差集）
3. **禁止独立缓存文件** —— 不写 `by_edit.jsonl`、`by_image.jsonl` 等，断点续传只依赖输出文件本身
4. **跨 subset 共享数据通过读盘构建** —— 扫描所有 subset 的 `hc_labeled.jsonl`，每次运行可重建，不依赖单独缓存文件
5. **新增字段用注释标记** —— `# 新增字段：r["xxx"]`，方便快速定位
6. **工具函数统一** —— `load_jsonl_records` / `load_jsonl_values` / `write_jsonl_file` / `has_complete_field` / `split_has_complete_and_todo`

## 统一处理逻辑（所有文件遵循）

```python
# 1. 读取输入
input_records = load_jsonl_records(input_file)

# 2. 读取输出文件已有记录
existing_records, existing_uids = load_jsonl_values(output_file, uid_key)

# 3. 阈值筛选 —— 不满足的原样写出（追加）
passed_records, filtered_out_records, filter_stats = filter_records(input_records, ...)
write_jsonl_file(output_file, filtered_out_records, mode="a")

# 4. 跨 subset 去重（如有）
seen = load_seen(...)
passed_records = [r for r in passed_records if record_key(r) not in seen]

# 5. 拆分交集/差集
has_complete_results, to_process_records = split_has_complete_and_todo(passed_records, existing_uids, uid_key)

# 6. 写交集（w 模式，一次性写入）
write_jsonl_file(output_file, has_complete_results, mode="w")

# 7. 处理差集（纯内存处理函数 + main 负责写文件）
for chunk in batches:
    processed_chunk = process_batch_xxx(chunk, ...)  # 纯内存，不碰文件
    for r in processed_chunk:
        fout.write(...)
    fout.flush()
```

## 写入顺序规则（重要，踩过的坑）

**正确顺序：**
```
1. write_jsonl_file(out_path, has_complete_results, mode="w")   # 交集，覆盖写
2. write_jsonl_file(out_path, filtered_out_records, mode="a")   # 筛掉的，追加
3. open(out_path, "a") as fout: ...                             # 差集，边处理边追加
```

**错误顺序（01/02 曾经存在的 bug）：**
```
write_jsonl_file(out_path, filtered_out_records, mode="a")  # 先追加
...
write_jsonl_file(out_path, has_complete_results, mode="w")  # "w" 覆盖，filtered_out 丢失！
```

**特殊情况：** 如果 `passed_records` 为空（全部被筛掉），说明没有交集/差集需要写，此时直接 `write_jsonl_file(out_path, filtered_out_records, mode="a")` 追加即可，不经过交集写入步骤。



## filter_records 各步骤检查的条件

| 步骤 | 检查条件 |
|------|---------|
| 01 | is_human_centric + short_side + aesthetic_clip |
| 02 | is_human_centric + short_side + aesthetic_clip + in_taxonomy |
| 03 | is_human_centric + short_side + aesthetic_clip + in_taxonomy + is_portrait + min_aesthetic_portrait |
| 04 | 同 03（+ judge_valid 通过） |
| 05 | 同 04 |

## 各步骤新增字段

- **05/measure_resolution.py**：`r["real_image_ref_info"]["size"]`
- **05/score_images.py**：`r["real_image_ref_info"]["aesthetic_score"]`
- **06/01_classify_instruction_in_taxonomy.py**：`r["classify_info"]`
- **06/02_judge_image_quality.py**：`r["image_info"]`
- **06/03_judge_valid_instruction.py**：`r["judge_info"]`
- **06/04_fix_invalid_instruction.py**：`r["fix_info"]` + `r["reverse_info"]`（待确认）
- **06/05_verify_reverse_instruction.py**：`r["verify_info"]`（待确认）

## 变量命名规范（重要！）

**禁止使用 `cache` 这种模糊的词**，必须清晰表达映射关系：

| 文件 | 映射关系 | 正确命名 | ❌ 错误命名 |
|------|----------|----------|-------------|
| 02 | 图ID → image_info | `imageid2image_info` | `cache`, `info_dict` |
| 03 | (图,指令) → judge_info | 函数内：`realimg_instruct_pair_to_info_map`<br>main：`img_instruct_to_info_map` | `cache`, `record_cache` |
| 04 | (图,指令) → fix_info | 函数内：`realimg_instruct_pair_to_info_map`<br>main：`img_instruct_to_info_map` | `cache`, `fixed_cache` |
| 05 | (图',反向指令) → reverse_info | 函数内：`realimg_instruct_pair_to_info_map`<br>main：`img_instruct_to_info_map` | `cache`, `reverse_cache` |

**命名原则**：
- ✅ 使用 `*_to_*_map` 或 `*2*` 模式，清晰表达映射关系
- ✅ 函数内部用完整描述：`realimg_instruct_pair_to_info_map`（强调 pair）
- ✅ main 中可简化但仍清晰：`img_instruct_to_info_map`
- ❌ 禁止用 `cache`、`dict`、`data` 等模糊词
- ❌ 禁止无意义的缩写

**03 的主键说明**：
- (图, 指令) 中的「图」是 `real_image_ref`（自然图像）
- 「指令」是 `original instruction`（数据集最原始版本）
- **不是**我们改过或者逆向的指令
- 严格按照 **自然图像 + 原始指令** 作为主键

## 已完成

### 05_filter_src_image/

- ✅ `measure_resolution.py` —— 函数化重构，`split_human_and_non_human`，交集/差集
- ✅ `score_images.py` —— 同上，`process_batch_aesthetic` 纯内存，main 写文件

### 06_match_src_image_instruction/

- ✅ `01_classify_instruction_in_taxonomy.py` —— 全部原则落地，`process_batch_classify` 纯内存，`filter_records` 四条件，`passed_records`/`filtered_out_records`/`filter_stats` 命名
- ✅ `02_judge_image_quality.py` —— 删除 `by_image.jsonl` 缓存机制，改用 `build_imageid2image_info` 从所有 subset 输出读盘构建，`process_batch_judge` 纯内存
- ✅ `03_judge_valid_instruction.py` —— 删除 `--reuse_scan_root`，统一工具函数，实现交集/差集，变量命名规范化（`realimg_instruct_pair_to_info_map` / `img_instruct_to_info_map`）
- ✅ `04_fix_invalid_instruction.py` —— 添加 `--output_scan_root` 机制，统一工具函数，交集/差集逻辑已正确实现，写入顺序正确，`load_seen_fix_info` 从所有 subset 读盘构建 (图,指令) → {fix_info, reverse_info} 映射
- ✅ `run.sh` —— 删除 `classify_cache_dir`、`image_cache_dir`、`image_cache_scan_root`、`side_output_by_edit`、`side_output_by_image`；02 调用换成 `--output_scan_root`，加阈值参数；两个分支同步更新

## 待处理

### 06_match_src_image_instruction/

- ✅ `05_verify_reverse_instruction.py` —— 删除 `--reuse_scan_root`，添加 `load_seen_verify_info()`，变量改为 `realimg_instruct_pair_to_info_map`，键为 `(real_image, instructions)`
- 🔜 `run.sh` 04/05 部分 —— 删除 `--reuse_scan_root` 参数，添加 `--output_scan_root` 参数

### 07_generate_tgt_image/

- 🔜 整体重构（范围待确认）

## 已知问题 / 需验证

1. **写入顺序**：`write_jsonl_file(mode="w")` 会覆盖文件，需确认 `filtered_out_records` 追加写入和交集覆盖写入的顺序是否正确（目前 02 的实现：先追加 filtered_out，再 "w" 写交集，会丢失 filtered_out —— **需要修复**）
2. **01 的 `--cache_dir` 参数**：run.sh 里已删除，但 01 的 argparse 里还有这个参数定义，需要确认是否也要从代码里删掉
3. **03/04/05 的字段名**：需要读一下代码确认实际字段名再写 filter_records



**核心目标：简化结构，去掉缓存文件，但保证断点续传功能正常工作**

- ✅ 移除复杂的跨档缓存机制（`--reuse_scan_root`）
- ✅ 保留断点续传功能（只依赖输出文件本身）
- ✅ 统一处理逻辑：先筛选 → 再检查字段 → 最后调用MLLM
- ✅ 代码更简洁、更易维护、更不容易出错

**重构范围**：
1. `dataset_collection/C_image_processing/05_filter_src_image/`
2. `dataset_collection/C_image_processing/06_match_src_image_instruction/`
3. `dataset_collection/C_image_processing/07_generate_tgt_image/`

**实施顺序**：按目录顺序，一步一步来
- 先改05，测试通过后
- 再改06，测试通过后
- 最后改07

## 问题总结

### 问题1：--reuse_scan_root机制多余且有害
- 跨档缓存复用增加复杂度
- 修改prompt后仍然跳过样本，导致没有使用新prompt重新处理
- 维护困难，需要手动清除多个档的缓存

### 问题2：03/04/05步骤在修改prompt后仍然跳过
- 虽然改了prompt，但再次运行时显示"断点续传：已处理 X 条"
- 原因：`load_done`读取了输出文件，这些uid已经在文件里，所以被跳过
- 结果：新prompt没有被使用

### 问题3：数据分散在多个阈值档文件夹
- 当前结构：
  ```
  1024_5_5/1/hc_raw.jsonl
  1024_5_5/2/scan_results.jsonl
  1024_5_5/3/valid_instructions.jsonl
  512_5_5/1/hc_raw.jsonl
  512_5_5/2/scan_results.jsonl
  512_5_5/3/valid_instructions.jsonl
  ```
- 相同uid的记录分散在不同文件夹
- 重复存储，难以管理

## 解决方案

### 方案1：移除--reuse_scan_root机制

**影响的文件**：
- `src/01_remove_oos.py`
- `src/02_scan_image.py`
- `src/03_judge_valid_instruction.py`
- `src/04_fix_invalid_instruction.py`
- `src/05_verify_reverse_instruction.py`

**修改内容**：
1. 删除`--reuse_scan_root`参数
2. 删除`collect_done_from_roots`函数
3. 简化断点续传逻辑：只依赖`load_done(output_file)`

## 统一处理逻辑（已确定，所有步骤遵循）

### 核心模式：交集/差集 + 边处理边写入

```python
# 1. 读取输入
input_records = load_jsonl_records(input_file)

# 2. 读取输出文件已有的记录（如果存在）
existing_records, existing_uids = load_jsonl_values(output_file, uid_key)

# 3. 拆分交集（已有且完整）和差集（待处理）
has_complete_results, to_process_records = split_has_complete_and_todo(
    input_records, existing_uids, uid_key)

# 4. 先写交集 —— "w" 模式一次性写入，保护已有数据
write_jsonl_file(output_file, has_complete_results, mode="w")

# 5. 处理差集（筛选 + 检查字段 + 调用处理函数）
# ⚠️ 关键：边处理边追加写入，防止中途 kill 导致丢失数据
with open(output_file, "a") as f:
    for r in to_process_records:
        # 筛选：不满足条件的原样写出
        if not passes_filter(r):
            pass  # r 保持原样

        # 检查字段：已有则直接用，缺失则调用 MLLM
        elif has_field(r):
            pass  # r 保持原样

        else:
            # 新增字段：r["本步骤字段"]
            r["本步骤字段"] = call_mllm(r)

        # 统一写入（每条记录处理完就写）
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()  # 立即刷盘，防止 kill 丢数据
```

### 各步骤新增字段：
- **05/measure_resolution.py**：`r["real_image_ref_info"]["size"]`
- **05/score_images.py**：`r["real_image_ref_info"]["aesthetic_score"]`
- **06/01_classify_instruction_in_taxonomy.py**：`r["classify_info"]`
- **06/02_judge_image_quality.py**：`r["image_info"]`
- **06/03_judge_valid_instruction.py**：`r["judge_info"]`
- **06/04_fix_invalid_instruction.py**：`r["fix_info"]` + `r["reverse_info"]`
- **06/05_verify_reverse_instruction.py**：`r["verify_info"]`

### 工具函数（所有文件共享同一套约定）：
```python
def load_jsonl_records(filepath)        # 读取 JSONL → list，文件不存在返回 []
def load_jsonl_values(filepath, key)    # 读取 JSONL → (list, {key: record} dict)
def write_jsonl_file(path, records, mode="w")  # 写入 JSONL
def has_complete_field(r)               # 检查本步骤新增字段是否完整（每个文件各自实现）
def split_has_complete_and_todo(input_records, existing_uids, uid_key)  # 拆分交集/差集
```

### 注意事项：
1. **先写交集再追加差集**：防止中途中断导致已有数据丢失
2. **每条记录处理完立即 flush**：防止 kill 进程丢失最后几条
3. **新增字段用注释标记**：`# 新增字段：r["xxx"]`，方便快速定位
4. **has_complete_field 检查的就是新增字段**：两处逻辑保持一致



### 方案2：统一数据存储为单一全集文件

**核心思想**：
- 所有样本存储在**同一个文件**中
- 每条记录增加字段标记其属性：
  - `min_resolution`: 512 或 1024
  - `clip_aesthetic`: 5 或 6
  - `vlm_aesthetic`: 5 或 6
- 记录内容**总是全集**：所有样本都保存，不论是否满足当前筛选条件
- 各步骤代码在处理时：
  1. 先筛选满足分辨率和美学打分的样本
  2. 检查这些样本的结果字段是否齐全
  3. 如果字段缺失，调用MLLM补全
  4. 如果字段齐全，跳过
  5. **不满足筛选条件的样本直接保存，不检查字段**

**新的目录结构**：
```
outputs/
  all_samples.jsonl          # 全集，所有样本
  01_oos_removed.jsonl       # 01步骤输出
  02_scanned.jsonl           # 02步骤输出
  03_validated.jsonl         # 03步骤输出
  04_fixed.jsonl             # 04步骤输出
  05_verified.jsonl          # 05步骤输出
  06_final.jsonl             # 最终输出
```

**记录结构示例**：
```json
{
  "uid": "pico_12345_attemptA_v0",
  "min_resolution": 1024,
  "clip_aesthetic": 5,
  "vlm_aesthetic": 6,
  "real_image_ref": "abc123.jpg",
  "instructions": ["..."],
  
  // 01步骤字段
  "in_taxonomy": true,
  
  // 02步骤字段
  "edit_instruction_checks": [...],
  
  // 03步骤字段
  "vlm_validation": {...},
  
  // 04步骤字段
  "fix_info": {...},
  
  // 05步骤字段
  "verify_info": {...}
}
```

**各步骤处理逻辑**：
```python
def process_step(input_file, output_file, resolution_filter, aesthetic_filter):
    """
    通用步骤处理逻辑
    
    Args:
        resolution_filter: 512 或 1024 或 None（处理所有）
        aesthetic_filter: (clip_min, vlm_min) 或 None
    """
    records = load_jsonl(input_file)
    done = load_done(output_file)
    
    results = []
    for r in records:
        uid = r['uid']
        
        # 检查是否满足筛选条件
        passes_filter = True
        if resolution_filter:
            passes_filter &= (r['min_resolution'] == resolution_filter)
        if aesthetic_filter:
            clip_min, vlm_min = aesthetic_filter
            passes_filter &= (r['clip_aesthetic'] >= clip_min)
            passes_filter &= (r['vlm_aesthetic'] >= vlm_min)
        
        if not passes_filter:
            # 不满足筛选条件：直接保存，不调用MLLM
            results.append(r)
            continue
        
        # 满足筛选条件：检查结果字段是否存在
        if uid in done and has_required_fields(r):
            # 字段齐全：跳过
            results.append(r)
            continue
        
        # 字段缺失：调用MLLM处理
        processed = call_mllm(r)
        results.append(processed)
    
    save_jsonl(results, output_file)
```

**代码调用示例**：
```bash
# 只处理 1024 分辨率、clip美学>=5、vlm美学>=5 的样本
python -m src.03_judge_valid_instruction \
  --input_file outputs/02_scanned.jsonl \
  --output_file outputs/03_validated.jsonl \
  --min_resolution 1024 \
  --min_clip_aesthetic 5 \
  --min_vlm_aesthetic 5

# 处理所有样本（不筛选）
python -m src.03_judge_valid_instruction \
  --input_file outputs/02_scanned.jsonl \
  --output_file outputs/03_validated.jsonl
```

### 方案3：修改prompt后的重新处理逻辑

**当前问题**：
- 修改了03/04/05的prompt
- 再次运行时，记录已经有`judge_info`字段，被跳过
- 新prompt没有被使用

**解决方案**：自动检查字段完整性
- **核心思想**：代码自动判断本步骤的字段是否存在且非空
- **不需要用户手动删除记录或添加参数**
- 这个逻辑已经体现在上面的`process_step_03`示例中：检查`judge_info`字段是否存在

**字段检查逻辑**：
```python
# 03步骤：检查 judge_info
if 'judge_info' in r and r['judge_info'] is not None:
    results.append(r)  # 字段存在，跳过
else:
    r["judge_info"] = call_mllm(r)  # 字段缺失，处理
    results.append(r)

# 04步骤：检查 fix_info
if 'fix_info' in r and r['fix_info'] is not None:
    results.append(r)
else:
    r["fix_info"] = call_mllm(r)
    results.append(r)

# 05步骤：检查 verify_info
if 'verify_info' in r and r['verify_info'] is not None:
    results.append(r)
else:
    r["verify_info"] = call_mllm(r)
    results.append(r)
```

**修改prompt后的处理方式**：
1. 找出需要重新处理的记录（比如包含left/right的）
2. 从输出文件中删除这些记录的对应字段：
   ```python
   for r in records:
       if r['uid'] in uids_to_reprocess:
           r.pop('judge_info', None)  # 删除字段
   ```
3. 重新运行步骤，代码会自动检测到字段缺失，重新调用MLLM

## 实施步骤

### 阶段1：重构 05_filter_src_image（优先级：高）

**涉及文件**：
```
dataset_collection/C_image_processing/05_filter_src_image/
├── src/
│   ├── 01_remove_oos.py
│   ├── 02_scan_image.py
│   └── ...
└── scripts/
    └── run.sh
```

**修改内容**：
1. 检查每个步骤脚本中是否有`--reuse_scan_root`参数
2. 删除`--reuse_scan_root`参数定义
3. 删除`load_reusable`函数（如果有）
4. 删除跨档复用逻辑（`status="reuse"`相关代码）
5. 保留`load_done`函数（只读取输出文件）
6. 修改处理逻辑：先筛选 → 检查字段 → 调用MLLM
7. 修改`scripts/run.sh`：删除`--reuse_scan_root`参数传递
8. 测试：运行一个小样本验证功能正常

### 阶段2：重构 06_match_src_image_instruction（优先级：高）

**涉及文件**：
```
dataset_collection/C_image_processing/06_match_src_image_instruction/
├── src/
│   ├── 01_remove_oos.py
│   ├── 02_scan_image.py
│   ├── 03_judge_valid_instruction.py
│   ├── 04_fix_invalid_instruction.py
│   ├── 05_verify_reverse_instruction.py
│   └── ...
└── scripts/
    └── run.sh
```

**修改内容**（与05相同）：
1. 删除所有步骤中的`--reuse_scan_root`参数
2. 删除`load_reusable`函数
3. 删除跨档复用逻辑
4. 统一处理逻辑
5. 修改`scripts/run.sh`
6. 测试

### 阶段3：重构 07_generate_tgt_image（优先级：高）

**涉及文件**：
```
dataset_collection/C_image_processing/07_generate_tgt_image/
├── src/
│   └── ...
└── scripts/
    └── run.sh
```

**修改内容**（与05/06相同）：
1. 删除`--reuse_scan_root`参数
2. 删除`load_reusable`函数
3. 删除跨档复用逻辑
4. 统一处理逻辑
5. 修改`scripts/run.sh`
6. 测试

### 阶段4：统一数据存储（优先级：中，可选）

这个阶段是可选的，可以在完成阶段1-3后，根据实际需要决定是否实施。

**核心思想**：
- 所有样本存储在同一个文件中
- 增加字段标记属性（`min_resolution`, `clip_aesthetic`, `vlm_aesthetic`）
- 代码根据筛选条件处理

**详见原文档中的"方案2：统一数据存储为单一全集文件"部分**

## 测试计划

### 测试1：移除--reuse_scan_root后的断点续传（每个阶段都要测试）
```bash
# 以06_match_src_image_instruction的03步骤为例

# 1. 准备测试数据（10条记录）
head -10 outputs/02_scan_image/.../hc_labeled.jsonl > test_input.jsonl

# 2. 第一次运行，处理5条后手动中断（Ctrl+C）
python -m src.03_judge_valid_instruction \
  --input_file test_input.jsonl \
  --output_file test_output.jsonl \
  --input_image_dir /path/to/images \
  --workers 1

# 检查：test_output.jsonl 应该有约5条记录

# 3. 再次运行，应该从第6条继续
python -m src.03_judge_valid_instruction \
  --input_file test_input.jsonl \
  --output_file test_output.jsonl \
  --input_image_dir /path/to/images \
  --workers 1

# 验证：
# - 日志显示"断点续传：输出文件已有 5 条记录"
# - 不会重新处理前5条
# - 最终test_output.jsonl有10条记录
```

### 测试2：修改prompt后的重新处理
```bash
# 1. 使用旧prompt运行03步骤
python -m src.03_judge_valid_instruction \
  --input_file test_input.jsonl \
  --output_file test_output.jsonl \
  --input_image_dir /path/to/images

# 检查：记录有judge_info字段

# 2. 修改prompt代码（比如修改left/right处理规则）

# 3. 编写脚本清除需要重新处理的记录的judge_info字段
python3 <<'EOF'
import json

input_file = "test_output.jsonl"
uids_to_reprocess = ["uid1", "uid2", "uid3"]  # 需要重新处理的uid列表

records = []
with open(input_file, 'r') as f:
    for line in f:
        r = json.loads(line)
        if r['uid'] in uids_to_reprocess:
            r.pop('judge_info', None)  # 删除judge_info字段
        records.append(r)

with open(input_file, 'w') as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
EOF

# 4. 重新运行03步骤
python -m src.03_judge_valid_instruction \
  --input_file test_output.jsonl \
  --output_file test_output.jsonl \
  --input_image_dir /path/to/images

# 验证：只有judge_info缺失的记录被重新处理，使用了新prompt
```

### 测试3：完整流程测试（每个阶段完成后）
```bash
# 使用scripts/run.sh运行完整流程
cd 06_match_src_image_instruction
bash scripts/run.sh

# 验证：
# - 所有步骤正常完成
# - 断点续传正常工作
# - 输出文件记录数正确
# - 日志中没有"抄别的阈值档"相关信息
```

## 风险和注意事项

1. **数据迁移风险**：合并现有分散文件时，确保uid唯一性
2. **字段缺失检查**：`has_required_fields`函数需要准确定义每个步骤的必需字段
3. **向后兼容**：旧的输出文件可能没有`min_resolution`等字段，需要处理
4. **测试覆盖**：在小数据集上充分测试后再应用到完整数据集

## 预期收益

1. **简化代码**：移除复杂的跨档缓存逻辑
2. **提高可维护性**：单一数据源，易于管理和调试
3. **避免错误**：不会因为缓存复用而使用旧prompt的结果
4. **灵活性**：可以轻松筛选不同阈值档的样本进行处理
5. **节省存储**：不重复存储相同uid的记录

## 待讨论问题

1. **全集文件大小**：如果样本数量很大，单一文件是否会有性能问题？
2. **字段命名**：`min_resolution`, `clip_aesthetic`, `vlm_aesthetic`是否合适？
3. **筛选参数**：是否需要更灵活的筛选表达式（如`--filter "resolution==1024 and clip>=5"`）？
4. **数据迁移时机**：是否现在就迁移，还是等当前批次处理完成后再迁移？
