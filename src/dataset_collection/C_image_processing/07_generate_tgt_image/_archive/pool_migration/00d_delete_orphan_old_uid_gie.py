# encoding=utf-8
"""gie 版：删掉池子里剩下的、**没有新 uid 对应位置**的旧 uid 图。

pico 版是 `00d_delete_orphan_old_uid.py`，**那个不要改**。除了池子形状不同，
删的**粒度**也不一样：

    pico: 旧 uid 是**目录名** pico_<hex>/，一个目录多张 gen<N>.png → 整个目录 rmtree
    gie : 旧 uid 是**文件名** gie_<hex>.png，平铺一 uid 一张          → 逐个文件 remove

  路径层数也不同：pico 是 <池子>/<子集>/attempts/...，gie 是
  <池子>/<子集>/<操作类型>/attempts/...，而且子集本身可能是两层
  （omniedit/complex）也可能是一层（ultraedit）—— 所以不写死路径，直接找所有
  round0/png 目录。

跟 `00c_verify_and_delete_old_uid_gie.py` 的区别**很重要**：

    00c 删的是「新位置已有一份 md5 一致的副本」那些 —— 删了不丢数据
    这个脚本删的是「压根没有新位置」那些 —— **删了就没了，不可逆**

这批图为什么没有新位置：`manifests/source_manifest.jsonl` 里配不到新 uid。实测
25284 张能配上、2605 张配不上，配不上的分三种（都在 load_uid_map 的统计里）：
旧 uid 只挂着 old 没有 new（old=1 new=0 共 11201 组、old=2 new=0 共 399 组）、
或者同一 subset 内新旧数量不等配不出来（old=1 new=2 共 328 组）。除非上游重新
发一版 manifest 把对应关系补上，它们不会有新位置。

安全兜底（四道，任何一道不过就跳过那个文件）：
  1. 文件名必须是 `gie_<16位hex>.png`，新 uid 目录里的 gen<N>.png 一律不碰
  2. 文件必须在 --pool_root 底下（resolve 后再比，防软链接绕出去）
  3. 文件**不能出现在 --report 的 src 列里** —— 那些是 00c 的活儿（有副本，
     该走 md5 核对那条路），不该在这里删
  4. 文件**不能出现在 --report 的 dst 列里** —— 那是迁移的目标，属于新位置

删之前把完整清单（每个文件的路径、字节数）写进 --out，事后要对账、要知道丢了
什么，看它。默认 dry-run。

注意：`all.jsonl` 一概不动。它同时记着迁走的和这批孤儿的 uid，没法整份删掉，
留着也不占空间（59 份合计几十 MB）。

用法：

    # 先出清单
    python3 _archive/pool_migration/00d_delete_orphan_old_uid_gie.py \\
        --pool_root .../data/generated_image_pool/gpt-image-1_5m \\
        --report outputs/00_migrate_pool_uid/gpt-image-1_5m/migration.jsonl \\
        --out outputs/00_migrate_pool_uid/gpt-image-1_5m/deleted_orphan_old_uid.jsonl

    # 看过清单，再真删（不可逆）
    ... --apply
"""

import argparse
import json
import logging
import os
import re
from collections import Counter
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 比的是**文件名主干**（gie 平铺存放），不是父目录名
OLD_UID_RE = re.compile(r"gie_[0-9a-f]{16}$")


