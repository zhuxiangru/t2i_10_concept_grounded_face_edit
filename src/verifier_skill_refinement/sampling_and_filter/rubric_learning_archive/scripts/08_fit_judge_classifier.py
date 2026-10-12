#!/usr/bin/env python3
"""Fit a verdict classifier on top of round3 sub-dim sub-scores.

Inputs:
  --judge_in  rounds/round1/judge_round3.jsonl   (119 in-domain)
  --judge_ood rounds/round2/judge_round3.jsonl   (237 OOD)
  --ann_in    rounds/round0/annotations.json
  --ann_ood   rounds/round2/annotations.json
  --exclude   rounds/exclusion_list.json
  --out_dir   rounds/round1/

What it does:
  1. Builds a feature matrix per sample from the 22 sub-dim sub-scores plus
     PIL signals and a small set of derived/aggregate features.
  2. Fits four models on the in-domain set (5-fold stratified CV):
       - L1 logistic regression
       - L2 logistic regression
       - decision tree (max_leaf_nodes=8)
       - the current hand-coded round3 rule (pc<1.0<=2 AND worst>=0.4)
  3. Reports CV accuracy on in-domain and held-out accuracy on OOD.
  4. Dumps learned coefficients, the predicted-probability distribution,
     and suggested tier-slicing thresholds for auto-pass / middle / auto-fail.

Usage:
  python3 scripts/08_fit_judge_classifier.py \
      --judge_in  rounds/round1/judge_round3.jsonl \
      --judge_ood rounds/round2/judge_round3.jsonl \
      --ann_in    rounds/round0/annotations.json \
      --ann_ood   rounds/round2/annotations.json \
      --exclude   rounds/exclusion_list.json \
      --out_dir   rounds/round1/
"""
import argparse
import json
import os
from collections import Counter

import numpy as np


SUB_PREFIXES = (
    "C1_", "C2_", "C3_", "C4_", "C5_", "C6_", "C7_", "C8_",
    "P1_", "P2_", "P3_", "P4_", "P5_", "P6_",
    "R1_", "R2_", "R3_", "R4_",
    "T1_", "T2_", "T3_", "T4_",
)

CATEGORIES = {
    "compliance":   ("C1_", "C2_", "C3_", "C4_", "C5_", "C6_", "C7_", "C8_"),
    "preservation": ("P1_", "P2_", "P3_", "P4_", "P5_", "P6_"),
    "realism":      ("R1_", "R2_", "R3_", "R4_"),
    "technical":    ("T1_", "T2_", "T3_", "T4_"),
}

PICO_SUBSETS = ("pico/sft", "pico/multi-turn", "pico/preference")
OMNI_SUBSETS = ("omniedit/original", "omniedit/complex", "omniedit/rewrite")
HQE_SUBSETS  = ("hqedit/generate",)


def sub_key(scores, prefix):
    for k in scores:
        if k.startswith(prefix):
            return k
    return None


def featurize(judge_rec, ann_rec):
    """Return (feature_dict, label_bool, uid)."""
    scores = judge_rec.get("scores", {})
    # 22 raw sub-dim scores
    feats = {}
    vals_by_cat = {c: [] for c in CATEGORIES}
    all_sub_vals = []
    for prefix in SUB_PREFIXES:
        k = sub_key(scores, prefix)
        if k is None:
            return None
        v = float(scores[k])
        feats["sub_" + prefix.rstrip("_")] = v
        for cat, pres in CATEGORIES.items():
            if prefix in pres:
                vals_by_cat[cat].append(v)
        all_sub_vals.append(v)

    # PIL signals
    feats["pil_aspect_diff_pct"] = float(judge_rec.get("aspect_diff_pct", 0.0) or 0.0)
    feats["pil_tone_lum_diff"]   = float(judge_rec.get("tone_lum_diff",   0.0) or 0.0)
    feats["pil_tone_sat_diff"]   = float(judge_rec.get("tone_sat_diff",   0.0) or 0.0)

    # Aggregate problem counts at three tiers
    feats["pc_lt_1_0"] = sum(1 for v in all_sub_vals if v < 1.0)
    feats["pc_lt_0_9"] = sum(1 for v in all_sub_vals if v < 0.9)
    feats["pc_lt_0_7"] = sum(1 for v in all_sub_vals if v < 0.7)
    feats["worst"]     = min(all_sub_vals)
    feats["weighted"]  = float(judge_rec.get("weighted", 0.0))

    # Per-category mean and worst
    for cat, vs in vals_by_cat.items():
        feats["cat_mean_" + cat]  = sum(vs) / len(vs)
        feats["cat_worst_" + cat] = min(vs)

    # Op type — complex-edit indicator
    op = ann_rec.get("op", "")
    feats["op_is_complex"] = float(op in (
        "multi_person_edit", "stylize_symbolic",
        "stylize_preserve_id", "identity_swap",
    ))
    feats["op_is_styleish"] = float(op in (
        "stylize_symbolic", "stylize_preserve_id",
    ))

    # Source subset family
    sub = ann_rec.get("source_subset", "")
    feats["src_is_pico"] = float(sub in PICO_SUBSETS)
    feats["src_is_omni"] = float(sub in OMNI_SUBSETS)
    feats["src_is_hqe"]  = float(sub in HQE_SUBSETS)

    # Interaction features (manually picked from smoke analysis)
    feats["int_C1xC2"] = feats["sub_C1"] * feats["sub_C2"]
    feats["int_P3xC1"] = feats["sub_P3"] * feats["sub_C1"]
    feats["int_T1xT2"] = feats["sub_T1"] * feats["sub_T2"]

    verdict = ann_rec.get("manual_verdict")
    if verdict == "pass":
        label = True
    elif verdict == "fail":
        label = False
    else:
        return None  # skip / missing

    return feats, label, judge_rec["uid"]


