# encoding=utf-8
"""gie（gpt-image-1_5m）版：把散在各处能用的旧图，按上游现在的 uid 归拢进图片池。

pico 版是 `00_migrate_pool_uid.py`，**那个不要改**，两边匹配逻辑差得远：

    pico: 旧目录名 pico_<源图hash>，不带 subset 信息，只能靠上游记录反查，
          且一个 ImageID 对多个 hash，必须再拿 instruction 逐字比对才能确定
          「同一个编辑」（见 pico 版 00:24-27）。
    gie : 新旧 uid 的对应关系上游已经配好现成的表，直接查，不用 hash 中转、
          不用比指令。池子 all.jsonl 自己也带 source_subset，不依赖上游。

所以这个脚本是 **池子驱动**（遍历池子里的图），不是上游记录驱动 —— 不需要 06 的
任何产出。写这版的时候 06/03 底下只有 pico-banana-400k，gie 一条都没有；06/02
对 gie 也只跑了一半（ultraedit 缺、omniedit/rewrite 缺 hc_labeled.jsonl）。等 06
跑完再迁只会白等，图是现成的、不花钱。

--- 两类来源 -------------------------------------------------------------

1. `edited_ref`  数据集自带的编辑后图（A'）
       source_images/<dataset>/manifest.jsonl 的 uids ──→ id
                                                          ↓
                                     target_images/<dataset>/<id>.jpg

   **必须按 uid 反查这张表**，不能拿记录里 real_image_ref 的文件名去拼路径。
   omniedit 的 complex 和 original 会共享同一张源图 id（实测 9514 个 id 如此），
   但盘上那个 id 只有一张 A'，manifest 只把它挂给其中一个 uid。用文件名拼路径
   的话，另一个 subset 也能拼出一个「存在」的路径，拿到的却是别人那条指令的
   结果图 —— 不报错、不花钱、静默用错图。举一例：

       task_obj_remove_335063.jpg  只有一张，manifest 挂给
         gie_omniedit_original_182962_v0  「去掉男人脸上的深色胡子」   ← 它才是
       而 gie_omniedit_complex_22896_v0  「帽子改深海军蓝、戒指换金」  ← 不是它

   按 uid 反查，complex 自然一条都不命中（它的 A' 根本没下载过：source_manifest
   里 76992 条 complex 记录 refs 全是空数组），这是**正确**结果。

   注意后缀是 **.jpg**（pico 那边是 png）。

2. `source_hash`  我们自己用 gpt-image-2 生成的那批，池子里旧 uid 命名的图
       池子 all.jsonl ──→ 旧 uid gie_<16位hex>、source_subset、有没有 png
                            ↓  manifests/source_manifest.jsonl
                          gie_uids（旧）/ uids（新）并排放，已配好对
                            ↓
                          新 uid gie_omniedit_complex_31615_v0

   池子里的图是**平铺**的，一个 uid 一张，没有 genN：
       .../round0/png/gie_4889e58c6f6e9e81.png
   （pico 那边是 <uid>/gen1.png、gen2.png 一个目录多张）

--- 目标路径 -------------------------------------------------------------

和 pico 同构，**不带操作类型那一层**：

    <pool_root>/<subset>/attempts/generator/<generator>/round0/png/<新uid>/gen<N>.png

池子现有的旧图在 `<subset>/<操作类型>/attempts/...`（多一层 face_edit 之类）。
迁入的不跟这层：`edited_ref` 那批很多新 uid 在池子里压根没有对应旧图，查不到
`_operation_type`，那一层填不出来。而且这套 optype 布局没有任何在用代码依赖它
（`grep -rn generated_image_pool` 在 src/ 里除了 07 自己零命中），01 读哪个目录
由 scripts/run.sh 定，而 run.sh 的 gie 分支至今还是 `TODO: gie 模式待实现`
（run.sh:246-248）—— 迁完要补上，让它和这里的 output_image_dir 对齐。

--- 编号 -----------------------------------------------------------------

跟 pico 同一套：一律 `gen<N>.png`，从目录里当前最大编号 + 1 往后接，绝不覆盖
已有的。gie 池子里每个新 uid 目录现在都是空的，所以迁入的落 gen1，01 之后接着
生成 gen2..gen<num_gen>，总数还是 num_gen —— 省下的就是那一次 API 调用。

**迁进去的图不叫 genX 就等于没迁。** 01 找图只扫 `gen*.png`（01:335），编号解析
不出来的直接跳过（01:339）。

来源信息不放文件名（放了 01 就扫不到），放 `<uid>/_sources.json`：
    {"gen1": {"kind": "edited_ref", "src": "..."}}
重跑幂等靠它记的 src 去重，同一张图不会迁第二遍。

--- 用法 -----------------------------------------------------------------

默认 dry-run，只出报告不碰盘：

    python3 _archive/pool_migration/00_migrate_pool_uid_gie.py \\
        --pool_root .../data/generated_image_pool/gpt-image-1_5m \\
        --download_root .../data/source_image_download/gpt_image_1_5m_download \\
        --report outputs/00_migrate_pool_uid/gpt-image-1_5m/migration.jsonl

确认数字可以接受，再加 --apply。

默认 `--mode copy`（shutil.copy2 实体副本）：迁进来的和源图是彻底无关的两份
数据，改一边不影响另一边。代价是真占空间。`--mode link` 是硬链接，不占空间但
两个名字共享同一个 inode，谁改了内容另一边跟着变。

顺带清理（要显式给）：`--delete_hqedit` 删掉池子里 hqedit 那一支，**整棵树**
（png + all.jsonl/errors.jsonl/judge.jsonl + 目录骨架）。那批图（6405 张 png，
另有 21 个 jsonl）在 source_manifest.jsonl 里没有任何新旧 uid 对应关系
（manifest 的 dataset 只有 omniedit 和 ultraedit），06 也没跑它，run.sh:82 的
gie 子集列表里也没有它 —— 迁不了，留着纯占空间。**删了不可逆**，删之前把逐个
文件的清单写进 --report，事后要对账看它。
"""

