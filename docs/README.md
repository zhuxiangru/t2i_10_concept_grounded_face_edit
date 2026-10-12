# t2i_10_concept_grounded_face_edit

Concept-Grounded Fine-Grained Face Editing — 从抽象概念到结构化视觉属性的 grounding

Target venues: CVPR/ECCV/ICCV (primary), NeurIPS/ICLR (secondary)

## Project Files

| File | Description |
|------|-------------|
| `RESEARCH_REVIEW_20260428.md` | 5轮 GPT-5.4 评审记录 |
| `PAPER_PROPOSAL_FINAL.md` | 最终 proposal（标题、摘要、benchmark、实验计划、14周 timeline、go/no-go、概念层次讨论、venue 分析） |
| `TASK_DEFINITION.md` | 任务形式化定义（输入/输出/约束/scope/成功标准） |
| `CONCEPT_ONTOLOGY_v0.1.md` | 60个候选概念 + 12个 family 层次结构 + concept card 模板 + 属性词表 |
| `EVAL_RUBRIC.md` | 5种标注任务的评判标准和协议 |
| `DATA_POLICY.md` | 数据合规政策 |
| `run_all_model.sh` | BAGEL/Qwen/StepFun baseline 运行命令合集（含远端启动命令、API endpoint、关键环境变量） |
| `run_cultural_makeup.sh` | 知识密集型历史/文化妆容 smoke test launcher |
| `EDIT_MODE_TASKS.md` | 当前 edit-mode smoke/coverage 任务设计、launcher 用法、断点续跑规则 |
| `DATA_COLLECTION_DOMAINS.md` | 不同垂直领域的数据收集难度、风险和推荐路线 |
| `KNOWLEDGE_RICH_MAKEUP.md` | 知识密集型历史/文化妆容编辑的新定位、创新性判断和测试指令草案 |
| `KNOWLEDGE_RICH_CONCEPT_DISCOVERY.md` | 如何挖掘有趣的知识密集型妆容概念、候选池和筛选模板 |
| `GEMINI_METHOD_BRAINSTORM.md` | Gemini 关于多轮编辑、轨迹蒸馏、空间/身份约束的建议与取舍 |
| `VERIFIER_VS_BASELINES_COMPARISON.md` | verifier 与 naive judge 等 baseline 的对比文档（2026-08-21 登记） |
| `../src/verifier_skill_refinement/sampling_and_filter/rubric_learning_v6/RUBRIC_V6_PIPELINE_ARCHITECTURE_SUMMARY_20260821.md` | v6 verifier pipeline 架构小结：8 阶段模块拆解、DP 关注角度表、分数段含义表、架构图 prompt |

## Timeline

14 weeks, 2×H200. Key gates at Week 4/6/8. See `PAPER_PROPOSAL_FINAL.md` for details.

## Review Thread

Codex MCP thread ID: `019dd009-4ee0-7411-8432-2d5488fdc43e`

## Current Launcher

Use `run_all_model.sh` for current edit-mode experiments:

```bash
bash run_all_model.sh
```

Edit the `TASKS`, `MODELS`, and `PROMPT_TYPES` lists at the top of `run_all_model.sh` to choose what to run. The task protocol is defined in `data/edit_mode_tasks.yaml` and documented in `EDIT_MODE_TASKS.md`.

If using `llm_expanded`, first prepare fixed offline prompts with `bash prepare_llm_prompts.sh`; baseline runs do not call the LLM online.

Prompt builders are sent as-is: runtime does not wrap `raw`, `expanded`, or `structured` with extra edit-mode text. Edit-mode metadata is recorded separately in `progress.csv`.
