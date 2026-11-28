"""ImgEdit 全子集离线回写、逐条验证和 A/B 对账；无网络调用。"""
import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COARSE = ROOT.parent.parent
PROJECT = next(p for p in ROOT.parents if (p / "data/source_image_download").is_dir())
A02 = COARSE / "A_ingest_and_format/02_unified_parser"
B03 = ROOT.parent / "03_filter_instruction_rule"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from extract_unique import instruction_key
from src.taxonomy import validate_label


def rows(path):
    with path.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def catalog():
    # Read the parser's actual exclusion policy without importing a second src package.
    tree = ast.parse((A02 / "src/parsers/imgedit_parser.py").read_text())
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ImgEditParser")
    node = next(n.value for n in klass.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "SKIP_EDIT_TYPES" for t in n.targets))
    excluded = set(ast.literal_eval(node.args[0]))
    import pyarrow.parquet as pq
    raw, files = Counter(), Counter()
    for p in sorted((PROJECT / "data/source_image_download/imgedit_download/data/parquet").glob("*.parquet")):
        name = re.sub(r"_part\d+$", "", p.stem)
        raw[name] += pq.ParquetFile(p).metadata.num_rows
        files[name] += 1
    if not raw:
        raise RuntimeError("没有找到 ImgEdit parquet")
    return raw, files, excluded


def save(report, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 1 if report.get("problems") else 0


def audit():
    raw, files, excluded = catalog()
    report = {"date": datetime.now(timezone.utc).isoformat(), "raw_files": sum(files.values()),
              "raw_records": sum(raw.values()), "subsets": {}, "problems": [],
              "scope": "A01 schema sampling; A02 parsing; B03 rules; B04 keep/pending semantic labels"}
    def read(path):
        return json.loads(path.read_text()) if path.exists() else None
    for name, total in sorted(raw.items()):
        leaf = Path("outputs/imgedit/imgedit") / name
        a = read(A02 / leaf / "stats.json")
        b = read(B03 / leaf / "hc_stats.json")
        c = read(ROOT / leaf / "hc_labeled.jsonl.stats.json")
        item = {"raw_records": total, "parquet_files": files[name], "excluded_by_parser": name in excluded,
                "A02_records": a["records"] if a else None,
                "B03_records": b["total_records"] if b else None,
                "B03_routes": b["verdicts"] if b else None, "B04": c}
        issues = []
        if name in excluded:
            item["status"] = "excluded_by_parser"
            if a or b or c:
                issues.append("excluded subset has outputs")
        else:
            if not a or a["records"] != total:
                issues.append("A02/raw mismatch")
            if not b or b["total_records"] != total:
                issues.append("B03/raw mismatch")
            expected = sum((b or {}).get("verdicts", {}).get(k, 0) for k in ("keep", "pending"))
            if not c or c["records"] != expected:
                issues.append("B04 candidate coverage mismatch")
            if c and (c["missing"] or c["labeled"] != c["records"]):
                issues.append("B04 missing labels")
            item["status"] = "incomplete" if issues else "complete"
        report["problems"].extend(name + ": " + x for x in issues)
        report["subsets"][name] = item
    report["B04_totals"] = {k: sum((v["B04"] or {}).get(k, 0) for v in report["subsets"].values())
                            for k in ("records", "labeled", "missing", "is_human_centric_true")}
    return report


def verify():
    raw, _, excluded = catalog()
    report = {"subsets": {}, "problems": []}
    seen = set()
    for name in sorted(set(raw) - excluded):
        try:
            out = ROOT / "outputs/imgedit/imgedit" / name
            incoming = B03 / "outputs/imgedit/imgedit" / name
            inputs = [incoming / f for f in ("hc_pending.jsonl", "hc_keep.jsonl") if (incoming / f).exists()]
            if not inputs:
                raise ValueError("no B03 input")
            labels = {}
            for row in rows(out / "llm_labeled.jsonl"):
                if row.get("_error") or validate_label(row.get("label") or {}):
                    raise ValueError("invalid/error label")
                if row["instruction"] in labels:
                    raise ValueError("duplicate label key")
                labels[row["instruction"]] = row["label"]
            unique = [r["instruction"] for r in rows(out / "unique_instructions.jsonl")]
            if len(unique) != len(set(unique)) or set(unique) != set(labels):
                raise ValueError("unique/label coverage mismatch")
            count = Counter()
            input_keys = set()
            before_rows = itertools.chain.from_iterable(rows(p) for p in inputs)
            for before, after in itertools.zip_longest(before_rows, rows(out / "hc_labeled.jsonl")):
                if before is None or after is None:
                    raise ValueError("row count mismatch")
                if any(after.get(k) != v for k, v in before.items()):
                    raise ValueError("original field changed: " + before["uid"])
                key = instruction_key(before)
                input_keys.add(key)
                if after.get("llm_label_missing") or key not in labels or after.get("label") != labels[key]:
                    raise ValueError("missing/incorrect label mapping")
                if after["uid"] in seen:
                    raise ValueError("duplicate UID: " + after["uid"])
                seen.add(after["uid"])
                count["records"] += 1
                count["is_human_centric_true"] += int(after["label"]["is_human_centric"])
            if input_keys != set(unique):
                raise ValueError("B03/unique coverage mismatch")
            stats = json.loads((out / "hc_labeled.jsonl.stats.json").read_text())
            if (stats["records"] != count["records"] or stats["labeled"] != count["records"]
                    or stats["missing"] != 0 or stats["is_human_centric_true"] != count["is_human_centric_true"]):
                raise ValueError("stats mismatch")
            report["subsets"][name] = dict(count, missing=0, unique_instructions=len(unique))
            print("[verify] " + name + ": OK", flush=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report["problems"].append(name + ": " + str(exc))
    return report


def checkpoint():
    # Use original compaction and label application. No hardcoded quota diagnosis,
    # fixed record counts, dated README edits, or relabeling into another engine's cache.
    from src.runner import compact_output_file
    raw, _, excluded = catalog()
    jobs = []
    for name in sorted(set(raw) - excluded):
        out = ROOT / "outputs/imgedit/imgedit" / name
        incoming = B03 / "outputs/imgedit/imgedit" / name
        labels = out / "llm_labeled.jsonl"
        inputs = [incoming / f for f in ("hc_pending.jsonl", "hc_keep.jsonl") if (incoming / f).exists()]
        if not inputs or not labels.is_file():
            raise RuntimeError("缺少输入/标注文件: " + name)
        jobs.append((out, labels, inputs))
    for out, labels, inputs in jobs:
        compact_output_file(str(labels))
        subprocess.run([sys.executable, "-B", "-u", str(ROOT / "scripts/apply_labels.py"),
                        "--labels", str(labels), "--records", *map(str, inputs),
                        "--output", str(out / "hc_labeled.jsonl")], check=True)
    return audit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "verify", "checkpoint"))
    parser.add_argument("--output", type=Path, help="报告输出路径，默认 B/04 outputs/imgedit 下")
    args = parser.parse_args()
    report = {"audit": audit, "verify": verify, "checkpoint": checkpoint}[args.mode]()
    filename = "verification.json" if args.mode == "verify" else "ab_coverage.json"
    return save(report, args.output or ROOT / "outputs/imgedit" / filename)


if __name__ == "__main__":
    sys.exit(main())
