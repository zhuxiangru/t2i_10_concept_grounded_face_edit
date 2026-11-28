# encoding=utf-8
"""逐张核对旧 uid 的图确实已经在新 uid 目录里，核对通过才删旧的那张。

00 迁移时 `kind == "source_hash"` 那批，源就在池子里的旧 uid 目录下：

    <池子>/<子集>/attempts/generator/gpt-image-2/round0/png/pico_<16位hex>/gen1.png
                                                            ^^^^^^^^^^^^^^^^ 旧命名空间

01 按 uid 拼路径找图，这套名字它一个都撞不上，所以留着纯占空间。但**删之前必须
一张一张确认新位置那份是好的**，不能只看文件在不在 —— 迁移中断、复制写半截、
编号算错都会让「存在」骗过检查。所以每张图都做：

    1. 目标存在、非空
    2. 目标和源**不是同一个 inode**（还是硬链接的话，删源等于什么都没省下，
       而且 00b 那步就没做完，不该往下走）
    3. 目标和源 **md5 全文一致** —— 唯一能证明「拷过去的确实是这张图」的检查
    4. 一个源可能对应多个目标（同一个编辑同时进了 sft 和 preference，各发一个
       uid）。**所有目标都过了才删源**，漏一个就留着

`--apply` 只删「4 条全过」的那些源。任何一条没过，源留在原地，报告里列出来。

没进迁移计划的旧 uid 图（源图没进上游 05 那 1426 张、同源图但另一个编辑那 214
张）**一张都不碰** —— 它们没有新位置，删了就没了。

用法（默认 dry-run，只核对不删）：

    python3 _archive/pool_migration/00c_verify_and_delete_old_uid.py \\
        --report outputs/00_migrate_pool_uid/pico-banana-400k/migration.jsonl \\
        --pool_root .../data/generated_image_pool/pico-banana-400k

    # 看完核对结果，再真删
    python3 _archive/pool_migration/00c_verify_and_delete_old_uid.py --report ... --pool_root ... --apply
"""

import argparse
import hashlib
import json
import logging
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# 只有目录名长这样才可能被删：pico_ + 16 位 hex（2026-06 那批的命名）
OLD_UID_RE = re.compile(r"pico_[0-9a-f]{16}$")


