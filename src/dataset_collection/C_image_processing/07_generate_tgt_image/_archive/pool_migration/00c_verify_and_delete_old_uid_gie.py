# encoding=utf-8
"""gie 版：逐张 md5 核对旧 uid 的图确实已经在新 uid 目录里，核对通过才删旧的那张。

pico 版是 `00c_verify_and_delete_old_uid.py`，**那个不要改**。逻辑（四道核对、
只删全过的、默认 dry-run）完全照搬，差别只在池子形状：

    pico: <池子>/<子集>/attempts/generator/gpt-image-2/round0/png/pico_<hex>/gen1.png
                                                                  ^^^^^^^^^^^ 旧 uid 是**目录名**
    gie : <池子>/<子集>/<操作类型>/attempts/generator/gpt-image-2/round0/png/gie_<hex>.png
                       ^^^^^^^^^^^^ 多一层                              ^^^^^^^^^^^^^ 旧 uid 是**文件名**，平铺

  子集本身也多一层：pico 是 sft/preference/multi-turn 单层，gie 是 omniedit/complex
  这种两层（外加单层的 ultraedit）。所以 pico 版 00c:136 校验「父目录名是旧 uid」
  和 00c:171 拼「pool_root/<sub>/attempts/...」在 gie 上都不成立。

删的是什么：`00_migrate_pool_uid_gie.py` 迁移时 `kind == "source_hash"` 那批的**源**
—— 它们是池子内部搬家，迁完盘上就有两份完全相同的数据（--mode copy）。旧那份留着
纯占空间：01 按新 uid 拼路径找图（01:330），`gie_<16位hex>.png` 这套名字它一个都
撞不上，而且平铺存放连 gen<N>.png 的形状都不是（01:335 只扫 gen*.png）。

**但删之前必须一张一张确认新位置那份是好的**，不能只看文件在不在 —— 迁移中断、
复制写半截、编号算错都会让「存在」骗过检查。所以每张图都做：

    1. 目标存在、非空
    2. 目标和源**不是同一个 inode**（还是硬链接的话，删源等于什么都没省下）
    3. 目标和源 **md5 全文一致** —— 唯一能证明「拷过去的确实是这张图」的检查
    4. 一个源可能对应多个目标。**所有目标都过了才删源**，漏一个就留着

`--apply` 只删「4 条全过」的那些源。任何一条没过，源留在原地，报告里列出来。

没进迁移计划的旧 uid 图（配不到新 uid 那 2605 张）**一张都不碰** —— 它们没有新
位置，删了就没了。要删那批得另外确认，不在这个脚本的职责里。

用法（默认 dry-run，只核对不删）：

    python3 _archive/pool_migration/00c_verify_and_delete_old_uid_gie.py \\
        --report outputs/00_migrate_pool_uid/gpt-image-1_5m/migration.jsonl \\
        --pool_root .../data/generated_image_pool/gpt-image-1_5m

    # 看完核对结果，再真删
    python3 _archive/pool_migration/00c_verify_and_delete_old_uid_gie.py --report ... --pool_root ... --apply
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

# 只有文件名长这样才可能被删：gie_ + 16 位 hex（池子里那批的命名）。
# 注意 pico 版比的是**父目录名**，gie 平铺存放，比的是**文件名主干**。
OLD_UID_RE = re.compile(r"gie_[0-9a-f]{16}$")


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
            details.append((d, "目标和源还是同一个 inode（不是实体副本）"))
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
        description="gie：逐张 md5 核对旧 uid 的图已在新 uid 目录里，通过才删旧的")
    ap.add_argument("--report", required=True, nargs="+",
                    help="00_migrate_pool_uid_gie.py 写出的 migration.jsonl，可给多个")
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
    # edited_ref 那批的源在 gpt_image_1_5m_download/outputs/target_images/ 底下，
    # 是数据集自带的原始数据，**不在这个脚本的删除范围内**，只认 source_hash。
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

    # ---- 兜底：要删的必须在池子里、文件名必须是旧 uid 格式 ----
    # 少了这一层，报告一旦有脏数据就可能删到新 uid 目录里的图。
    unsafe = []
    for src in list(src_to_dsts):
        p = Path(src)
        if not OLD_UID_RE.fullmatch(p.stem):          # gie 比文件名，不是父目录名
            unsafe.append((src, "文件名不是旧 uid 格式"))
            del src_to_dsts[src]
            continue
        if p.suffix != ".png":
            unsafe.append((src, "不是 .png"))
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
    # gie 的 png 目录藏在 <子集>/<操作类型>/attempts/... 底下，子集本身还可能是
    # 两层（omniedit/complex），层数不固定 —— 直接找所有叫 png 的目录，比写死路径稳。
    planned = set(src_to_dsts)
    orphan_pngs = 0
    orphan_per = Counter()
    for png_dir in pool_root.rglob("png"):
        if not png_dir.is_dir():
            continue
        # 只看 round0 那一支（loop 是 03 的，另算）
        if png_dir.parent.name != "round0":
            continue
        for p in png_dir.glob("*.png"):
            if not OLD_UID_RE.fullmatch(p.stem):
                continue
            if str(p) in planned:
                continue
            orphan_pngs += 1
            try:
                rel = p.relative_to(pool_root)
                orphan_per["/".join(rel.parts[:-6])] += 1
            except (ValueError, IndexError):
                orphan_per["?"] += 1

    # ---- 报告 ----
    total_bytes = 0
    for src in passed:
        try:
            total_bytes += os.path.getsize(src)
        except OSError:
            pass

    print("\n" + "=" * 70)
    print("gie 旧 uid 源图核对结果（4 项全过才算通过）")
    print("=" * 70)
    print("  核对了            : %d 张" % len(results))
    print("  通过、可以删      : %d 张 / %.2f GB" % (len(passed), total_bytes / 1024 ** 3))
    print("  没过、留在原地    : %d 张" % len(failed))
    for src, details in failed[:10]:
        print("     ✗ %s" % src)
        for d, why in details:
            if why != "ok":
                print("         %s ← %s" % (why, d))
    if len(failed) > 10:
        print("     ...还有 %d 条，详见 --out" % (len(failed) - 10))
    print("-" * 70)
    print("  另外：没进过迁移计划的旧 uid 图 %d 张，**不删**" % orphan_pngs)
    print("        （配不到新 uid 的那批，没有新位置，删了就没了）")
    for k in sorted(orphan_per):
        print("        %-24s %d 张" % (k, orphan_per[k]))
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
    log.info("删掉旧 uid 源图 %d 张，失败 %d 张，腾出约 %.2f GB",
             n_del, n_err, total_bytes / 1024 ** 3)

    # ---- 空掉的 png 目录顺手收掉（只删空目录，rmdir 非空会自己报错）----
    # gie 是平铺的，png 目录里可能还有别的旧 uid 图（没进计划那批），非空就留着。
    n_rmdir = 0
    for d in touched:
        try:
            if not any(d.iterdir()):
                d.rmdir()
                n_rmdir += 1
        except OSError:
            pass
    log.info("清掉空的 png 目录 %d 个（还有图的留着）", n_rmdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())