def load_set(judge_path, ann_path, exclude):
    ann_list = json.load(open(ann_path))
    ann_map = {a["uid"]: a for a in ann_list}
    rows = []
    skipped = {"no_ann": 0, "excluded": 0, "no_verdict": 0, "no_scores": 0}
    for line in open(judge_path):
        rec = json.loads(line)
        uid = rec["uid"]
        if uid in exclude:
            skipped["excluded"] += 1
            continue
        ann = ann_map.get(uid)
        if ann is None:
            skipped["no_ann"] += 1
            continue
        if ann.get("manual_verdict") not in ("pass", "fail"):
            skipped["no_verdict"] += 1
            continue
        out = featurize(rec, ann)
        if out is None:
            skipped["no_scores"] += 1
            continue
        feats, label, uid_ = out
        rows.append((uid_, feats, label, ann.get("op", ""),
                     ann.get("source_subset", ""),
                     ann.get("manual_causes", []) or []))
    return rows, skipped


def to_matrix(rows, feat_names):
    X = np.array([[r[1][f] for f in feat_names] for r in rows], dtype=np.float64)
    y = np.array([1 if r[2] else 0 for r in rows], dtype=np.int64)
    return X, y


def round3_rule_predict(rows):
    """Pass iff pc(<1.0)<=2 AND worst>=0.4 — current handoff rule."""
    out = []
    for _, feats, _, _, _, _ in rows:
        ok = (feats["pc_lt_1_0"] <= 2) and (feats["worst"] >= 0.4)
        out.append(1 if ok else 0)
    return np.array(out, dtype=np.int64)