def md5(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def verify_one(src, dsts):
    """核对一个源的所有目标。返回 (src, 是否全过, 每个目标的结论)。"""
    details = []
    try:
        s_st = os.stat(src)
    except FileNotFoundError:
        return src, False, [("-", "源图已不在（可能上一轮删过了）")]
    if s_st.st_size <= 0:
        return src, False, [("-", "源图是空文件，不敢当依据")]

    s_md5 = None
    for d in dsts:
        try:
            d_st = os.stat(d)
        except FileNotFoundError:
            details.append((d, "目标不存在"))
            continue
        if d_st.st_size <= 0:
            details.append((d, "目标是空文件"))
            continue
        if d_st.st_ino == s_st.st_ino:
            details.append((d, "目标和源还是同一个 inode（硬链接没转成副本）"))
            continue
        if s_md5 is None:
            s_md5 = md5(src)
        if md5(d) != s_md5:
            details.append((d, "md5 和源不一致"))
            continue
        details.append((d, "ok"))

    ok = bool(details) and all(r == "ok" for _, r in details)
    return src, ok, details


def main():
    ap = argparse.ArgumentParser(
        description="逐张核对旧 uid 的图已在新 uid 目录里，通过才删旧的")
    ap.add_argument("--report", required=True, nargs="+",
                    help="00 写出的 migration.jsonl，可给多个")
    ap.add_argument("--pool_root", required=True,
                    help="池子根目录，用来兜底确认要删的路径真在池子里")
    ap.add_argument("--apply", action="store_true",
                    help="真删。不给就只核对出报告")
    ap.add_argument("--workers", type=int, default=12, help="并发数")
    ap.add_argument("--out", default=None,
                    help="核对结果写到哪（默认 <report 所在目录>/verify_old_uid.jsonl）")
    args = ap.parse_args()

    pool_root = Path(args.pool_root).resolve()

    # ---- 收集 source_hash 那批：一个源 → 它的所有目标 ----
    src_to_dsts = defaultdict(list)
    for rp in args.report:
        with open(rp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("action") == "migrate" and r.get("kind") == "source_hash":
                    src_to_dsts[r["src"]].append(r["dst"])

    log.info("迁移计划里旧 uid 的源图 %d 张，对应 %d 个目标",
             len(src_to_dsts), sum(len(v) for v in src_to_dsts.values()))
    if not src_to_dsts:
        log.info("没有要核对的。")
        return 0

    # ---- 兜底：要删的必须在池子里、父目录必须是旧 uid 格式 ----
    # 少了这一层，报告一旦有脏数据就可能删到新 uid 目录里的图。
    unsafe = []
    for src in list(src_to_dsts):
        p = Path(src)
        if not OLD_UID_RE.fullmatch(p.parent.name):
            unsafe.append((src, "父目录不是旧 uid 格式"))
            del src_to_dsts[src]
            continue
        try:
            p.resolve().relative_to(pool_root)
        except ValueError:
            unsafe.append((src, "不在 --pool_root 底下"))
            del src_to_dsts[src]
    if unsafe:
        log.warning("剔除 %d 条不安全的删除目标（下面列前 5 条）", len(unsafe))
        for s, why in unsafe[:5]:
            log.warning("   %s ← %s", s, why)

    # ---- 逐张核对 ----
    log.info("开始逐张核对（每张都读全文算 md5，比较慢）...")
    results = []
    stat = Counter()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(verify_one, s, d) for s, d in src_to_dsts.items()]
        for i, fu in enumerate(as_completed(futs), 1):
            src, ok, details = fu.result()
            results.append((src, ok, details))
            stat["pass" if ok else "fail"] += 1
            if i % 2000 == 0:
                log.info("进度 %d/%d，通过 %d，没过 %d",
                         i, len(futs), stat["pass"], stat["fail"])

    passed = [src for src, ok, _ in results if ok]
    failed = [(src, d) for src, ok, d in results if not ok]

    # ---- 顺带看看池子里还剩多少旧 uid 图没进过迁移计划（这些不能删）----
    planned = set(src_to_dsts)
    orphan_dirs = orphan_pngs = 0
    for sub in sorted(p.name for p in pool_root.iterdir() if p.is_dir()):
        png_root = (pool_root / sub / "attempts" / "generator" / "gpt-image-2"
                    / "round0" / "png")
        if not png_root.is_dir():
            continue
        for d in png_root.iterdir():
            if not (d.is_dir() and OLD_UID_RE.fullmatch(d.name)):
                continue
            pngs = [str(p) for p in d.glob("gen*.png")]
            extra = [p for p in pngs if p not in planned]
            if extra:
                orphan_dirs += 1
                orphan_pngs += len(extra)

    # ---- 报告 ----
    total_bytes = 0
    for src in passed:
        try:
            total_bytes += os.path.getsize(src)
        except OSError:
            pass

    print("\n" + "=" * 70)
    print("旧 uid 源图核对结果（4 项全过才算通过）")
    print("=" * 70)
    print("  核对了            : %d 张" % len(results))
    print("  通过、可以删      : %d 张 / %.1f GB" % (len(passed), total_bytes / 1024 ** 3))
    print("  没过、留在原地    : %d 张" % len(failed))
    for src, details in failed[:10]:
        print("     ✗ %s" % src)
        for d, why in details:
            if why != "ok":
                print("         %s ← %s" % (why, d))
    if len(failed) > 10:
        print("     ...还有 %d 条，详见 --out" % (len(failed) - 10))
    print("-" * 70)
    print("  另外：没进过迁移计划的旧 uid 图 %d 张（分布在 %d 个目录）"
          % (orphan_pngs, orphan_dirs))
    print("        这些没有新位置（源图没进上游、或同源图但是另一个编辑），**不删**")
    print("=" * 70)

    out = Path(args.out) if args.out else Path(args.report[0]).parent / "verify_old_uid.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for src, ok, details in results:
            f.write(json.dumps({
                "src": src, "verified": ok,
                "dsts": [{"dst": d, "result": why} for d, why in details],
                "deleted": bool(ok and args.apply),
            }, ensure_ascii=False) + "\n")
    log.info("逐条核对结果 → %s", out)

    if not args.apply:
        print("\n[dry-run] 一个文件都没删。确认可以，再加 --apply。")
        return 0

    # ---- 只删通过的 ----
    n_del = n_err = 0
    touched = set()
    for src in passed:
        try:
            os.remove(src)
            touched.add(Path(src).parent)
            n_del += 1
        except OSError as e:
            log.warning("删不掉 %s：%s", src, e)
            n_err += 1
    log.info("删掉旧 uid 源图 %d 张，失败 %d 张，腾出约 %.1f GB",
             n_del, n_err, total_bytes / 1024 ** 3)

    # ---- 空掉的旧 uid 目录顺手收掉（只删空目录，rmdir 非空会自己报错）----
    n_rmdir = 0
    for d in touched:
        try:
            if OLD_UID_RE.fullmatch(d.name) and not any(d.iterdir()):
                d.rmdir()
                n_rmdir += 1
        except OSError:
            pass
    log.info("清掉空的旧 uid 目录 %d 个（还有图的留着）", n_rmdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())