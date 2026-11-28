# encoding=utf-8
"""数据源配置：14 个数据源的路径、格式、Parser key。

**这份清单是 01 和 02 共用的唯一来源** —— 01_inspect_sources 直接 import 它。
新增数据源只需在这里加一行 + 在 registry 注册一个 parser，两个阶段都会跟上。

**更新 (2026-08-11)**: SEED / FFHQ-Makeup / FFE-Bench 三个人脸数据集已移除，
新增 FFHQ / CelebAMask-HQ 两个源图池。理由见文件末尾。

原始数据都在项目根目录的 data/ 下：
  - data/source_instruction_download/original_instructions/  指令元数据
  - data/source_image_download/                              下载的图片

路径相对于 dataset_root = 项目根目录下的 data/
（由 run_parser.py / run_inspect_all.py 的 find_dataset_root() 向上搜出来，不写死层数）

字段说明：
  key      : Parser 注册名（见 src/parsers/registry.py）
  name     : 人类可读名称（与 Phase 1 报告命名一致，便于对照）
  subset   : 统一 schema 的 source_subset；None 表示由 Parser 动态推导
  path     : 数据路径（相对 dataset_root）
  fmt      : 读取格式（见 src/readers.py 的 READERS）
  enabled  : 是否参与批量解析
  options  : 传给 Parser 的自定义参数，例如 {"emit": "both"}
             emit 仅对多轮数据源有效："both"（默认）| "sequence" | "turn"
"""

# 简化路径：GPT-Image-Edit 和 Pico-Banana 的指令元数据
# 原 data/source_dataset/ 已改名为 data/source_instruction_download/original_instructions/
INSTRUCTION_DIR = "source_instruction_download/original_instructions"
GIE_JSON_DIR = "{0}/UCSC-VLAA_GPT-Image-Edit-1.5M_gpt-image-edit-training/training_json".format(INSTRUCTION_DIR)
PICO_DIR = "{0}/apple_pico-banana-text".format(INSTRUCTION_DIR)

# 下载的图片数据在 source_image_download/
DOWNLOAD_DIR = "source_image_download"