def cv_accuracy(model, X, y, n_splits=5, seed=0):
    from sklearn.model_selection import StratifiedKFold
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    accs = []
    for tr, te in skf.split(X, y):
        m = model()
        m.fit(X[tr], y[tr])
        accs.append((m.predict(X[te]) == y[te]).mean())
    return float(np.mean(accs)), float(np.std(accs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge_in",  required=True)
    ap.add_argument("--judge_ood", required=True)
    ap.add_argument("--ann_in",    required=True)
    ap.add_argument("--ann_ood",   required=True)
    ap.add_argument("--exclude",   required=True)
    ap.add_argument("--out_dir",   required=True)
    args = ap.parse_args()

    exclude = set(json.load(open(args.exclude)))

    rows_in,  sk_in  = load_set(args.judge_in,  args.ann_in,  exclude)
    rows_ood, sk_ood = load_set(args.judge_ood, args.ann_ood, exclude)
    print(f"In-domain: {len(rows_in)} usable. Skipped: {sk_in}")
    print(f"OOD:       {len(rows_ood)} usable. Skipped: {sk_ood}")
    print(f"In-domain  pass/fail: {Counter([r[2] for r in rows_in])}")
    print(f"OOD        pass/fail: {Counter([r[2] for r in rows_ood])}")

    feat_names = sorted(rows_in[0][1].keys())
    print(f"\nFeature dim: {len(feat_names)}")

    X_in,  y_in  = to_matrix(rows_in,  feat_names)
    X_ood, y_ood = to_matrix(rows_ood, feat_names)

    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline

    def make_l1():
        return Pipeline([
            ("scaler", StandardScaler()),
            ("lr", LogisticRegression(penalty="l1", solver="liblinear",
                                      C=0.5, max_iter=2000)),
        ])

    def make_l2():
        return Pipeline([
            ("scaler", StandardScaler()),
            ("lr", LogisticRegression(penalty="l2", C=1.0, max_iter=2000)),
        ])

    def make_tree():
        return DecisionTreeClassifier(max_leaf_nodes=8, random_state=0,
                                      class_weight="balanced")

    print("\n=== 5-fold CV on in-domain ===")
    for name, factory in [("L1-logit", make_l1),
                          ("L2-logit", make_l2),
                          ("tree(8)",  make_tree)]:
        mu, sd = cv_accuracy(factory, X_in, y_in)
        print(f"  {name:10s}: {mu*100:.1f}% +/- {sd*100:.1f}%")

    # Round3 rule baseline (deterministic, no CV needed; same on every fold)
    p_in_rule  = round3_rule_predict(rows_in)
    p_ood_rule = round3_rule_predict(rows_ood)
    print(f"  rule(pc<1.0<=2, w>=0.4): "
          f"in={(p_in_rule==y_in).mean()*100:.1f}%  "
          f"ood={(p_ood_rule==y_ood).mean()*100:.1f}%")

    print("\n=== Train on full in-domain, test on OOD ===")
    best = None
    for name, factory in [("L1-logit", make_l1),
                          ("L2-logit", make_l2),
                          ("tree(8)",  make_tree)]:
        m = factory()
        m.fit(X_in, y_in)
        in_acc  = (m.predict(X_in)  == y_in).mean()
        ood_acc = (m.predict(X_ood) == y_ood).mean()
        print(f"  {name:10s}: in={in_acc*100:.1f}%  ood={ood_acc*100:.1f}%")
        if best is None or ood_acc > best[0]:
            best = (ood_acc, name, m)

    print(f"\nBest by OOD accuracy: {best[1]} -> {best[0]*100:.1f}%")
    m = best[2]

    # If linear, dump sparse weights
    if hasattr(m, "named_steps") and "lr" in m.named_steps:
        coefs = m.named_steps["lr"].coef_[0]
        intercept = float(m.named_steps["lr"].intercept_[0])
        print(f"\nLearned coefficients (after StandardScaler; intercept={intercept:+.3f}):")
        order = np.argsort(-np.abs(coefs))
        for i in order:
            if abs(coefs[i]) < 1e-4:
                continue
            print(f"  {feat_names[i]:30s} {coefs[i]:+.3f}")

    # Predicted probabilities for tier slicing
    p_in_proba  = m.predict_proba(X_in)[:, 1]
    p_ood_proba = m.predict_proba(X_ood)[:, 1]

    print("\n=== Probability distribution by label ===")
    for name, probs, labels in [("in-domain", p_in_proba, y_in),
                                ("OOD",       p_ood_proba, y_ood)]:
        pp = probs[labels == 1]
        pf = probs[labels == 0]
        print(f"  {name}:")
        print(f"    pass median={np.median(pp):.2f}, q25={np.quantile(pp,0.25):.2f}, q75={np.quantile(pp,0.75):.2f}")
        print(f"    fail median={np.median(pf):.2f}, q25={np.quantile(pf,0.25):.2f}, q75={np.quantile(pf,0.75):.2f}")

    print("\n=== Tier-slicing thresholds (sweep on OOD) ===")
    print("  hi  lo  auto_pass_n  auto_fail_n  middle_n  middle_pass_rate  auto_pass_FPR  auto_fail_FNR")
    for hi in (0.95, 0.90, 0.85, 0.80, 0.75):
        for lo in (0.40, 0.30, 0.25, 0.20, 0.15, 0.10):
            ap_mask = p_ood_proba >= hi
            af_mask = p_ood_proba <= lo
            mi_mask = ~(ap_mask | af_mask)
            ap_n, af_n, mi_n = ap_mask.sum(), af_mask.sum(), mi_mask.sum()
            if mi_n == 0:
                mi_rate = float("nan")
            else:
                mi_rate = y_ood[mi_mask].mean()
            ap_fpr = (1 - y_ood[ap_mask]).mean() if ap_n else float("nan")
            af_fnr = y_ood[af_mask].mean()        if af_n else float("nan")
            print(f"  {hi:.2f} {lo:.2f}   {ap_n:3d}        {af_n:3d}        {mi_n:3d}      "
                  f"{mi_rate:.2f}            {ap_fpr:.2f}           {af_fnr:.2f}")

    # Save per-sample predictions
    out_pred = os.path.join(args.out_dir, "classifier_predictions.jsonl")
    with open(out_pred, "w") as f:
        for split_name, rows, probs in [("in", rows_in, p_in_proba),
                                        ("ood", rows_ood, p_ood_proba)]:
            for (uid, _, label, op, sub, causes), p in zip(rows, probs):
                f.write(json.dumps({
                    "uid": uid,
                    "split": split_name,
                    "label": "pass" if label else "fail",
                    "proba_pass": float(p),
                    "op": op,
                    "source_subset": sub,
                    "manual_causes": causes,
                }) + "\n")
    print(f"\nWrote per-sample predictions -> {out_pred}")


if __name__ == "__main__":
    main()
