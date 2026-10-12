"""唯一权威 GT 加载器. 所有评测脚本从这里读 GT, 不再直接读 annotations_updated.json.

权威 GT: gt_registry/gt_authoritative.json (每个uid最后确认的verdict).
改 GT 流程见 gt_registry/README.md.
"""
import json
from pathlib import Path

_REGISTRY = Path(__file__).parent.parent / "gt_registry"
_AUTH = _REGISTRY / "gt_authoritative.json"

def load_authoritative_gt(include_nonbinary=False):
    """返回 {uid: verdict}. include_nonbinary=False 时只保留 pass/fail (剔除 delete/skip)."""
    d = json.load(_AUTH.open())
    gt = d["gt"]
    if include_nonbinary:
        return dict(gt)
    return {u: v for u, v in gt.items() if v in ("pass", "fail")}

def gt_meta():
    return json.load(_AUTH.open())["_meta"]

if __name__ == "__main__":
    gt = load_authoritative_gt()
    full = load_authoritative_gt(include_nonbinary=True)
    from collections import Counter
    print("权威GT (binary, pass/fail):", len(gt), dict(Counter(gt.values())))
    print("权威GT (全部):", len(full), dict(Counter(full.values())))
    print("meta:", gt_meta()["description"])
