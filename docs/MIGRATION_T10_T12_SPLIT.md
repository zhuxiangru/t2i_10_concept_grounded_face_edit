# t2i_10 ↔ t2i_12 切割迁移清单

**目标**：彻底分离 t2i_10（human-centric 数据集）和 t2i_12（KRiC benchmark），各自归档完整。

**执行时间**：待用户确认后

---

## 迁移概览

| 来源 | 目标 | 内容 |
|---|---|---|
| 本地 t2i_10 | 本地 t2i_12 | 15 篇 docs + 完整 motivation_baselines + code/src 部分脚本 |
| dell `/data1/zxr/experiments/knowledge_density/` | 本地 t2i_12 | knowledge_density 打分工具 |
| 本地 t2i_10 `filter_user_text_experiments/` | 本地 t2i_12 | prompts.py 里的 knowledge density prompt |

---

## 第一部分：本地 t2i_10 → 本地 t2i_12

### 1. docs/ 迁移（15 篇文档）

```bash
# 源路径：t2i_10_concept_grounded_face_edit/docs/
# 目标：t2i_12_kric_bench/docs/

移动清单：
✅ KNOWLEDGE_RICH_CONCEPT_DISCOVERY.md         → docs/
✅ KNOWLEDGE_RICH_MAKEUP.md                     → docs/
✅ CULTURAL_MAKEUP_ANALYSIS_STATUS.md           → docs/
✅ CONCEPT_ONTOLOGY_v0.1.md                     → docs/
✅ DATA_COLLECTION_DOMAINS.md                   → docs/
✅ EVAL_RUBRIC.md                               → docs/（已存在，需合并或覆盖）
✅ PAPER_PROPOSAL_FINAL.md                      → docs/
✅ PAPER_§1_INTRODUCTION_V0.md                  → docs/
✅ BASELINE_STUDY_PLAN.md                       → docs/
✅ NOVELTY_CHECK_ROUND3.md                      → docs/
✅ OPD_RELATED_WORK_INVENTORY.md                → docs/
✅ QUALITATIVE_TEST_LOG.md                      → docs/
✅ ICLR_REFRAME_DRAFT.md                        → docs/archive/
✅ ICLR_REFRAME_V2_POSITIONING.md               → docs/archive/
✅ ICLR_REFRAME_V3_POSITIONING.md               → docs/archive/
✅ RESEARCH_REVIEW_20260428.md                  → docs/
✅ TODO.md                                      → docs/

保留在 t2i_10：
❌ DATA_POLICY.md                               (通用数据政策)
❌ EDIT_MODE_TASKS.md                           (t2i_10 任务定义)
❌ GEMINI_METHOD_BRAINSTORM.md                  (t2i_10 方法探索)
❌ GEMINI_METHOD_BRAINSTORM_V2.md
❌ IDEA_REPORT.md                               (t2i_10 idea)
❌ TASK_DEFINITION.md                           (已在 t2i_12，但 t2i_10 版本保留)
```

### 2. code/src/ 迁移（8 个脚本 + 2 个目录）

```bash
# 源路径：t2i_10_concept_grounded_face_edit/code/src/
# 目标：t2i_12_kric_bench/tools/ 或 experiments/

移动清单：

✅ knowledge_density_prompt.py                  → tools/knowledge_density/
✅ score_knowledge_density.py                   → tools/knowledge_density/
✅ run_score_knowledge_density.sh               → tools/knowledge_density/
✅ unify_datasets.py                            → tools/knowledge_density/（早期 unify 脚本）

✅ generate_analysis_sheets.py                  → tools/visualization/
✅ prepare_label_worklist.py                    → tools/labeling/
✅ prepare_llm_prompts.py                       → tools/labeling/（需检查内容确认）

✅ run_baseline_test.py                         → experiments/baseline/
✅ analyze_results.py                           → experiments/analysis/（需检查内容确认）
✅ collect_scores.py                            → experiments/analysis/（需检查内容确认）

✅ prompt_templates/                            → tools/prompts/（整个目录）
✅ api_clients/                                 → tools/api_clients/（整个目录）

保留在 t2i_10：
❌ __init__.py
❌ __pycache__/
```

