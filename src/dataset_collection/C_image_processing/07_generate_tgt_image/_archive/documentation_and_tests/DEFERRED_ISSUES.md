# 07_generate_tgt_image 待定问题清单

2026-09-06 校验 02/03/run.sh 时发现、但**本轮未修**的问题。行号对应当时的版本，
改过代码后需重新定位。已修的是 A1/A2/A3/A4/A5/A6/B1/B2/B7/C1。


2026-10-20 更新：01/02/03 已统一到 `src/candidate_pipeline.py`，03 也使用 v10。
以下为历史记录；A9（零轮次）、B5（候选夹带旧 judge）、C2（丢失初始选择证据）、
C3（错误结果误判完成）已在统一实现中处理。03 保存 initial_selection、每轮评估和重试历史，
生成/评估错误会重试当前轮；当前行为与运行方法以 README 为准。

---

## A7 — `run.sh` 用了本机没有的 `jq`，候选图数永远显示 0

`scripts/run.sh` 汇总段：

```bash
$(jq -r '[.target_image_info.candidates // []] | flatten | length' "${output_01_file}" 2>/dev/null | awk '{s+=$1}END{print s+0}')
```

`command -v jq` 为空（bash login shell 里同样没有）。`2>/dev/null` 把
"command not found" 吞掉，awk 收到空输入输出 `0` → 永远打印「候选图数: 0 张」。

jq 表达式本身对 01 的 dict 形状是对的，问题纯粹是 jq 不存在。

**建议**：换成 `python3 -c` 一行统计，或用不依赖 jq 的 `grep -o '"image_id"' | wc -l`。

---

## A8 — `grep -c ... || echo 0` 会打出两个数

`run.sh` 汇总段的「已选中」「loop 成功」两行。`grep -c` 零匹配时退出码为 1，
于是 `||` 分支**也**执行，两个输出都进命令替换。实测：

```
count=[0
0]
```

显示成「已选中: 0 0 条」。

**建议**：`$(grep -c ... || true)`，或统一用 awk 计数。

---

## A9 — 03 在 `--max_rounds <= 0` 时 NameError

`best_score` 只在 for 循环体内赋值；`max_rounds=0` 时循环不执行，
后面 `best_score or 0` 直接 NameError。`--max_rounds` 是外部可传的整数。

**建议**：循环前 `best_score = None`。

---

## B3 — 02/03 缺「输入输出条数」自检日志

01 在 main 末尾有：

```
总计写出 %d 条：交集 %d + 筛掉 %d + 差集 %d
输入输出数目匹配 / 输入输出数目不匹配！！！
```

02/03 没有。「不删记录」这条约定 02/03 实际上是做到了的（筛掉的原样 append，
差集不论成功失败都写），但没有这道自检，一旦哪天漏了发现不了。

**建议**：照 01 补上。

---

## B5 — 03 把 `judge` 塞进候选图 dict，污染 01 定的候选形状

01 的候选元素只有 `{image_id, image_path}`。03 在判定后 `cand["judge"] = judge_result`，
又把这些 dict 存回 `target_image_info`。于是 03 跑过的记录，候选元素多了 `judge`
字段，和 01 产出的记录形状不同 —— 下游要么两种都认，要么踩坑。

另外同一份判定信息有两个落点：02 存在 `select_edited_image_info.judged_candidates`，
03 存在 `target_image_info` 里。

**建议**：候选列表保持 `{image_id, image_path}` 纯净，判定结果统一只进
`select_edited_image_info.judged_candidates`。

---

## B6 — `output_image_dir` 比盘上现有池子多一层（已确认为有意偏离）

`run.sh` 里 `${sub}` 是 `pico/sft`，拼出
`generated_image_pool/pico-banana-400k/pico/sft/attempts/...`；
盘上已有的是 `pico-banana-400k/sft/attempts/generator/gpt-image-2/round0`
（无 `pico/` 这一层，因为 `old_run.sh` 的 `all_subsets=(sft preference multi-turn)`
是裸子集名）。

盘上旧图存量：sft 12325 张、preference 1762 张、multi-turn 9101 张。

