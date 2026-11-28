# ImgEdit 统一处理入口

在当前阶段目录运行 `bash scripts/run_imgedit.sh help`。单轮和多轮共用入口，
不再使用 `run_imgedit_multiturn.sh` 或 `/tmp/imgedit_multiturn_20261027/` 脚本。
Python 沿用原有实现；新增辅助 Python 在 src，新增 Bash 入口在 scripts。

从原始数据重建时按 A/01 → A/02 → B/03 → B/04 顺序，各阶段执行
`bash scripts/run_imgedit.sh run`。A/01 是抽样字段检查，不是全量语义筛选。
A/02 一次读取全部 parquet，使用原 ImgEdit parser，排除两个 reference 子集；
多轮整段保留 instructions 数组，不展开或丢弃上下文轮次。
A/02、B/03 的 run 会重建对应阶段 ImgEdit 输出；不要为恢复 B/04 而重跑前两步。

plan/status/verify/checkpoint 是辅助操作，不是新增处理阶段；日常正式执行用 run。
这批已完成，不需要为了整理入口重跑。

B/04 先用 `bash scripts/run_imgedit.sh plan` 查看输入；run 使用原缓存和断点，
默认每批 20 条完整对话、并发 40，不传 temperature/top_p。
可用 `BATCH_SIZE=25 CONCURRENCY=40 bash scripts/run_imgedit.sh run` 调整。
`status` 对账，`verify` 逐条核验，`checkpoint` 在标注停止后离线回写已有标签。
status/verify 不调用 API；checkpoint 缺标注保留 missing 标记，非零退出表示仍未齐全。
新报告为 B/04 outputs/imgedit/ab_coverage.json 和 verification.json；
日期命名的历史报告保留，历史校验材料在 B/04 docs/imgedit_run_20261027/。

全部命令前台运行；不要用旧 run_online.sh / run_main.sh 操作备忘启动 ImgEdit。
本次仅整理入口和辅助代码，不重跑解析/筛选、不修改数据结果、不触碰图片下载。