import argparse
import glob
import json
import logging
import os
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 池子里那批图的命名：gie_ + 16 位 hex
OLD_UID_RE = re.compile(r"gie_[0-9a-f]{16}$")

SOURCES_FILE = "_sources.json"

# source_manifest / source_images manifest 里 subset 是下划线形式，池子目录是斜杠：
#   omniedit_complex → omniedit/complex      ultraedit → ultraedit
# 实测在 25284 个「池子有图 ∧ 可配对」的 uid 上，转换后与池子实际路径分支
# 100% 一致（0 不一致），且 314099 个新 uid 全部以 gie_<subset>_ 开头。
def subset_to_pool_dir(subset):
    """omniedit_complex → omniedit/complex；ultraedit → ultraedit。"""
    s = str(subset or "")
    if s.startswith("omniedit_"):
        return "omniedit/" + s[len("omniedit_"):]
    if s.startswith("hqedit_"):
        return "hqedit/" + s[len("hqedit_"):]
    return s


# ---------------------------------------------------------------------------
# 索引
# ---------------------------------------------------------------------------

def build_edited_ref_index(download_root, datasets):
    """{新uid: 自带 A' 的绝对路径}。

    走 source_images/<dataset>/manifest.jsonl 的 uids → id，再拼
    target_images/<dataset>/<id>.jpg。**只按 uid 反查**，理由见模块 docstring。

    manifest 一条记录可以挂多个 uid（同一张源图发给了多个 subset）。反过来，
    一张 target 也可能被 2 个 uid 同时声称（实测 16913 张如此，涉及 33826 个
    uid）—— 那种情况下至少有一个 uid 拿到的不是它那条指令的结果。**照迁**：
    池子只是候选池，02 会按指令评分，错的自然被筛掉。这是明确要求的行为。
    """
    download_root = Path(download_root)
    index = {}
    claim = defaultdict(set)     # (dataset, id) → {uid}，用来统计撞车
    stat = Counter()
    for ds in datasets:
        man = download_root / "outputs" / "source_images" / ds / "manifest.jsonl"
        tgt_dir = download_root / "outputs" / "target_images" / ds
        if not man.exists():
            log.warning("自带 A' 的 manifest 不存在，跳过 %s：%s", ds, man)
            continue
        if not tgt_dir.is_dir():
            log.warning("自带 A' 的图片目录不存在，跳过 %s：%s", ds, tgt_dir)
            continue
        # 先把盘上真有的文件列出来，manifest 说有、盘上没有的不算命中
        have = {p.stem for p in tgt_dir.glob("*.jpg") if p.is_file()}
        stat[ds + "_files_on_disk"] = len(have)
        with open(man, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                stat[ds + "_records"] += 1
                _id = r.get("id")
                uids = r.get("uids") or []
                if not _id or not uids:
                    stat[ds + "_no_id_or_uid"] += 1
                    continue
                if _id not in have:
                    stat[ds + "_no_file"] += 1
                    continue
                path = tgt_dir / (_id + ".jpg")
                for u in uids:
                    index[u] = path
                    claim[(ds, _id)].add(u)
    shared = sum(1 for v in claim.values() if len(v) > 1)
    log.info("池子 edited_ref : %d 个新 uid 有自带 A'（%d 张 A' 被多个 uid 共用，照迁）",
             len(index), shared)
    for k in sorted(stat):
        log.info("    %s = %d", k, stat[k])
    return index


def build_source_hash_index(pool_root, generator, skip_subsets=()):
    """{旧uid: (png 绝对路径, 池子里的 source_subset)}。

    gie 池子的形状（和 pico 完全不同，别照抄那边）：

        <pool_root>/<subset>/<操作类型>/all.jsonl
        <pool_root>/<subset>/<操作类型>/attempts/generator/<gen>/round0/png/<旧uid>.png
                                                                            ^^^^^^^^^ 平铺，
                                                                            一 uid 一张，没有 genN

    `all.jsonl` 是候选清单，多数条目没真生成，所以只收目录里确实有 png 的。
    实测 34294 张 png 全部在 all.jsonl 里有记录，且每条的 source_subset /
    _operation_type 与它所在目录零不一致。
    """
    pool_root = Path(pool_root)
    index = {}
    per = Counter()
    for f in sorted(glob.glob(str(pool_root / "**" / "all.jsonl"), recursive=True)):
        f = Path(f)
        # all.jsonl 在「操作类型」那一层，png 在它同级的 attempts/... 底下
        png_root = f.parent / "attempts" / "generator" / generator / "round0" / "png"
        if not png_root.is_dir():
            continue
        have = {}
        for p in png_root.glob("*.png"):
            if p.is_file() and p.stat().st_size > 0:
                have[p.stem] = p
        if not have:
            continue
        with open(f, encoding="utf-8") as fin:
            for line in fin:
                if not line.strip():
                    continue
                r = json.loads(line)
                uid = r.get("uid")
                p = have.get(uid)
                if p is None:
                    continue
                subset = r.get("source_subset") or ""
                if subset in skip_subsets:
                    per["skipped:" + subset] += 1
                    continue
                index[uid] = (p, subset)
                per[subset] += 1
    log.info("池子 source_hash: %d 个旧 uid 有图", len(index))
    for k in sorted(per):
        log.info("    %-24s %d", k, per[k])
    return index


def load_uid_map(manifest_path):
    """{旧uid: (新uid, subset)}。

    source_manifest.jsonl 每条记录里 gie_uids（旧）和 uids（新）并排放，已经配好
    对了 —— 不用 hash 中转，也不用拿 instruction 比对（pico 那两步在这儿都不需要）。

    配对规则：**同一条记录内，按 subset 分组，组内按出现顺序 zip**。同一条记录
    可以同时挂 complex 和 original 两个 subset，跨 subset 配对是错的。

    实测 276134 条记录里，分组后：
        old=1 new=1  281783 组   ✓
        old=2 new=2   16158 组   ✓ 按序 zip
        old=1 new=0   11201 组   — 没有新 uid，迁不了
        old=2 new=0     399 组   — 同上
        old=1 new=2     328 组   ✗ 数量不等，配不出来，**跳过**（宁可不迁也不迁错）
    可确定配对的旧 uid 共 314099 个。
    """
    m = {}
    shape = Counter()
    ambiguous = 0
    with open(manifest_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            olds = defaultdict(list)
            news = defaultdict(list)
            for e in (r.get("gie_uids") or []):
                if e.get("uid"):
                    olds[e.get("subset")].append(e["uid"])
            for e in (r.get("uids") or []):
                if e.get("uid"):
                    news[e.get("subset")].append(e["uid"])
            for sub, o in olds.items():
                n = news.get(sub, [])
                shape[(len(o), len(n))] += 1
                if n and len(o) == len(n):
                    for a, b in zip(o, n):
                        m[a] = (b, sub)
                elif n:
                    ambiguous += len(o)      # 数量不等，配不出来
    log.info("新旧 uid 对应表: %d 个旧 uid 可确定配对（%d 个数量不等、跳过）",
             len(m), ambiguous)
    for k in sorted(shape, key=lambda x: -shape[x])[:8]:
        log.info("    旧%d↔新%d  %d 组", k[0], k[1], shape[k])
    return m


# ---------------------------------------------------------------------------
# 落盘辅助
# ---------------------------------------------------------------------------

def read_sources(uid_dir):
    """读 <uid>/_sources.json，返回 {genN: {kind, src}}。没有就空。"""
    p = uid_dir / SOURCES_FILE
    if not p.exists():
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        log.warning("%s 读不了（%s），当空处理", p, e)
        return {}


def scan_existing_gen_indices(uid_dir):
    """扫盘上已有的 gen<N>.png，返回编号集合。跟 01:325 同一套判据。"""
    if not uid_dir.is_dir():
        return set()
    idx = set()
    for p in uid_dir.glob("gen*.png"):
        if p.stat().st_size <= 0:
            continue
        try:
            idx.add(int(p.stem[len("gen"):]))
        except ValueError:
            pass
    return idx


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(
        description="gie：把能用的旧图按上游现在的 uid 归拢进图片池（一律命名 gen<N>.png）")
    ap.add_argument("--pool_root", required=True,
                    help="data/generated_image_pool/gpt-image-1_5m，迁入的目标")
    ap.add_argument("--download_root", required=True,
                    help="data/source_image_download/gpt_image_1_5m_download，"
                         "自带 A' 和两份 manifest 都在它底下")
    ap.add_argument("--report", required=True,
                    help="逐条映射写到这个 jsonl（原地址 → 目标地址），用来验证和回滚")
    ap.add_argument("--datasets", nargs="+", default=["omniedit", "ultraedit"],
                    help="自带 A' 走哪几个 dataset 的 manifest（source_manifest 里只有这两个）")
    ap.add_argument("--generator", default="gpt-image-2",
                    help="池子里取哪个生成器那一支（目录名）")
    ap.add_argument("--skip_subsets", nargs="*", default=["hqedit/generate"],
                    help="池子里这些 subset 的图不迁（默认跳 hqedit：manifest 里"
                         "没有它的 uid 对应关系，迁不了）")
    ap.add_argument("--no_edited_ref", action="store_true",
                    help="不迁数据集自带 A' 那一类")
    ap.add_argument("--no_source_hash", action="store_true",
                    help="不迁池子里旧 uid 命名的那一类")
    ap.add_argument("--apply", action="store_true",
                    help="真的迁。不给就是 dry-run，只出报告")
    ap.add_argument("--mode", default="copy", choices=["copy", "link", "move"],
                    help="copy=实体副本（默认，shutil.copy2）/ link=硬链接"
                         "（不占空间，但两个名字共享同一个 inode）/ move=移走")
    ap.add_argument("--delete_hqedit", action="store_true",
                    help="顺带删掉池子里 hqedit 那一支（迁不了，纯占空间）。不可逆")
    args = ap.parse_args()

    pool_root = Path(args.pool_root)
    download_root = Path(args.download_root)
    skip = set(args.skip_subsets or [])

    # ---- 建索引 ----
    ref_index = ({} if args.no_edited_ref
                 else build_edited_ref_index(download_root, args.datasets))
    hash_index = ({} if args.no_source_hash
                  else build_source_hash_index(pool_root, args.generator, skip))
    uid_map = ({} if args.no_source_hash
               else load_uid_map(download_root / "outputs" / "manifests" / "source_manifest.jsonl"))

    # ---- 汇总每个新 uid 该收哪几张图 ----
    # 池子驱动：不遍历上游记录（06 的 gie 产出还不全，也不需要它）。
    # 一个新 uid 可能同时有自带 A' 和旧 uid 生成图，先按 uid 聚拢再统一编号。
    stat = Counter()
    per_subset = defaultdict(Counter)
    cands = defaultdict(list)        # 新uid → [(kind, src_path, subset)]

    # --- 1. 数据集自带的 A' ---
    for new_uid, path in ref_index.items():
        # 新 uid 形如 gie_omniedit_complex_31615_v0 / gie_ultraedit_79857_v0，
        # 中段就是 subset（实测 314099 个新 uid 全部符合这个命名）。
        body = new_uid[len("gie_"):] if new_uid.startswith("gie_") else new_uid
        subset_us = body.rsplit("_", 2)[0]          # 去掉 <序号>_v<版本>
        subset = subset_to_pool_dir(subset_us)
        if subset in skip:
            stat["edited_ref_skipped_subset"] += 1
            continue
        cands[new_uid].append(("edited_ref", path, subset))
        per_subset[subset]["edited_ref"] += 1

    # --- 2. 池子里旧 uid 命名的那批 ---
    for old_uid, (path, pool_subset) in hash_index.items():
        got = uid_map.get(old_uid)
        if not got:
            stat["source_hash_no_new_uid"] += 1
            per_subset[pool_subset]["source_hash_no_new_uid"] += 1
            continue
        new_uid, man_subset = got
        # 交叉验证：manifest 说的 subset 必须和池子目录对得上。实测 0 不一致，
        # 真出现就说明有一边的数据变了，宁可不迁。
        conv = subset_to_pool_dir(man_subset)
        if conv != pool_subset:
            stat["source_hash_subset_mismatch"] += 1
            log.warning("subset 对不上，跳过 %s：池子=%s manifest=%s",
                        old_uid, pool_subset, conv)
            continue
        if pool_subset in skip:
            stat["source_hash_skipped_subset"] += 1
            continue
        cands[new_uid].append(("source_hash", path, pool_subset))
        per_subset[pool_subset]["source_hash"] += 1

    log.info("汇总：%d 个新 uid 有图可迁", len(cands))

    # ---- 逐个新 uid 定编号 ----
    plans = []
    for new_uid, items in sorted(cands.items()):
        subset = items[0][2]
        uid_dir = (pool_root / subset / "attempts" / "generator" / args.generator
                   / "round0" / "png" / new_uid)
        sources = read_sources(uid_dir)
        done_srcs = {v.get("src") for v in sources.values()}
        used = scan_existing_gen_indices(uid_dir)
        if used:
            stat["had_images"] += 1
            per_subset[subset]["had_images"] += 1

        # 已经迁过的不迁第二遍（幂等靠 _sources.json 记的 src 路径）
        # 同一个 uid 可能同时有自带 A' 和旧 uid 生成图，两类都收，编号往后接。
        fresh = [(k, p) for k, p, _ in items if str(p) not in done_srcs]
        if not fresh:
            stat["already_migrated"] += 1
            continue

        # 编号从当前最大往后接，绝不覆盖已有的
        nxt = (max(used) + 1) if used else 1
        for kind, src in fresh:
            plans.append({
                "uid": new_uid, "subset": subset, "kind": kind,
                "src": str(src),
                "dst": str(uid_dir / "gen{0}.png".format(nxt)),
                "gen": "gen{0}".format(nxt),
            })
            used.add(nxt)
            nxt += 1
        stat["uids_with_new"] += 1
        stat["images"] += len(fresh)

    # ---- hqedit（要删的那批）----
    # 整棵树删掉：png + all.jsonl/errors.jsonl/judge.jsonl + 目录骨架。
    # 清单里逐个文件列出来（事后要对账、要知道丢了什么），真删的时候 rmtree 根目录。
    to_delete = []
    hq_root = None
    if args.delete_hqedit:
        hq = pool_root / "hqedit"
        if hq.is_dir():
            hq_root = hq
            for p in sorted(hq.rglob("*")):
                if p.is_file():
                    to_delete.append(p)

    # ---- 报告 ----
    print("\n" + "=" * 74)
    print("gie 图片迁移计划（%s）" % ("APPLY" if args.apply else "dry-run"))
    print("=" * 74)
    print("  索引：自带 A' %d 个新 uid ／ 池子旧 uid 有图 %d 个 ／ 新旧对应表 %d 条"
          % (len(ref_index), len(hash_index), len(uid_map)))
    print("-" * 74)
    for sub in sorted(per_subset):
        c = per_subset[sub]
        print("  [%s]" % sub)
        print("      自带 A'        %6d 张" % c["edited_ref"])
        print("      旧 uid 生成图  %6d 张（配不到新 uid 的 %d 张没算）"
              % (c["source_hash"], c["source_hash_no_new_uid"]))
        if c["had_images"]:
            print("      目录里本来就有图 %d 个 uid（一张不动，迁入的往后接）" % c["had_images"])
    print("-" * 74)
    print("  要迁入 %d 张图，覆盖 %d 个新 uid" % (stat["images"], stat["uids_with_new"]))
    kinds = Counter(p["kind"] for p in plans)
    for k, v in kinds.most_common():
        print("      %-12s %6d 张" % (k, v))
    n_bytes = 0
    for p in plans:
        try:
            n_bytes += os.path.getsize(p["src"])
        except OSError:
            pass
    print("      合计约 %.1f GB（%s）"
          % (n_bytes / 1024 ** 3,
             "实体副本，真占这么多" if args.mode == "copy" else "mode=%s" % args.mode))
    if stat["already_migrated"]:
        print("  已经迁过、这次跳过: %d 个 uid" % stat["already_migrated"])
    for k in ("source_hash_no_new_uid", "source_hash_subset_mismatch",
              "edited_ref_skipped_subset", "source_hash_skipped_subset"):
        if stat[k]:
            print("  %-30s %d" % (k, stat[k]))
    if args.delete_hqedit:
        hb = sum(p.stat().st_size for p in to_delete)
        n_png = sum(1 for p in to_delete if p.suffix == ".png")
        print("-" * 74)
        print("  要删 hqedit 整棵树: %d 个文件（png %d + 其他 %d）/ %.1f GB（不可逆）"
              % (len(to_delete), n_png, len(to_delete) - n_png, hb / 1024 ** 3))
        if hq_root:
            print("      根目录 %s（连目录骨架一起删）" % hq_root)
    print("=" * 74)

    # ---- 写映射表（dry-run 也写，方便先看再决定）----
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        for p in plans:
            f.write(json.dumps({**p, "action": "migrate", "mode": args.mode},
                               ensure_ascii=False) + "\n")
        for p in to_delete:
            f.write(json.dumps({"action": "delete", "src": str(p),
                                "reason": "hqedit_no_uid_mapping"},
                               ensure_ascii=False) + "\n")
    log.info("映射表（原地址 → 目标地址）→ %s", args.report)

    if not args.apply:
        print("\n[dry-run] 一个文件都没动。确认数字可以接受，再加 --apply。")
        return 0

    # ---- 真迁 ----
    by_uid = defaultdict(list)
    for p in plans:
        by_uid[(p["subset"], p["uid"])].append(p)

    n_ok = n_skip = 0
    for i, ((subset, uid), items) in enumerate(by_uid.items(), 1):
        uid_dir = Path(items[0]["dst"]).parent
        uid_dir.mkdir(parents=True, exist_ok=True)
        sources = read_sources(uid_dir)
        for p in items:
            src, dst = Path(p["src"]), Path(p["dst"])
            if dst.exists():
                log.warning("%s 已存在，跳过（编号算错了？）", dst)
                n_skip += 1
                continue
            if not src.exists():
                log.warning("原图不见了，跳过: %s", src)
                n_skip += 1
                continue
            if args.mode == "link":
                os.link(str(src), str(dst))
            elif args.mode == "move":
                shutil.move(str(src), str(dst))
            else:
                shutil.copy2(str(src), str(dst))
            sources[p["gen"]] = {"kind": p["kind"], "src": p["src"]}
            n_ok += 1
        with open(uid_dir / SOURCES_FILE, "w", encoding="utf-8") as f:
            json.dump(sources, f, ensure_ascii=False, indent=2)
        if i % 5000 == 0:
            log.info("进度 %d/%d 个 uid，已迁 %d 张", i, len(by_uid), n_ok)

    log.info("迁移完成：%d 张成功，%d 张跳过。方式=%s", n_ok, n_skip, args.mode)
    if args.mode == "copy":
        log.info("原图还在原地。等 01 真跑一轮确认捡得到，再照 %s 决定要不要删原地址。",
                 args.report)

    # ---- 真删 hqedit ----
    if to_delete:
        n_bytes_del = 0
        for p in to_delete:
            try:
                n_bytes_del += p.stat().st_size
            except OSError:
                pass
        try:
            shutil.rmtree(str(hq_root))
            log.info("删掉 hqedit 整棵树 %s：%d 个文件，腾出约 %.2f GB。清单在 %s",
                     hq_root, len(to_delete), n_bytes_del / 1024 ** 3, args.report)
            log.info("这批没有副本，已不可恢复。")
        except OSError as e:
            log.error("删 hqedit 失败：%s", e)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())