SOURCES = [
    # ==================== Single-Turn: GPT-Image-Edit (6 个子集) ====================
    # 6 个子集结构完全相同（conversations + image），共用 GIEParser
    {
        "key": "gie",
        "name": "GPT-Image-Edit / HQ-Edit / Edit",
        "subset": "hqedit/edit",
        "path": "{0}/hqedit_gpt_edit.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },
    {
        "key": "gie",
        "name": "GPT-Image-Edit / HQ-Edit / Generate",
        "subset": "hqedit/generate",  # 名字含 generate -> task_type=generation
        "path": "{0}/hqedit_gpt_generate.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },
    {
        "key": "gie",
        "name": "GPT-Image-Edit / OmniEdit / Original",
        "subset": "omniedit/original",
        "path": "{0}/omniedit_gpt.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },
    {
        "key": "gie",
        "name": "GPT-Image-Edit / OmniEdit / Rewrite",
        "subset": "omniedit/rewrite",
        "path": "{0}/omniedit_gpt_rewrite.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },
    {
        "key": "gie",
        "name": "GPT-Image-Edit / OmniEdit / Complex",
        "subset": "omniedit/complex",
        "path": "{0}/complexedit_gpt.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },
    {
        "key": "gie",
        "name": "GPT-Image-Edit / UltraEdit",
        "subset": "ultraedit",
        "path": "{0}/ultraedit_gpt.json".format(GIE_JSON_DIR),
        "fmt": "json",
        "enabled": True,
    },

    # ==================== Single-Turn: Pico-Banana ====================
    {
        "key": "pico_sft",
        "name": "Pico-Banana / SFT",
        "subset": "pico/sft",
        "path": "{0}/sft.jsonl".format(PICO_DIR),
        "fmt": "jsonl",
        "enabled": True,
    },
    {
        "key": "pico_preference",
        "name": "Pico-Banana / Preference",
        "subset": "pico/preference",
        "path": "{0}/preference.jsonl".format(PICO_DIR),
        "fmt": "jsonl",
        "enabled": True,
    },

    # ==================== Multi-Turn Sequential ====================
    {
        "key": "pico_multiturn",
        "name": "Pico-Banana / Multi-Turn",
        "subset": "pico/multi-turn",
        "path": "{0}/multi-turn.jsonl".format(PICO_DIR),
        "fmt": "jsonl",
        "enabled": True,
        "options": {"emit": "both"},  # 同时输出序列级 + Turn 级
    },
    # Inter-Edit：文档标注为链式，但实测 source_id 与 sample_id 一一对应
    # （3000 样本 / 3000 唯一 source_id），因此按 single 解析
    {
        "key": "interedit",
        "name": "Inter-Edit / Train",
        "subset": None,  # 动态：interedit/add, interedit/remove, ...
        "path": "{0}/interedit_download/data/metadata".format(DOWNLOAD_DIR),
        "fmt": "jsonl_dir",
        "enabled": True,
    },

    # ==================== 其他 ====================
    # ImgEdit (Parquet 目录，包含 37 个 parquet 文件)
    # 动态 subset：imgedit/action, imgedit/add, imgedit/remove, ...
    {
        "key": "imgedit",
        "name": "ImgEdit / All Parquets",
        "subset": None,  # 动态：imgedit/action, imgedit/add, ...
        "path": "{0}/imgedit_download/data/parquet".format(DOWNLOAD_DIR),
        "fmt": "parquet_dir",
        "enabled": True,
        "options": {"emit": "sequence"},  # 多轮保留整段 instructions，不展开 Turn
    },
    {
        "key": "sfhq",
        "name": "SFHQ-T2I",
        "subset": None,  # 动态：sfhq/DALLE3, sfhq/Midjourney, ...
        "path": "{0}/sfhq_t2i_download/outputs/SFHQ_T2I_dataset.csv".format(DOWNLOAD_DIR),
        "fmt": "csv",
        "enabled": True,
    },

    # ==================== 人脸源图池 (2026-08-11 新增) ====================
    # 只有图，没有指令、没有编辑对。替代上面三个被剔除的人脸数据集。
    # instructions 由 08_instruction_synthesis 合成，target 由 06 生成。
    {
        "key": "ffhq",
        "name": "FFHQ / Source Pool",
        "subset": "ffhq/source-pool",
        "path": "{0}/ffhq_download/outputs".format(DOWNLOAD_DIR),
        "fmt": "image_dir",
        "enabled": True,
    },
    {
        "key": "celebamaskhq",
        "name": "CelebAMask-HQ / Source Pool",
        "subset": "celebamask-hq/source-pool",
        # 只取 images/，自带的语义 mask 本 pipeline 用不上
        "path": "{0}/celebamaskhq_download/outputs/images".format(DOWNLOAD_DIR),
        "fmt": "image_dir",
        "enabled": True,
    },
]


# ============================================================================
# 已剔除的数据源 (2026-08-11)
# ============================================================================
#
# SEED-20K / FFHQ-Makeup / FFE-Bench 三个人脸数据集已从本模块完全移除：
# 配置条目、parser（seed_parser / ffhq_parser / ffe_bench_parser）、
# reader（seed_dir / ffhq_makeup_dir）都已删除。
# **磁盘上的原始数据保留**（14GB，SEED 走 Google Drive 重下很麻烦）。
#
# 决策：这三个数据集的价值在于「编辑后的图像」，但人脸这条线的指令和目标图都要
# 重新合成，用不上它们自带的编辑结果。人脸源图改用原始 FFHQ + CelebAMask-HQ。
#
#   SEED-20K
#     没有编辑前的原图 —— 源图是 FFHQ/CelebAMask-HQ，SEED 只发布自己产出的编辑
#     结果（案例目录里图片数恒等于步骤数，累积命名，没有第 0 张），且 config.jsonl
#     里没有回指原图 id 的字段。既然要重新合成，直接用原始 FFHQ/CelebAMask-HQ 更干净。
#
#   FFHQ-Makeup
#     18,370 id × (1 bare + 5 makeup)。bare 是 FFHQ 子集（只有 18,370 个 id，
#     原始 FFHQ 有 70,000 张），makeup 目标图用不上。
#
#   FFE-Bench
#     公开评测集，`ffebench_download/README.md` 与 `docs/DATA_EXPANSION_20260729.md`
#     早已标注「整体锁 held-out，不进开发/训练」「不采纳 (2026-07-30)」。
#
# 剔除后参与解析的数据源：GPT-Image-Edit / Pico / ImgEdit / Inter-Edit（编辑对，
# 保留自带 target）+ SFHQ-T2I / FFHQ / CelebAMask-HQ（源图池，role=source_pool）。


def get_source(name_or_index):
    """按 name / subset / key 查找配置（支持索引）。"""
    try:
        return SOURCES[int(name_or_index)]
    except (ValueError, TypeError, IndexError):
        pass

    for src in SOURCES:
        if name_or_index in (src.get("name"), src.get("subset"), src.get("key")):
            return src
    raise KeyError("source not found: {0!r}".format(name_or_index))


def find_sources(key=None, subset=None, enabled_only=True):
    """筛选配置。key 可匹配多个（GIE 有 6 个子集）。"""
    out = []
    for src in SOURCES:
        if enabled_only and not src.get("enabled", True):
            continue
        if key and src.get("key") != key:
            continue
        if subset and src.get("subset") != subset:
            continue
        out.append(src)
    return out
