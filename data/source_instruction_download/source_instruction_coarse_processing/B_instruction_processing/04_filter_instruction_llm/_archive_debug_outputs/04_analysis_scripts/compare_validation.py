#!/usr/bin/env python3
# encoding=utf-8
"""验证轮对拍：两个模型在同一批指令上的一致性与分布。

看四个东西（都与「体系合不合理」直接相关，不看数据分布是否均衡）：
  1. schema 合规：降级率、错误率
  2. 两模型一致率：按 part / operation 分别算；某两类互相串得多 = 那条边界没写清
  3. other_human / aspect=null 占比：高 = 类目覆盖不够
  4. 混淆对：具体是哪两类在打架
"""

import collections
import json
import sys


def load(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        rec = json.loads(line)
        if rec.get("_error") or not rec.get("label"):
            continue
        out[rec["instruction"]] = rec["label"]
    return out


def part_set(label):
    return frozenset(e.get("part") for e in label.get("edits") or [])


def main():
    a_path, b_path = sys.argv[1], sys.argv[2]
    a_name, b_name = sys.argv[3], sys.argv[4]
    A, B = load(a_path), load(b_path)
    common = sorted(set(A) & set(B))
    print("共同指令 {0:,} 条（{1} {2:,} / {3} {4:,}）".format(
        len(common), a_name, len(A), b_name, len(B)))

    for name, data in ((a_name, A), (b_name, B)):
        parts = collections.Counter()
        nul = 0
        n_edits = 0
        hc = 0
        for label in data.values():
            if label.get("is_human_centric"):
                hc += 1
            for e in label.get("edits") or []:
                n_edits += 1
                parts[e.get("part")] += 1
                if e.get("aspect") is None:
                    nul += 1
        print("\n── {0} ──".format(name))
        print("  is_human_centric=true : {0:.1f}%".format(100 * hc / len(data)))
        print("  编辑总数 {0:,}（平均每条 {1:.2f} 个）".format(n_edits, n_edits / len(data)))
        print("  aspect=null : {0:.1f}%".format(100 * nul / n_edits if n_edits else 0))
        print("  part 分布:")
        for k, v in parts.most_common():
            print("    {0:14} {1:>5}  {2:5.1f}%".format(str(k), v, 100 * v / n_edits))

    # ---- 一致性 ----
    same_hc = sum(1 for k in common
                  if A[k].get("is_human_centric") == B[k].get("is_human_centric"))
    same_pc = sum(1 for k in common
                  if A[k].get("person_count") == B[k].get("person_count"))
    same_parts = sum(1 for k in common if part_set(A[k]) == part_set(B[k]))
    jacc = []
    for k in common:
        pa, pb = part_set(A[k]), part_set(B[k])
        if pa or pb:
            jacc.append(len(pa & pb) / len(pa | pb))
    same_n = sum(1 for k in common
                 if len(A[k].get("edits") or []) == len(B[k].get("edits") or []))

    print("\n── 两模型一致率（{0:,} 条共同指令）──".format(len(common)))
    print("  is_human_centric 完全一致 : {0:5.1f}%".format(100 * same_hc / len(common)))
    print("  person_count     完全一致 : {0:5.1f}%".format(100 * same_pc / len(common)))
    print("  part 集合        完全一致 : {0:5.1f}%".format(100 * same_parts / len(common)))
    print("  part 集合 Jaccard 均值    : {0:5.1f}%".format(
        100 * sum(jacc) / len(jacc) if jacc else 0))
    print("  编辑条数         一致     : {0:5.1f}%".format(100 * same_n / len(common)))

    # ---- 混淆对：一方有、另一方没有的 part ----
    conf = collections.Counter()
    for k in common:
        pa, pb = part_set(A[k]), part_set(B[k])
        for only_a in pa - pb:
            for only_b in pb - pa:
                conf[tuple(sorted((only_a, only_b)))] += 1
    print("\n── 最常打架的 part 对（说明边界没写清）──")
    for (x, y), v in conf.most_common(8):
        print("    {0:12} <-> {1:12}  {2}".format(str(x), str(y), v))

    # ---- 分歧样例 ----
    print("\n── 分歧样例 ──")
    n = 0
    for k in common:
        pa, pb = part_set(A[k]), part_set(B[k])
        if pa != pb and n < 5:
            n += 1
            print("  {0}".format(k[:96]))
            print("    {0:8}: {1}".format(a_name, sorted(x for x in pa)))
            print("    {0:8}: {1}".format(b_name, sorted(x for x in pb)))


if __name__ == "__main__":
    main()
