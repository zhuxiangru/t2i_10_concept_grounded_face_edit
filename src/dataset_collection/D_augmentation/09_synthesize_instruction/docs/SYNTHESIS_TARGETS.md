# 待重新生成指令的数据清单

日期：2026-08-11
状态：**只做记录，方案以后再定**

本文件只回答一个问题：**哪些数据需要合成/重写指令，它们现在是什么样，已知的坑是什么。**
不涉及怎么做。

---

## 一、源图池（只有图，没有指令）

来自 `02_unified_parser/outputs/unified_source_pool.jsonl` —— 02 自 2026-08-11 起
按 `role` 分流，这份文件里全是 `role="source_pool"` 的记录，**不经过 03 的规则过滤**
（没有指令可筛），直接归本模块。

这三个源都需要：**合成指令**（本模块）+ **生成目标图**（`06_target_image_generation`）。

| 来源 | 条数 | 图 | 已知情况 |
|---|---|---|---|
| **FFHQ** | ≤70,000 | 1024×1024 PNG，7 个 Part × 10,000 | 纯人脸源图池，零元数据（连性别年龄都没有）。要按源图当前状态出指令（表情/发色/年龄这类）就得先有一遍属性标注 |
| **CelebAMask-HQ** | ≤30,000 | 1024×1024 JPEG，6 分片 × 5,000 | 同上。它自带 512×512 语义 mask，但 02 里**没有记录**（当时判断本 pipeline 用不上）；真要做局部编辑时可以回 `celebamaskhq_download/outputs/masks/` 取 |
| **SFHQ-T2I** | 122,726 | 已下载 24GB | 唯一有文本的：自带 `generation_prompt`，里面已含人物属性（年龄/发色/表情/场景）。是文生图池不是编辑对 |

实际条数以 02 重跑后 `wc -l unified_source_pool.jsonl` 为准（FFHQ/CelebAMask 按
下载进度定，见各自 download 目录的 README）。

---

## 二、有指令但用不了的（来自 `03_filter_instruction_rule/outputs/hc_bypass.jsonl`）

这些是编辑对数据源里被 03 判为「没有筛选」的记录 —— 规则判不了，不是判不过。

| 类别 | 预估条数 | 现状 | 需要什么 | 备注 |
|---|---|---|---|---|
| **中文指令** | ~58 万 | 指令是中文 | 翻译或改写成英文 | 主要是 Inter-Edit。中英文混在**同一个 `instruction` 字段**里（`ie_13846` 中文、`ie_13847` 英文），不是双语字段。有真实源图 + 目标图 + bbox + mask，翻译比从零合成便宜得多 |
| **无输入图的 turn 记录** | ~56 万 | `src_image_ref=None` | 先补源图，才谈得上指令 | Phase 2 对 multi-turn Turn 1+ 的既定策略（`02_unified_parser/docs/DESIGN_DECISIONS.md`：不拿模型输出当训练 source）。指令是好的，缺的是图 |

条数是分层抽样投影值，以 03 重跑后 `hc_stats.json` 的 `bypass_by_reason` 为准。

---

## 三、备查事实

### taxonomy 自造缺口

`docs/TAXONOMY_v1.md` 标注这两批「现数据无，靠自造」：

- **makeup 三级类**：lipstick / eyeshadow / blush / eyeliner / mascara / foundation /
  contour / highlighter / brow / full_face / cultural_makeup / other_makeup
- **skin 二级类**：smooth / whiten / acne_spot / slim_face / wrinkle / complexion / other_skin

具体缺多少，要等 03 全量跑完、04 打完 taxonomy 标签后才能定量。现在写数字都是猜的。

原先指望 SEED 补 makeup（taxonomy 文档里说它是 makeup 主要来源），但 SEED 已于
2026-08-11 从 pipeline 移除，所以 makeup 这一块**全部要靠自造**。

### 已移除的三个人脸数据集（2026-08-11）

SEED-20K / FFHQ-Makeup / FFE-Bench 已从 02 完全删除（配置、parser、reader），
磁盘上 14GB 原始数据保留在 `data/source_image_download/` 下。
理由见 `02_unified_parser/configs/sources_config.py` 末尾。

其中一条值得记下来，因为它是本模块的**反面教材**：FFHQ-Makeup 有 18,370 × 5 张真
GT 妆容图，但 `makeup_01~05` **没有任何风格标注**（下载目录只有图，无 json/csv）——
不看图就写不出「第 3 张是什么妆」，模板只能出泛化指令，而泛化指令套 5 张不同目标图
会造成一对多歧义。**有目标图 ≠ 能写出指令**，这是当初决定放弃它、改走「自有源图 +
自己合成指令 + 自己生成目标图」路线的直接原因。