### 3. motivation_baselines_experiments/ 迁移（整个文件夹）

```bash
# 源路径：t2i_10_concept_grounded_face_edit/motivation_baselines_experiments/
# 目标：t2i_12_kric_bench/early_experiments/

移动操作：
✅ 整个文件夹 motivation_baselines_experiments/ → t2i_12/early_experiments/

内容：
- configs/
- data/
- results/
- src/
- current_worklist.jsonl               （早期 worklist，和 t2i_12/labels/ 重复但保留）
- labels_batch_101_200.jsonl           （早期 labels，同上）

说明：这是 t2i_12 在 t2i_10 里的"胚胎版本"，整体迁移到 t2i_12 作为历史记录。
```

### 4. filter_user_text_experiments/src/core/prompts.py 处理

```bash
# 源路径：t2i_10_concept_grounded_face_edit/filter_user_text_experiments/src/core/prompts.py
# 目标：提取 knowledge_density prompt 到 t2i_12

操作：
1. 从 prompts.py 里提取 knowledge density 相关的 prompt（SYSTEM_PROMPT）
2. 保存到 t2i_12/tools/knowledge_density/knowledge_density_prompt.py
3. t2i_10 的 prompts.py 保持原样（因为 filter_user_text 项目还在用）

注意：这是"复制"而非"移动"，因为 t2i_10 的 LLM 筛选流程可能还依赖这个 prompt。
```

---

## 第二部分：dell 服务器 → 本地 t2i_12

### 5. dell knowledge_density/ 迁移

```bash
# 源路径：dell /data1/zxr/experiments/knowledge_density/
# 目标：t2i_12_kric_bench/tools/knowledge_density/

从 dell 下载：
scp -r dell@10.176.40.139:/data1/zxr/experiments/knowledge_density/ \
    /Users/zhuxiangru/Documents/workspace/t2i_12_kric_bench/tools/

内容（344 KB）：
✅ knowledge_density_prompt.py
✅ score_knowledge_density.py
✅ llm_client.py
✅ unify_datasets.py
✅ scored_instructions.jsonl              （194 KB 已打分样本）
✅ scored_test.jsonl                      （12 KB 测试集）
✅ score_log.txt
✅ __pycache__/

说明：这是 knowledge_density 的"原始版本"，从 t2i_10 早期分离出来的。
```

---

## 第三部分：合并去重

### 6. knowledge_density 三份合并策略

现在有三份 knowledge_density 代码：

| 位置 | 版本 | 处理 |
|---|---|---|
| dell `knowledge_density/` | 最早版本（5月21-22日） | ✅ 作为基础版本 |
| t2i_10 `code/src/` | 稍新（可能有改动） | ✅ 检查 diff，合并改进 |
| t2i_10 `filter_user_text/prompts.py` | prompt 部分 | ✅ 提取 prompt 定义 |

**合并到 t2i_12 后的结构**：

```
t2i_12_kric_bench/tools/knowledge_density/
├── README.md                           ← 新写：说明这个工具的用途和历史
├── knowledge_density_prompt.py         ← 合并后的 prompt
├── score_knowledge_density.py          ← 合并后的主脚本
├── llm_client.py                       ← API 封装
├── unify_datasets.py                   ← 早期工具（标记为 deprecated）
├── scored_samples/                     ← 新建目录
│   ├── scored_instructions.jsonl      ← 从 dell 来
│   └── scored_test.jsonl              ← 从 dell 来
└── legacy/                             ← 历史版本归档
    ├── from_dell_20260522/
    └── from_t2i10_code_src/
```

---

## 第四部分：t2i_12 最终目录结构

