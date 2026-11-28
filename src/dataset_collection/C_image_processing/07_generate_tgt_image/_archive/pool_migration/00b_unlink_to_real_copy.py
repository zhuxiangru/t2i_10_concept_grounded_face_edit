# encoding=utf-8
"""把 00 用硬链接迁进去的图，改成各自独立的实体副本。

00 一开始默认 --mode link（同一个文件系统，不占空间）。硬链接是同一份数据的
两个名字，跟副本的差别在于：

    改动/截断任一个名字下的内容，另一个也跟着变（同一个 inode）
    删掉任一个名字，另一个还在（这点和副本一样）

不想留这层耦合，就用这个脚本换成实体副本。做法是逐个文件：

    dst → 同目录 tmp（copy2，新 inode）→ os.replace(tmp, dst)

`os.replace` 是原子的，所以 dst 这个路径任何时刻都指着一份完整的图，中途断了
重跑即可（已经是独立副本的会跳过，看 st_nlink）。换完源图那边完全不受影响。

用法（默认 dry-run）：

    python3 _archive/pool_migration/00b_unlink_to_real_copy.py \\
        --report outputs/00_migrate_pool_uid/pico-banana-400k/migration.jsonl

    # 看完占用估算，再真跑
    python3 _archive/pool_migration/00b_unlink_to_real_copy.py --report ... --apply
"""

import argparse
import hashlib
import json
import logging
import os
import random
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def md5(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def unlink_one(dst):
    """把 dst 换成独立副本。返回 (状态, 字节数)。"""
    dst = Path(dst)
    try:
        st = dst.stat()
    except FileNotFoundError:
        return "missing", 0
    if st.st_nlink <= 1:
        return "already_copy", st.st_size          # 早就是独立副本了

    tmp = dst.with_name(dst.name + ".tmp_unlink")
    try:
        shutil.copy2(str(dst), str(tmp))
        if tmp.stat().st_size != st.st_size:       # 复制没写全，别拿去顶替
            tmp.unlink()
            return "size_mismatch", 0
        os.replace(str(tmp), str(dst))             # 原子替换，dst 路径不会出现空窗
        return "converted", st.st_size
    except Exception as e:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        log.warning("%s 转换失败：%s", dst, e)
        return "error", 0


def main():
    ap = argparse.ArgumentParser(description="把 00 迁进去的硬链接换成实体副本")
    ap.add_argument("--report", required=True, nargs="+",
                    help="00 写出的 migration.jsonl，可给多个")
    ap.add_argument("--apply", action="store_true", help="真的换。不给就只估算")
    ap.add_argument("--workers", type=int, default=8, help="并发数（NFS 上多开几个快些）")
    ap.add_argument("--verify_sample", type=int, default=300,
                    help="换完抽这么多张，逐字节校验内容和源图一致")
    args = ap.parse_args()

    # ---- 收集目标 ----
    rows = []
    for rp in args.report:
        with open(rp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("action") == "migrate" and r.get("mode") == "link":
                    rows.append(r)
    log.info("报告里 link 方式迁入的目标: %d 个", len(rows))
    if not rows:
        log.info("没有需要转换的。")
        return 0

    # ---- 估算 ----
    need = 0
    n_link = n_already = n_missing = 0
    for r in rows:
        try:
            st = os.stat(r["dst"])
        except FileNotFoundError:
            n_missing += 1
            continue
        if st.st_nlink > 1:
            n_link += 1
            need += st.st_size
        else:
            n_already += 1
    free = shutil.disk_usage(Path(rows[0]["dst"]).parent).free

    print("\n" + "=" * 66)
    print("还是硬链接、要转成副本 : %d 个 / %.1f GB" % (n_link, need / 1024 ** 3))
    print("已经是独立副本、跳过   : %d 个" % n_already)
    if n_missing:
        print("目标不见了             : %d 个" % n_missing)
    print("盘上可用               : %.1f GB" % (free / 1024 ** 3))
    print("转完剩余               : %.1f GB" % ((free - need) / 1024 ** 3))
    print("=" * 66)

    if need >= free:
        log.error("空间不够，不动。")
        return 1
    if not args.apply:
        print("\n[dry-run] 一个文件都没动。确认可以，再加 --apply。")
        return 0

    # ---- 转换 ----
    stat = Counter()
    done_bytes = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(unlink_one, r["dst"]): r for r in rows}
        for i, fu in enumerate(as_completed(futs), 1):
            s, nbytes = fu.result()
            stat[s] += 1
            if s == "converted":
                done_bytes += nbytes
            if i % 5000 == 0:
                log.info("进度 %d/%d，已转 %.1f GB", i, len(rows), done_bytes / 1024 ** 3)

    print("\n" + "-" * 66)
    for k, v in stat.most_common():
        print("  %-16s %d" % (k, v))
    print("  实际写出 %.1f GB" % (done_bytes / 1024 ** 3))

    # ---- 校验：nlink 归 1，且内容和源图逐字节一致 ----
    still = [r for r in rows if os.path.exists(r["dst"]) and os.stat(r["dst"]).st_nlink > 1]
    print("\n  仍是硬链接的: %d 个（应为 0）" % len(still))

    sample = random.Random(0).sample(rows, min(args.verify_sample, len(rows)))
    bad_hash, bad_ino = [], []
    for r in sample:
        if not (os.path.exists(r["dst"]) and os.path.exists(r["src"])):
            continue
        if os.stat(r["dst"]).st_ino == os.stat(r["src"]).st_ino:
            bad_ino.append(r["dst"])
        if md5(r["dst"]) != md5(r["src"]):
            bad_hash.append(r["dst"])
    print("  抽样 %d 张：inode 仍与源相同 %d（应为 0），内容与源不一致 %d（应为 0）"
          % (len(sample), len(bad_ino), len(bad_hash)))
    for p in (bad_ino + bad_hash)[:5]:
        print("     ✗", p)

    ok = not still and not bad_ino and not bad_hash and not stat["error"] and not stat["size_mismatch"]
    print("\n  " + ("✓ 全部是独立副本，内容与源图一致。" if ok
                    else "✗ 有没过的项，见上面。"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())