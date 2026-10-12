# Phase: Sample for Test

从 Phase 04 标注完的记录中，**抽样 N 条（如 200）用于 smoke test**，避免一上来就跑全量生图花掉几千美元才发现配置有问题。

---

## 快速开始（使用新版 sample_v2.py）

```bash
cd src

# 抽 200 条，按 taxonomy v2 的 part 分层
python3 -m sample_v2 --n 200 --out ../outputs/smoke_200.jsonl

# 抽 30 条做最小测试
python3 -m sample_v2 --n 30 --out ../outputs/smoke_30.jsonl
```

**前置条件**：
- `00_unified_data_processing/03_rule_filter/outputs/hc_keep.jsonl` 存在
- `00_unified_data_processing/04_llm_filter/outputs/hc_labeled.jsonl` 存在（04 跑完后 `apply_labels.py` 生成）

---

## 两个版本

### `sample_v2.py`（当前使用，2026-08-13）

- **适配 taxonomy v2**（face/hair/body/clothing/accessory/person/non_human/other_human）
- 按 `edits[].part` 分层抽样
- 自动转换 hc_keep 里的旧 pico category（用 `map_legacy`）
- 读取路径：
  - `03_rule_filter/outputs/hc_keep.jsonl`
  - `04_llm_filter/outputs/hc_labeled.jsonl`

### `sample_for_smoke.py`（已废弃）

- 适配旧 14 类 taxonomy（face_makeup, face_expression, hair_color, ...）
- 按旧 `category` 分层
- 读取路径指向已删除的 `01_filter_user_text_experiments`

---

## 输出格式

JSONL，每条记录：

```json
{
  "uid": "pico_xxx_v0",
  "instructions": ["Change hair to red"],
  "source_subset": "pico/sft",
  "src_image_ref": "https://live.staticflickr.com/...",
  "tgt_image_ref": ["xxx.jpg"],
  "label": {
    "is_human_centric": true,
    "person_count": "single",
    "edits": [
      {
        "part": "hair",
        "aspect": "color",
        "operation": "change",
        "scope": "global"
      }
    ]
  }
}
```

这个输出可以直接喂给 `02_generate_targets`。

---

## 筛选条件

1. **is_human_centric = true**（hc_keep 全是，hc_labeled 需要过滤）
2. **有可下载的 src URL**（`pico/*` 子集 + `http://` 或 `https://` 开头）

非 pico 子集（imgedit/interedit/...）的图片需要单独下载，不在 smoke test 范围。

---

## 分层策略

按 `edits[0].part` 分组，每个 part 分配相同配额（`ceil(n / num_parts)`）：

```
假设抽 200 条，有 8 个 part:
  配额 = 200 / 8 = 25

  face      25 条
  hair      25 条
  body      25 条
  clothing  25 条
  ...
```

如果某个 part 池子不足 25 条，取全部；如果总数不足 200，从剩余池补充。

---

## 下一步

抽样完成后，输出传给 `02_generate_targets`：

```bash
cd ../02_generate_targets/scripts
bash run_generate.sh smoke_200
```
