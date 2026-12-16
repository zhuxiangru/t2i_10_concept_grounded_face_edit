# 用户明确要求的工作约束

- 用户说“写临时代码”时，只允许新增独立的临时脚本。可以调用现有功能和脚本，但不允许为了临时任务修改现有成熟脚本、主流程或公共模块，也不允许让主流程依赖临时脚本。
- 临时脚本必须随时可以删除；用户完成结果修改后会删除它们，删除不得影响原有流水线。
- 用户特别强调：“迁移、补写和错误分支改动”都必须且只能在临时脚本里处理，不允许改主过程脚本。不得为此改动主过程或公共模块的错误处理、加入重算/修补分支，或将这些逻辑从备份版本带入新主流程版本。
- 修改成熟代码必须有针对该修改的明确授权，不能从临时任务推导授权。
- 当前 07/04 输出是权威结果。不得用 07/03 的结果覆盖、合并改写或使已有 07/04 结果失效；不得擅自重算或改写现有输出。
- 用户要求对比、分析时先只读检查；不要将分析请求自动扩大为回滚、重跑或数据恢复。
- 正式逻辑修复与一次性数据迁移不同。用户已明确授权：07/04 对已有完整逐题评分调用 v10，按当前阈值重新 select，更新 best/best_qualified/selected 和对应状态；原始评分保持不变。同 UID 优先使用已有 04 历史，没有 04 历史才使用 03 输入。该正常选择流程不属于禁止的临时补写，不得混淆。

- 图片模型必须原样收到原始 instruction，包括空白和换行。用户编写并明确授权的“验证失败后追加重试提示”必须保留，不属于禁止的提示词增强。不允许任务匹配、追加保留约束或模型预处理改写；不要保存 generation_prompt/profile/version。

- 待办（用户要求先记录、暂不执行）：删除 generation_prompt、generation_prompt_profile、generation_prompt_version 三个结果字段；target_image_info.candidates 只保留 image_id、image_path、generation_model。先继续审阅结果字段树，不修改代码或结果文件。Context IR 官方预处理和验证失败重试均为用户授权功能，必须保留；此前禁止所有模型预处理的描述不适用于 Context IR。

- 用户已明确授权并实施：07当前评估器和04输出不保存 select_edited_image_info 下的 best_tgt_index、best_tgt_path、selection_version；v10内部接口及历史结果文件未修改。tgt_paths 待定，暂时保留。

- 用户授权删除07输出 select_edited_image_info.results[] 中的 candidate_model_config、gpt-6-sol-verified、recheck_image_path、recheck_config、recheck_interactions；保留逐题results及评分。历史文件不直接改写。rating和answer_review仍在审阅，尚未授权删除。

- 用户最新明确的字段精简范围：target_image_info.candidates 只保留 image_id、image_path、generation_model，以及删除 generation_prompt、generation_prompt_profile、generation_prompt_version，均仅针对07/03、07/04的结果结构。本轮不修改07/01、07/02的字段、输出或其生成逻辑；这些阶段待后续单独review后再处理。不能为此次字段精简修改共享候选生成器而影响07/02。当前代码编辑仍限 candidate_evaluator_new.py、04_loop_generate_until_pass_new.py；本条记录不授权修改其他主过程文件。

- 04字段精简验收标准（用户明确）：永久保留 outputs/omniedit04_validation_20261210T153631Z/backup/04_loop_generate_until_pass/ 权威备份，不覆盖、不清理。每次运行新数据集前，先独立备份该数据集现有输出及恢复所需文件，确认备份内容一致后才运行。
- 验收必须全量按UID、候选图片路径核对，不能只比较行数或抽样：保留字段完整，图片路径、逐题问题/回答/分数、review、每图实际模型配置及best/best_qualified/selected不遗漏。允许的差异只限已明确授权的字段删除、结构归并和当前阈值下派生结果重算；重算变化必须单独报告、核对，不能静默视为一致。
- 07/01、07/02生成的根字段完整保留，逐字段与备份核对；不得为04精简递归删除或修改上游根字段（包括上游已有的interactions及生成元数据）。用户关于各阶段interactions不持久化的最终规则，需在该阶段单独review/授权修改时实施，不能在04清洗上游记录。若当前_new违反此项，应先修正后验证。
- 新输出与备份的一致指保留的信息一致；已授权删除的字段必须确实不再出现在04负责的结构中。所有非预期差异查清前，不宣称代码验证通过。验证使用独立可删除临时脚本，不将一次性对比/迁移逻辑加入主流程。