def main():
    ap = argparse.ArgumentParser(
        description="gie：删掉没有新 uid 对应位置的旧 uid 图（不可逆）")
    ap.add_argument("--pool_root", required=True)
    ap.add_argument("--report", nargs="*", default=[],
                    help="00_migrate_pool_uid_gie.py 的 migration.jsonl，"
                         "用来确认不会删到迁移的源和目标")
    ap.add_argument("--out", required=True, help="删除清单写到这个 jsonl")
    ap.add_argument("--apply", action="store_true", help="真删。不给就只出清单")
    args = ap.parse_args()

    pool_root = Path(args.pool_root).resolve()

    # 迁移计划里的源和目标，两边都不能碰
    planned_src = set()
    planned_dst = set()
    for rp in args.report:
        with open(rp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("action") != "migrate":
                    continue
                if r.get("src"):
                    planned_src.add(r["src"])
                if r.get("dst"):
                    planned_dst.add(r["dst"])
    log.info("报告里迁移的源 %d 个、目标 %d 个（这些都不会被删）",
             len(planned_src), len(planned_dst))

    victims, skipped = [], []
    n_scan = 0
    for png_dir in sorted(pool_root.rglob("png")):
        if not png_dir.is_dir():
            continue
        # 只看 round0 那一支；loop 是 03 生成的，不在这里处理
        if png_dir.parent.name != "round0":
            continue
        for p in sorted(png_dir.glob("*.png")):
            n_scan += 1
            if not OLD_UID_RE.fullmatch(p.stem):          # 兜底 1
                continue
            try:
                p.resolve().relative_to(pool_root)         # 兜底 2
            except ValueError:
                skipped.append((str(p), "不在 pool_root 底下"))
                continue
            sp = str(p)
            if sp in planned_src:                          # 兜底 3
                skipped.append((sp, "是迁移的源（有副本，该走 00c）"))
                continue
            if sp in planned_dst:                          # 兜底 4
                skipped.append((sp, "是迁移的目标（新位置）"))
                continue
            try:
                size = p.stat().st_size
            except OSError as e:
                skipped.append((sp, "stat 失败: %s" % e))
                continue
            rel = p.relative_to(pool_root)
            # <子集…>/<操作类型>/attempts/generator/<gen>/round0/png/<file>
            # 去掉尾部 6 段就是「子集/操作类型」（子集一到两层都对）
            group = "/".join(rel.parts[:-6]) if len(rel.parts) > 6 else "?"
            victims.append({"path": sp, "bytes": size, "group": group})

    n_bytes = sum(v["bytes"] for v in victims)

    print("\n" + "=" * 68)
    print("要删的孤儿旧 uid 图: %d 张 / %.2f GB   （扫过 %d 个 png）"
          % (len(victims), n_bytes / 1024 ** 3, n_scan))
    print("=" * 68)
    per = Counter()
    for v in victims:
        per[v["group"]] += 1
    for k in sorted(per):
        print("    %-40s %5d 张" % (k, per[k]))
    if skipped:
        print("-" * 68)
        print("跳过（兜底拦下）: %d 个" % len(skipped))
        reasons = Counter(why for _, why in skipped)
        for why, n in reasons.most_common():
            print("    %-44s %d" % (why, n))
    print("=" * 68)
    print("⚠ 这批没有任何副本，删了不可逆。清单见 --out。")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for v in victims:
            f.write(json.dumps({**v, "deleted": bool(args.apply),
                                "reason": "no_new_uid_counterpart"},
                               ensure_ascii=False) + "\n")
    log.info("删除清单 → %s", args.out)

    if not args.apply:
        print("\n[dry-run] 一个文件都没删。确认可以，再加 --apply。")
        return 0

    n_ok = n_err = 0
    touched = set()
    for v in victims:
        try:
            os.remove(v["path"])
            touched.add(Path(v["path"]).parent)
            n_ok += 1
        except OSError as e:
            log.warning("删不掉 %s：%s", v["path"], e)
            n_err += 1
    log.info("删掉 %d 张（失败 %d），腾出约 %.2f GB", n_ok, n_err, n_bytes / 1024 ** 3)

    # 空掉的 png 目录顺手收掉（非空的留着 —— 里头还有别的图）
    n_rmdir = 0
    for d in touched:
        try:
            if not any(d.iterdir()):
                d.rmdir()
                n_rmdir += 1
        except OSError:
            pass
    log.info("清掉空的 png 目录 %d 个", n_rmdir)
    log.info("这批没有副本，已不可恢复。清单在 %s", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())