# sampling_and_filter

图像编辑质量判定（rubric-based verifier）。给定「源图 A + 编辑指令 + 编辑图 A'」，
判断 A' 是不是照指令做出来的、身份保没保住、有没有多改不该改的地方。

当前版本是 **`rubric_learning_v6`**，对外接口是
`rubric_learning_v6.orchestrator.judge_one.judge_one()`。

> 目录名里的 "sampling" 是历史遗留 —— 采样/造图那套已于 2026-08-26 搬去
> `data/image_pool_sampling/`，这里现在只做 filtering。

## 对外接口

```python
from rubric_learning_v6.orchestrator.judge_one import judge_one

res = judge_one(uid=..., op=..., instruction=...,
                src_path=..., tgt_path=...,
                task_context="precision_edit", verbose=False)

score = (res.get("aggregated") or {}).get("min_score")   # None = 没评分，不是不合格
```

判一条记录走 Phase A→D（检测 → 分区判定 → 仲裁 → 汇总），给每个决策点打 0~10 分，
`aggregated.min_score` 取最低那个。惯例 `>= 7` 算严格通过，`>= 5` 连 border-pass 一起收。

### min_score is None 不等于不合格

原则是「信息不完整时绝不打分」：只要有**一个** ROI 出错，整个 case 就
`verdict="errored"`、`min_score=None`。这是**判定报错**，不是图不合格 —— 调用方
必须分开处理，否则会把端点抖动当成图有问题。

实测 `reverified_pass_v6.jsonl` 7,291 条里有 4,763 条（65%）是
`Phase A failed: All Detector runs failed`，全是端点挂了。

`res["error"]` 非空是另一个入口（整体崩了），同样是报错不是失败。

### 函数为什么叫 judge_one

判**一条**记录，跟批量版区分。原名 `judge_uid` 有歧义（像是「给 uid 打分」，
实际打分的是 `src_path` / `tgt_path` 那两张图），2026-08-26 改名，
**只改了 v6**，v5 和所有 snapshots 保持原样。

## 目录

| 目录 | 大小 | 说明 |
|---|---|---|
| `rubric_learning_v6/` | 1.7G | **当前版本**，见下 |
| `rubric_learning_v5/` | 1.5G | 上一版，冻结不改 |
| `rubric_learning/` | 134M | 更早的版本 |
| `rubric_learning_archive/` | 66M | 归档 |
| `rubric_baselines/` | 180K | EditReward / EditScore 对照基线的起服务脚本 |
| `run_*_chain.sh` | — | 串行跑整条 pipeline 的速度测试（共用一个 key，不能并发） |

### rubric_learning_v6/ 里面

```
orchestrator/judge_one.py     单条记录 Phase A→D 编排（对外接口）
validators/                   各决策点的判定器
tools/                        llm_client、mpf_router 等
gt_registry/                  ground truth 注册表
sop/                          判定标准文档
rounds/                       每轮迭代的 handoff / checklist（历史记录）
snapshots/                    历次版本快照，各自带完整副本，不随主干改
tests/  scripts/
optimization_trail.md         优化过程流水账（历史记录）
```

**`snapshots/` 和 `rounds/` 是历史记录，不要跟着主干一起改。** 快照各自带
`judge_uid.py` 副本且 import 的是 `rubric_learning_v5.*`，跟主干完全解耦。

## 谁在用

`src/dataset_collection/C_image_processing/07_generate_tgt_image/src/select_target.py`
—— 07 给每条记录挑 A' 时，候选阶梯的每一档都要过 `judge_one`，头一个判过的赢。

它靠 `sys.path.insert` 把本目录加进去再 import，路径写在
`select_target.py` 的 `DEFAULT_JUDGE_ROOT`，改本目录位置要同步改那里。

## API key

从环境变量读，不写在文件里：

```bash
export GPT_54_API_KEY=sk-...      # gpt-5.4 那组，judge 用
```

和图像生成那组（`GPT_IMAGE_API_KEY`）**不通用**，用错会拿到 HTTP 503「无可用渠道」。