**已决定**：07 废除旧版目录，新布局不复用旧图，此项不改。若哪天要复用，
把图片路径里的 `${sub}` 降成 `${sub#*/}`。

---

## C2 — 03 覆写 `select_edited_image_info`，02 那轮的判定被丢掉

03 accepted / exhausted 两条路径都直接覆盖 02 写的 `select_edited_image_info`，
02 那一轮的 `judged_candidates` 被替换。

**待定**：要不要保留 02 的原始判定（如挪到
`loop_edited_image_info.initial_select`）？这影响事后能否复盘「loop 到底有没有帮上忙」。

---

## C3 — 02 的 `has_complete_field` 会把 error 状态固化

`has_complete_field` 只查 `status` + `judged_candidates` 存在，所以
`status="error"` / `"all_judge_failed"`（judge 端点挂那种**可重试**的失败）
一旦写进输出文件，续跑时会被当成「已完整」，永远不再重试。

本轮不改的理由：02 的输出目录当时还是空的，没有坏数据要自愈。

**待定**：要不要把 `error` / `all_judge_failed` 排除出「完整」判据？
注意 `no_src` / 缺字段那种是真终态，不该重试。

---

## A10 — 另外三个文件也踩了 generate_targets 的同一个 ImportError

03 已经不 import `generate_targets` 了，但这几个还在，`from .generate_targets import
(DEFAULT_API_KEY, DEFAULT_BASE_URL, DEFAULT_MODEL, DEFAULT_TIMEOUT, ...)`
—— `generate_targets.py` 里只有 `DEFAULT_MODEL`，所以它们一 import 就崩：

- `_archive/simple_generate/src/simple_generate.py:39`
- `src/old_02_generate_and_select_best.py:46`
- `src/old_02_select_target.py:74`
- 加上 `src/.ipynb_checkpoints/` 下几份同样的副本

都不在 `scripts/run.sh` 的调用链上，所以本轮没动。

**已归档**：`simple_generate.py`、`run_sample_for_rubric.sh` 及两份配套文档已原样移至 `_archive/simple_generate/`，不再作为当前运行入口。

---

## 附：历史目录清理记录（old 文件已迁入 08）

「07 废除旧版目录」我理解为**声明旧布局作废、代码不再兼容**，
没有删除任何文件。以下仍在盘上，需要你确认后才动：

- `outputs/old_pico-banana-400k/`（`512_5_5/6/selected_images.jsonl` 那套 +
  `pipeline_state/`、`.bak_before_*` 备份）
- `../08_generate_reverse_instruction/_archive/legacy_07/src/old_01_reuse_existing_targets.py`、`../08_generate_reverse_instruction/_archive/legacy_07/src/old_02_generate_and_select_best.py`、
  `../08_generate_reverse_instruction/_archive/legacy_07/src/old_02_select_target.py`、`../08_generate_reverse_instruction/src/old_03_verify_on_target.py`
- `../08_generate_reverse_instruction/_archive/legacy_07/scripts/old_run.sh`
- `src/.ipynb_checkpoints/`（一堆过期副本）
- `src/generate_targets.py`（03 已经不用它了，只剩 A10 里那几个文件在引它）
- `../08_generate_reverse_instruction/_archive/legacy_07/docs/CHANGES.md`、`../08_generate_reverse_instruction/_archive/legacy_07/docs/VALIDATION_SUMMARY.md`（内容已过期，写的是
  `candidate_edited_image_info`、顶层 `fix_info` 等旧字段名）

2026-10-20 目录整理：old 代码及编辑器副本、old_run.sh、CHANGES.md、VALIDATION_SUMMARY.md 已迁入同级 08。
反向复核与 verify_prompts、预览代码位于 08/src；图片、历史 outputs 和生成客户端仍在 07。


2026-10-21 结构调整：核心职责拆为 candidate_generator.py、candidate_evaluator.py、candidate_pipeline.py 三个文件。
CandidatePipeline.run_one() 显式组织首次生成/评估和补图循环，run_many() 管理批处理并发。
旧 v10 版本标识、结果字段和 checkpoint 格式保持兼容。
