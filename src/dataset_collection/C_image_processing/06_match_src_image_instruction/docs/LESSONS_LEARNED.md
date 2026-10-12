# 踩过的坑与教训

## 教训1：边处理边写入，每条立即 flush

### 问题
原始实现把所有记录处理完再一次性写入，中断后已处理的结果全部丢失：

```python
# ❌ 危险：中断后内存里的结果全丢
results = process_all(items)
write_all(results)
```

02 的变体：并发判图，结果写进内存 `imageid2image_info`，等全判完再"贴回"记录写盘。
判了 100 张图中断，100 张全丢。

### 修复

```python
# ✅ 安全：每条处理完立即写入
with open(output, "a") as f:
    for item in items:
        result = process(item)
        f.write(json.dumps(result) + "\n")
        f.flush()  # 立即刷盘

# ✅ 并发版本
with open(output, "a") as f:
    with ThreadPoolExecutor() as pool:
        futures = {pool.submit(process, item): item for item in items}
        for fut in as_completed(futures):
            result = fut.result()
            with lock:
                f.write(json.dumps(result) + "\n")
                f.flush()
```

02 的修复：构建 `image_to_records` 映射，判完一张图立即写入使用该图的所有记录。

### flush 的开销可以忽略

实测 10000 条记录：不 flush ~2 秒，每条 flush ~3 秒（+1 秒）。
但 VLM 调用 10000 条需要 ~14 小时，flush 开销占比 0.002%。

---

## 教训2：写入顺序——交集必须先 "w" 写，筛掉的再 "a" 追加

正确顺序（已在 `ARCHITECTURE_PRINCIPLES.md` 的"写入顺序规则"节记录）：

```
1. write_jsonl_file(out_path, has_complete_results, mode="w")   # 覆盖写
2. write_jsonl_file(out_path, filtered_out_records, mode="a")   # 追加
3. open(out_path, "a") as fout: ...                             # 差集追加
```

先追加 filtered_out 再 "w" 写交集，filtered_out 会被覆盖丢失。01/02 曾经存在这个 bug。

---

## 教训3：禁词表拦不住语义问题

试过禁词表（`restore` / `original` / `back to`）来拦截反向指令里的废话：

| 句子 | 禁词表 | 实际 |
|------|--------|------|
| `turn his head back to face the camera` | 拦下 | 标准的 head_pose 编辑，**误伤** |
| `bring back her natural look` | 放行 | 彻头彻尾的废指令，**漏网** |

误伤比漏网更糟——那个词本来就没错，模型改不掉，只会空转重试直到耗光。
措辞干不干净是语义问题，只能让模型读一遍，这就是 05 存在的理由。

---

## 教训4：校验器要克制，能自己算的不要问

05 曾经要求模型回包含 `changed` 字段、且要求 `clear=false` 的点在 issues 里再写一遍。
结果模型顶不住，连着几轮回散文不回 JSON，重试烧到 4/5。

- `changed` 是 Python 比一下字符串就能算的，不要问模型
- 同一个发现不要让模型写两遍

同样，04 的 `changed` 也由 Python 填，不问模型。
02 的 `aesthetic_score` 收 `7` / `7.0` / `"7"` 三种写法，能归一化的不打回重试。

---

## 教训5：指令进 prompt 会让模型倾向于说 yes

02 原来必须把指令摆进 prompt（不知道要编哪儿就没法判区域大小），配了两道防线。
区域检查挪去 03 之后，02 的 prompt 里连指令都没有了，这个污染源从根上消失。

教训：模型看见指令说"把雀斑去掉"，哪怕是张远景风景照也会默认图里有雀斑。
03 仍然带着指令读图，所以 prompt 里明写"Never assume something is present because the instruction mentions it"。