```
t2i_12_kric_bench/
├── README.md                           ← 已存在，可能需更新
├── data/
│   ├── cultural_makeup_concepts.yaml   ← 已存在
│   └── cultural_makeup_tasks.yaml      ← 已存在
├── labels/
│   ├── current_worklist.jsonl          ← 已存在
│   └── labels_batch_101_200.jsonl      ← 已存在
├── contact_sheets/                     ← 已存在
├── planning/                           ← 已存在
│
├── docs/                               ← 扩充 15+ 篇
│   ├── BENCHMARK_v1.0_SCOPE.md         ← 已存在
│   ├── KNOWLEDGE_RICH_CONCEPT_DISCOVERY.md  ← 从 t2i_10 移入
│   ├── KNOWLEDGE_RICH_MAKEUP.md        ← 从 t2i_10 移入
│   ├── CULTURAL_MAKEUP_ANALYSIS_STATUS.md   ← 从 t2i_10 移入
│   ├── ... (其他 12 篇)
│   └── archive/                        ← 新建，放过时草稿
│       ├── ICLR_REFRAME_DRAFT.md
│       ├── ICLR_REFRAME_V2_POSITIONING.md
│       └── ICLR_REFRAME_V3_POSITIONING.md
│
├── tools/                              ← 新建
│   ├── knowledge_density/              ← 核心工具
│   │   ├── README.md
│   │   ├── knowledge_density_prompt.py
│   │   ├── score_knowledge_density.py
│   │   ├── llm_client.py
│   │   ├── unify_datasets.py
│   │   ├── scored_samples/
│   │   └── legacy/
│   ├── labeling/
│   │   ├── prepare_label_worklist.py
│   │   └── prepare_llm_prompts.py
│   ├── visualization/
│   │   └── generate_analysis_sheets.py
│   ├── prompts/                        ← 从 t2i_10 code/src/prompt_templates
│   └── api_clients/                    ← 从 t2i_10 code/src/api_clients
│
├── experiments/                        ← 新建
│   ├── baseline/
│   │   └── run_baseline_test.py
│   └── analysis/
│       ├── analyze_results.py
│       └── collect_scores.py
│
└── early_experiments/                  ← 新建
    └── motivation_baselines_experiments/  ← 从 t2i_10 移入整个文件夹
        ├── configs/
        ├── data/
        ├── results/
        ├── src/
        ├── current_worklist.jsonl
        └── labels_batch_101_200.jsonl
```

---

## 第五部分：t2i_10 清理后的结构

```
t2i_10_concept_grounded_face_edit/
├── README.md                           ← 保留，更新（删除 t2i_12 引用）
├── requirements.txt
│
├── docs/                               ← 缩减到 7 篇
│   ├── DATA_POLICY.md
│   ├── EDIT_MODE_TASKS.md
│   ├── GEMINI_METHOD_BRAINSTORM.md
│   ├── GEMINI_METHOD_BRAINSTORM_V2.md
│   ├── IDEA_REPORT.md
│   └── TASK_DEFINITION.md
│
├── filter_user_text_experiments/       ← 保留
│   ├── src/
│   ├── scripts/
│   ├── data/
│   └── ...
│
├── pico_image_download/                ← 保留
│   ├── src/
│   ├── scripts/
│   ├── docs/
│   │   ├── RUN_VIA_OPENIMAGES.md
│   │   ├── RUN_ON_SERVER.md
│   │   ├── MIGRATE_TO_FEATURIZE.md
│   │   └── ...
│   └── outputs/（本地为空，featurize 有完整版）
│
├── code/                               ← 缩减
│   └── src/
│       ├── __init__.py
│       └── （如果有其他 t2i_10 专属脚本保留）
│
└── skills_what_for/                    ← 保留（如果还需要）
```

---

## 第六部分：执行检查清单

### 迁移前检查

- [ ] 确认 t2i_12_kric_bench/ 目录已存在
- [ ] 备份 t2i_10 当前状态（`tar -czf t2i_10_backup_$(date +%Y%m%d).tar.gz t2i_10_concept_grounded_face_edit/`）
- [ ] 备份 t2i_12 当前状态（同上）

### 迁移后验证

