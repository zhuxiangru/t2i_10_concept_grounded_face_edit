# encoding=utf-8
"""把散在各处、能用的旧图，按上游现在的 uid 归拢进图片池，省下 01 的生成钱。

01 找图只有一条路：`<output_image_dir>/<uid>/gen<N>.png`，扫的是 `gen*.png`
（01:335），编号解析不出来的文件直接跳过（01:339）。所以：

    **迁进去的图不叫 genX，就等于没迁。** 01 扫不到，照样生成满 num_gen 张。

--- 三类来源 ---------------------------------------------------------------

1. `edited_ref`  数据集自带的 A'（Apple 用 nano-banana 生成的那 58315 张）
   按记录里的 `tgt_image_ref` 直接对路径，剥掉 `images/` 前缀就是池子里的相对
   路径，**不用 hash 中转**。sft / preference 命中率 100%。

2. `source_hash` 我们 2026-06 自己用 gpt-image-2 生成的那批（23077 张）
   目录名是 `pico_<源图hash>`，跟上游现在发的 `pico_sft_231245_v0` 是两套
   命名空间，对不上。得走 `src_manifest.jsonl` 中转：

       上游记录 real_image_ref = <ImageID>.jpg
           ↓  src_manifest: image_id → [pico_<hash>, ...]（一对多，42.4% 如此）
       池子目录 pico_<hash>
           ↓  再拿 instruction 逐字比对，挑出真正同一个编辑的那个

   **指令必须比**：同一张源图在 pico 里挂着 2~3 个互不相干的编辑，hash 对上只
   说明「同一张照片」，不说明「同一个编辑」。两边比的都是 pico 原句（池子
   `all.jsonl` 的 `instruction` vs 上游 `instructions[0]`，都是 fix 之前那版），
   同一个版本，逐字比（只压空白）是刚好的粒度。

3. 已经在 `<uid>/` 底下的 `gen*.png`（08-28 / 08-31 那两次用新 uid 跑的）
   **一张都不动**，迁入的从当前最大编号往后接。

--- 编号 -------------------------------------------------------------------

一律 `gen<N>.png`，从目录里当前最大编号 + 1 开始接：

    pico_sft_143280_v0/  已有 gen1 gen2 gen3   → 迁入的从 gen4 起
    pico_sft_1406_v0/    空目录                → 迁入的从 gen1 起

来源信息**不放文件名**（放了 01 就扫不到），放 `<uid>/_sources.json`：
{"gen1": {"kind": "edited_ref", "src": "..."}}。要查哪张图哪来的、要验证、
要回滚，都看它和 --report 那份映射表。`_sources.json` 不叫 gen*.png，01 不理它。

重跑幂等：靠 `_sources.json` 记的 src 路径去重，同一张图不会迁第二遍。

--- 用法 -------------------------------------------------------------------

默认 dry-run，只出报告不碰盘：

    python3 _archive/pool_migration/00_migrate_pool_uid.py \\
        --pool_root      .../data/generated_image_pool/pico-banana-400k \\
        --edited_ref_pool_dir .../pico_download/outputs/target_images/generator/nano-banana/round0/png \\
        --hash_manifest  .../pico_download/outputs/manifests/src_manifest.jsonl \\
        --upstream_glob  '.../06_.../03_judge_and_fix_forward/pico-banana-400k/pico/*/hc_labeled.jsonl'

确认数字可以接受，再加 --apply。

**默认 --mode copy（实体副本）**：迁进来的和源图是彻底无关的两份数据，改一边
不影响另一边。代价是真占空间（这批 83515 张 = 127 GB）。

`--mode link` 是硬链接：池子和那两个图片源在同一个文件系统上（device 48，都挂
在 /home/featurize/work），所以链进来不占空间、瞬间完成。但硬链接是同一份数据
的**两个名字共享一个 inode** —— 删哪个名字另一个都还在，可是谁把内容改了/截断了，
另一边跟着变。不想留这层耦合就别用它。已经链进去的可以用
`00b_unlink_to_real_copy.py` 逐个换成实体副本。

上游 79124 条里现在只有 29 条有 `forward_info`（06/03 才跑了个开头），01 只处理
`forward_verdict == pass` 的，所以这批图眼下多数还用不上，只是提前放好。想只迁
pass 那些（省 127 GB 里的绝大部分）：--only_forward_pass。

顺带清理（要显式给）：--delete_multi_turn_old_uid 删掉 multi-turn 池子里
旧 uid 格式的目录 —— 那批图本身是错的（`all.jsonl` 24989 条全是
`is_multi_turn=true`），9085 个目录约 20 GB。新 uid 格式的（`pico_8320_attemptA_v0`
那种，8-31 跑的）不在删除范围。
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

# 2026-06 那批池子的目录名：pico_ + 16 位 hex
OLD_UID_RE = re.compile(r"pico_[0-9a-f]{16}$")

SOURCES_FILE = "_sources.json"


def _stem(ref):
    """取文件名主干。ref 可能是路径也可能是 URL。"""
    return Path(str(ref).split("?")[0]).stem if ref else ""


def _norm(s):
    """压掉空白差异再比指令。"""
    return " ".join(str(s or "").split())


# ---------------------------------------------------------------------------
# 索引
# ---------------------------------------------------------------------------

def build_edited_ref_index(pool_dir):
    """{相对路径: 绝对路径}。相对路径就是记录里 ref 剥掉 images/ 的样子。"""
    if not pool_dir:
        return {}
    pool_dir = Path(pool_dir)
    if not pool_dir.exists():
        log.warning("edited_ref 池子不存在：%s", pool_dir)
        return {}
    index = {str(p.relative_to(pool_dir)): p
             for p in pool_dir.rglob("*.png")
             if p.is_file() and not p.name.startswith(".")}
    log.info("池子 edited_ref  : %d 张 ← %s", len(index), pool_dir)
    return index


def build_source_hash_index(pool_root, generator):
    """{pico_<hash>: (pngs, instruction, is_multi_turn)}。

    池子按 <子集>/all.jsonl 收纳，png 在同级的
    attempts/generator/<generator>/round0/png/<uid>/gen*.png。
    `all.jsonl` 是**候选**清单，多数条目没真生成，所以只收目录里确实有 png 的。
    """
    pool_root = Path(pool_root)
    index = {}
    for f in sorted(glob.glob(str(pool_root / "**" / "all.jsonl"), recursive=True)):
        f = Path(f)
        png_root = f.parent / "attempts" / "generator" / generator / "round0" / "png"
        have = {}
        if png_root.is_dir():
            for d in png_root.iterdir():
                if d.is_dir():
                    pngs = sorted((p for p in d.glob("gen*.png") if p.stat().st_size > 0),
                                  key=lambda p: p.name)
                    if pngs:
                        have[d.name] = pngs
        n = 0
        with open(f, encoding="utf-8") as fin:
            for line in fin:
                if not line.strip():
                    continue
                r = json.loads(line)
                uid = r.get("uid")
                if uid in have:
                    index[uid] = (have[uid], r.get("instruction", ""),
                                  bool(r.get("is_multi_turn")))
                    n += 1
        log.info("池子 source_hash: %-11s %d 个 uid 有图", f.parent.name, n)
    return index


def load_hash_map(manifest_path):
    """{ImageID: [pico_<hash>, ...]}。

    **一个 ImageID 会对上多个 hash**（42.4% 如此）—— hash 是 Flickr 原图 URL 算的，
    同一张 Open Images 照片在 pico 里可以由好几个 URL 引到。所以存列表不存单值。
    """
    m = defaultdict(list)
    with open(manifest_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r.get("status") == "ok" and r.get("image_id") and r.get("uid"):
                    m[r["image_id"]].append(r["uid"])
    log.info("hash 映射: %d 个 ImageID → %d 个 pico_<hash>",
             len(m), sum(len(v) for v in m.values()))
    return m


def resolve_edited_ref(rec, image_key):
    """这条记录的 A' 是哪张。返回 ref，找不到返回 None。

    tgt 侧有三种形态 —— 同一个数据集里三个子集存法就不一样：
      tgt_image_ref      sft / preference，一张编辑图
      final_image_ref    multi-turn 父记录，A' 是整串做完那张
      raw.files[i]       multi-turn 子记录，A' 是它那一轮的图
    """
    refs = rec.get("tgt_image_ref") or []
    if isinstance(refs, str):
        refs = [refs]
    tgt = None
    if refs:
        tgt = refs[0]
    elif rec.get("final_image_ref"):
        tgt = rec["final_image_ref"]
    else:
        cp = rec.get("chain_position") or {}
        files = ((rec.get("source_info") or {}).get("raw") or {}).get("files") or []
        i = cp.get("index")
        if isinstance(i, int) and 0 <= i < len(files):
            tgt = files[i].get("url")

    # A 就是 tgt 侧那张 → 编辑图在 src 侧（反向构造的数据集会走这支）
    real = rec.get(image_key)
    if tgt and real and _stem(real) == _stem(tgt):
        return rec.get("src_image_ref")
    return tgt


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
        description="把能用的旧图按上游现在的 uid 归拢进图片池（一律命名 gen<N>.png）")
    ap.add_argument("--pool_root", required=True,
                    help="data/generated_image_pool/<数据集>，迁入的目标")
    ap.add_argument("--upstream_glob", required=True, nargs="+",
                    help="上游 hc_labeled.jsonl 的 glob，可给多个")
    ap.add_argument("--edited_ref_pool_dir", default=None,
                    help="数据集自带 A' 的目录（nano-banana），不给就跳过这一类")
    ap.add_argument("--hash_manifest", default=None,
                    help="manifests/src_manifest.jsonl，不给就跳过 source_hash 这一类")
    ap.add_argument("--image_key", default="real_image_ref",
                    help="上游记录里存源图落盘名的字段")
    ap.add_argument("--generator", default="gpt-image-2",
                    help="池子里取哪个生成器那一支（目录名）")
    ap.add_argument("--apply", action="store_true",
                    help="真的迁。不给就是 dry-run，只出报告")
    ap.add_argument("--mode", default="copy", choices=["copy", "link", "move"],
                    help="copy=实体副本（默认。和源图彻底无关的两份数据）"
                         " / link=硬链接（同一个文件系统，不占空间，但两个名字共享"
                         "同一个 inode）/ move=移走")
    ap.add_argument("--only_forward_pass", action="store_true",
                    help="只给 forward_verdict==pass 的记录迁（01 也只处理这些）。"
                         "hardlink 不要钱，默认全迁，省得 06 跑完还得回来补")
    ap.add_argument("--report", required=True,
                    help="逐条映射写到这个 jsonl（原地址 → 目标地址），用来验证和回滚")
    ap.add_argument("--delete_multi_turn_old_uid", action="store_true",
                    help="顺带删掉 multi-turn 池子里旧 uid 格式的目录（那批图是错的）")
    args = ap.parse_args()

    pool_root = Path(args.pool_root)

    # ---- 建索引 ----
    ref_index = build_edited_ref_index(args.edited_ref_pool_dir)
    hash_index = build_source_hash_index(pool_root, args.generator) if args.hash_manifest else {}
    hash_map = load_hash_map(args.hash_manifest) if args.hash_manifest else {}

    # ---- 遍历上游记录，给每条凑图 ----
    stat = Counter()
    plans = []
    per_subset = defaultdict(Counter)

    for pattern in args.upstream_glob:
        files = sorted(glob.glob(pattern, recursive=True))
        if not files:
            log.warning("这个 glob 没匹配到文件: %s", pattern)
        for fp in files:
            for line in open(fp, encoding="utf-8"):
                if not line.strip():
                    continue
                rec = json.loads(line)
                uid = rec.get("uid")
                if not uid:
                    continue
                subset = (rec.get("source_subset") or "").split("/")[-1]
                if not subset:
                    subset = Path(fp).parent.name
                stat["records"] += 1
                per_subset[subset]["records"] += 1

                # 06/03 还没跑完的记录（forward_info 缺失）01 现在不会处理，但
                # hardlink 不占空间，默认照迁，省得 06 跑完还要回来补一趟。
                fv = (((rec.get("forward_info") or {}).get("summary") or {})
                      .get("forward_verdict"))
                if fv == "pass":
                    per_subset[subset]["forward_pass"] += 1
                elif args.only_forward_pass:
                    stat["skip_not_pass"] += 1
                    continue

                uid_dir = (pool_root / subset / "attempts" / "generator" / args.generator
                           / "round0" / "png" / uid)
                sources = read_sources(uid_dir)
                done_srcs = {v.get("src") for v in sources.values()}
                used = scan_existing_gen_indices(uid_dir)
                if used:
                    stat["had_images"] += 1
                    per_subset[subset]["had_images"] += 1

                cands = []   # [(kind, src_path)]

                # --- 1. 数据集自带的 A' ---
                if ref_index:
                    ref = resolve_edited_ref(rec, args.image_key)
                    if ref:
                        rel = str(ref)
                        if rel.startswith("images/"):
                            rel = rel[len("images/"):]
                        hit = ref_index.get(rel)
                        if hit is not None:
                            cands.append(("edited_ref", hit))
                            per_subset[subset]["edited_ref"] += 1
                        else:
                            per_subset[subset]["edited_ref_miss"] += 1
                    else:
                        per_subset[subset]["edited_ref_noref"] += 1

                # --- 2. 我们旧 uid 生成的那批 ---
                if hash_index:
                    image_id = _stem(rec.get(args.image_key))
                    want = _norm((rec.get("instructions") or [""])[0])
                    matched = False
                    for h in hash_map.get(image_id, []):
                        got = hash_index.get(h)
                        if not got:
                            continue
                        pngs, instruction, is_mt = got
                        if is_mt:
                            continue          # multi-turn 那批图本身是错的
                        if not want or _norm(instruction) != want:
                            continue          # 同源图，但不是这个编辑
                        for p in pngs:
                            cands.append(("source_hash", p))
                        matched = True
                    if matched:
                        per_subset[subset]["source_hash"] += 1

                # --- 3. 去重：已经迁过的不迁第二遍 ---
                fresh = [(k, p) for k, p in cands if str(p) not in done_srcs]
                if not fresh:
                    if cands:
                        stat["already_migrated"] += 1
                    else:
                        stat["nothing_to_migrate"] += 1
                    continue

                # --- 4. 编号：从当前最大往后接，绝不覆盖已有的 ---
                nxt = (max(used) + 1) if used else 1
                for kind, src in fresh:
                    plans.append({
                        "uid": uid, "subset": subset, "kind": kind,
                        "src": str(src),
                        "dst": str(uid_dir / "gen{0}.png".format(nxt)),
                        "gen": "gen{0}".format(nxt),
                    })
                    used.add(nxt)
                    nxt += 1
                stat["records_with_new"] += 1
                stat["images"] += len(fresh)

    # ---- multi-turn 旧 uid 目录（要删的那批）----
    to_delete = []
    if args.delete_multi_turn_old_uid:
        mt_png = (pool_root / "multi-turn" / "attempts" / "generator" / args.generator
                  / "round0" / "png")
        if mt_png.is_dir():
            for d in sorted(mt_png.iterdir()):
                if d.is_dir() and OLD_UID_RE.fullmatch(d.name):
                    to_delete.append(d)

    # ---- 报告 ----
    print("\n" + "=" * 70)
    print("上游记录 %d 条" % stat["records"])
    print("=" * 70)
    for sub in sorted(per_subset):
        c = per_subset[sub]
        print("  [%s] %d 条" % (sub, c["records"]))
        print("      数据集自带 A'  命中 %6d   池子里没有 %5d   记录里没 ref %5d"
              % (c["edited_ref"], c["edited_ref_miss"], c["edited_ref_noref"]))
        print("      旧 uid 生成图  命中 %6d" % c["source_hash"])
        if c["had_images"]:
            print("      目录里本来就有图 %d 个（一张不动，迁入的往后接）" % c["had_images"])
    print("-" * 70)
    print("  要迁入 %d 张图，覆盖 %d 条记录" % (stat["images"], stat["records_with_new"]))
    kinds = Counter(p["kind"] for p in plans)
    for k, v in kinds.most_common():
        print("      %-12s %6d 张" % (k, v))
    if stat["already_migrated"]:
        print("  已经迁过、这次跳过: %d 条" % stat["already_migrated"])
    if stat["nothing_to_migrate"]:
        print("  一张图都没找到    : %d 条" % stat["nothing_to_migrate"])
    if args.delete_multi_turn_old_uid:
        n = sum(len(list(d.glob("gen*.png"))) for d in to_delete)
        print("-" * 70)
        print("  要删 multi-turn 旧 uid 目录: %d 个 / %d 张 png" % (len(to_delete), n))

    # ---- 写映射表（dry-run 也写，方便先看再决定）----
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as f:
        for p in plans:
            f.write(json.dumps({**p, "action": "migrate", "mode": args.mode},
                               ensure_ascii=False) + "\n")
        for d in to_delete:
            f.write(json.dumps({"action": "delete", "src": str(d),
                                "reason": "multi_turn_old_uid"}, ensure_ascii=False) + "\n")
    log.info("映射表（原地址 → 目标地址）→ %s", args.report)

    if not args.apply:
        print("\n[dry-run] 一个文件都没动。确认数字可以接受，再加 --apply。")
        return 0

    # ---- 真迁 ----
    by_uid = defaultdict(list)
    for p in plans:
        by_uid[(p["subset"], p["uid"])].append(p)

    n_ok = n_skip = 0
    for (subset, uid), items in by_uid.items():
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
                os.link(str(src), str(dst))     # 同一个文件系统，不占额外空间
            elif args.mode == "move":
                shutil.move(str(src), str(dst))
            else:
                shutil.copy2(str(src), str(dst))
            sources[p["gen"]] = {"kind": p["kind"], "src": p["src"]}
            n_ok += 1
        with open(uid_dir / SOURCES_FILE, "w", encoding="utf-8") as f:
            json.dump(sources, f, ensure_ascii=False, indent=2)

    log.info("迁移完成：%d 张成功，%d 张跳过。方式=%s", n_ok, n_skip, args.mode)
    if args.mode == "link":
        log.info("硬链接：没占额外空间，原图和新路径是同一份数据，删哪边另一边都还在。")
    elif args.mode == "copy":
        log.info("原图还在原地。等 01 真跑一轮确认捡得到，再照 %s 删原地址。", args.report)

    # ---- 真删 ----
    if to_delete:
        n_del = 0
        for d in to_delete:
            shutil.rmtree(str(d))
            n_del += 1
        log.info("删掉 multi-turn 旧 uid 目录 %d 个", n_del)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())