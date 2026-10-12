# encoding=utf-8
"""删掉池子里剩下的、**没有新 uid 对应位置**的旧 uid 图。

跟 `00c_verify_and_delete_old_uid.py` 的区别很重要：

    00c 删的是「新位置已有一份 md5 一致的副本」那些 —— 删了不丢数据
    这个脚本删的是「压根没有新位置」那些 —— **删了就没了，不可逆**

这批图为什么没有新位置（两类，都跟指令写法无关）：

  1426 张  源图没进上游。06 的输入是 05 筛过的，这些源照片被 05 的清晰度/美学
           门槛挡掉了，上游 79124 条记录里按 ImageID 查 0 条命中 —— 没有记录就
           没有新 uid。除非 05 阈值放宽重跑，它们不会重新出现。
   214 张  同源图但是另一个编辑。hash 对上的只是「同一张照片」；池子里那条指令
           和上游那条是完全不同的编辑任务（试过放宽到 instructions 任意一条、
           summarized_text、source_info.text、压大小写标点，四档命中全为 0）。

安全兜底（三道，任何一道不过就跳过那个目录）：
  1. 目录名必须是 `pico_<16位hex>`（2026-06 那批的命名），新 uid 目录一律不碰
  2. 目录必须在 --pool_root 底下（resolve 后再比，防软链接绕出去）
  3. 目录里的 png 不能出现在 --report 的 dst 列里（那是迁移的目标，属于新位置）

删之前把完整清单（每个文件的路径、字节数）写进 --out，事后要对账、要知道丢了
什么，看它。默认 dry-run。
"""

import argparse
import json
import logging
import os
import re
import shutil
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

OLD_UID_RE = re.compile(r"pico_[0-9a-f]{16}$")


def main():
    ap = argparse.ArgumentParser(description="删掉没有新 uid 对应位置的旧 uid 图（不可逆）")
    ap.add_argument("--pool_root", required=True)
    ap.add_argument("--report", nargs="*", default=[],
                    help="00 的 migration.jsonl，用来确认不会删到迁移目标")
    ap.add_argument("--generator", default="gpt-image-2")
    ap.add_argument("--out", required=True, help="删除清单写到这个 jsonl")
    ap.add_argument("--apply", action="store_true", help="真删。不给就只出清单")
    args = ap.parse_args()

    pool_root = Path(args.pool_root).resolve()

    # 迁移目标（dst）集合 —— 这些是新位置，绝不能删
    dsts = set()
    for rp in args.report:
        with open(rp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("action") == "migrate" and r.get("dst"):
                    dsts.add(r["dst"])
    log.info("报告里的迁移目标 %d 个（这些不会被删）", len(dsts))

    victims, skipped = [], []
    for sub in sorted(p.name for p in pool_root.iterdir() if p.is_dir()):
        png_root = pool_root / sub / "attempts" / "generator" / args.generator / "round0" / "png"
        if not png_root.is_dir():
            continue
        for d in sorted(png_root.iterdir()):
            if not d.is_dir():
                continue
            if not OLD_UID_RE.fullmatch(d.name):          # 兜底 1
                continue
            try:
                d.resolve().relative_to(pool_root)         # 兜底 2
            except ValueError:
                skipped.append((str(d), "不在 pool_root 底下"))
                continue
            files = sorted(p for p in d.iterdir() if p.is_file())
            hit = [str(p) for p in files if str(p) in dsts]
            if hit:                                        # 兜底 3
                skipped.append((str(d), "目录里有迁移目标 %s" % hit[0]))
                continue
            victims.append({
                "dir": str(d), "subset": sub,
                "files": [{"path": str(p), "bytes": p.stat().st_size} for p in files],
            })

    n_files = sum(len(v["files"]) for v in victims)
    n_bytes = sum(f["bytes"] for v in victims for f in v["files"])

    print("\n" + "=" * 68)
    print("要删的旧 uid 目录: %d 个 / %d 个文件 / %.2f GB"
          % (len(victims), n_files, n_bytes / 1024 ** 3))
    per = {}
    for v in victims:
        per[v["subset"]] = per.get(v["subset"], 0) + len(v["files"])
    for k in sorted(per):
        print("    %-12s %d 张" % (k, per[k]))
    if skipped:
        print("跳过（兜底拦下）: %d 个" % len(skipped))
        for s, why in skipped[:5]:
            print("    %s ← %s" % (s, why))
    print("=" * 68)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for v in victims:
            f.write(json.dumps({**v, "deleted": bool(args.apply),
                                "reason": "no_new_uid_counterpart"},
                               ensure_ascii=False) + "\n")
    log.info("删除清单 → %s", args.out)

    if not args.apply:
        print("\n[dry-run] 一个文件都没删。")
        return 0

    n_ok = n_err = 0
    for v in victims:
        try:
            shutil.rmtree(v["dir"])
            n_ok += 1
        except OSError as e:
            log.warning("删不掉 %s：%s", v["dir"], e)
            n_err += 1
    log.info("删掉 %d 个目录（失败 %d），腾出约 %.2f GB",
             n_ok, n_err, n_bytes / 1024 ** 3)
    log.info("这批没有副本，已不可恢复。清单在 %s", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())