- [ ] t2i_12/docs/ 文档数量：应该从 9 篇增加到 24+ 篇
- [ ] t2i_12/tools/knowledge_density/ 存在且包含 5+ 个文件
- [ ] t2i_12/early_experiments/motivation_baselines_experiments/ 存在
- [ ] t2i_10/docs/ 文档数量：应该从 23 篇减少到 7 篇
- [ ] t2i_10/code/src/ 只剩 __init__.py 和可能的 t2i_10 专属脚本
- [ ] t2i_10/motivation_baselines_experiments/ 已删除

### 清理

- [ ] 删除 t2i_10 里的空目录
- [ ] 更新 t2i_10/README.md，删除所有 t2i_12 / benchmark / knowledge_density 引用
- [ ] 更新 t2i_12/README.md，增加 tools/ 和 early_experiments/ 说明
- [ ] 删除 dell 上的 `/data1/zxr/experiments/knowledge_density/`（已拷到本地 t2i_12）

---

## 第七部分：依赖数据处理

### t2i_12 需要的输入数据

| 数据 | 来源 | 是否需要拷贝到 t2i_12 | 决策 |
|---|---|---|---|
| `unified_instructions.jsonl` (2 GB) | featurize / dell | ❌ 不拷 | 太大，t2i_12 当前不需要全量。以后需要时从 featurize 读 |
| Open Images CSV (609 MB) | featurize / dell | ❌ 不拷 | t2i_12 不下载图片 |
| `hc_keep.jsonl` (45 MB) | featurize | ❌ 不拷 | t2i_12 不用 t2i_10 的筛选结果 |
| `scored_instructions.jsonl` (194 KB) | dell | ✅ 拷 | 已包含在 knowledge_density/ 迁移中 |

**结论**：t2i_12 是自包含的，不依赖 t2i_10 的大数据文件。

---

## 预估影响

| 项目 | 迁移前 | 迁移后 | 变化 |
|---|---|---|---|
| t2i_10 本地体积 | ~15 GB | ~15 GB | 几乎不变（删的都是代码/文档，KB 级） |
| t2i_12 本地体积 | 22 MB | ~25 MB | +3 MB（代码 + 少量数据） |
| t2i_10 文件数 | ~数千 | 减少 ~100 | 清理 docs + code |
| t2i_12 文件数 | ~200 | 增加 ~150 | 获得完整工具链 |

---

## 时间估算

| 步骤 | 预计时间 |
|---|---|
| 1. 本地备份 | 1 分钟 |
| 2. 从 dell 下载 knowledge_density | 1 分钟 |
| 3. 移动 docs 15 篇 | 2 分钟 |
| 4. 移动 code/src 10 个文件 | 2 分钟 |
| 5. 移动 motivation_baselines | 1 分钟 |
| 6. 合并去重 knowledge_density | 5 分钟 |
| 7. 验证 + 清理 | 3 分钟 |
| **总计** | **~15 分钟** |

---

## 风险与回滚

**风险**：
1. 移动文件时误删
2. 路径引用断裂（如果有脚本互相调用）

**回滚方案**：
```bash
# 恢复 t2i_10
rm -rf t2i_10_concept_grounded_face_edit
tar -xzf t2i_10_backup_YYYYMMDD.tar.gz

# 恢复 t2i_12
rm -rf t2i_12_kric_bench
tar -xzf t2i_12_backup_YYYYMMDD.tar.gz
```

---

## 执行命令脚本（待确认后提供）

确认这份清单后，我会写一个完整的 bash 脚本，一键执行所有迁移操作。

---

## 最后确认问题

1. **EVAL_RUBRIC.md 冲突**：t2i_10 和 t2i_12 都有，要覆盖还是合并？
2. **TASK_DEFINITION.md 冲突**：同上
3. **code/src/ 的 prepare_llm_prompts.py / analyze_results.py / collect_scores.py**：需要先检查内容确认属于哪个项目？
4. **dell knowledge_density/ 删除时机**：迁移完立刻删，还是保留一段时间作为云端备份？
5. **filter_user_text_experiments/src/core/prompts.py**：保持"复制"还是也"移动"（可能影响 t2i_10 的 LLM 筛选）？
