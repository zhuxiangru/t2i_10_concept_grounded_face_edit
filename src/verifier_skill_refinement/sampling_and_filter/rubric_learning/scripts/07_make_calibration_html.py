"""Build human-calibration HTML for round3 smoke output.

For each judged image: shows SOURCE + TARGET side by side, instruction,
human verdict (from annotations.json), LLM verdict + weighted, then a
table of all 22 sub-scores with the rubric anchor description for the
nearest anchor below 1.0 so the human can quickly say
"agree / under-scored / over-scored / wrong sub-dim".

Run on featurize (where image files live):

  python3 scripts/07_make_calibration_html.py \\
      --judge rounds/round1/judge_round3_smoke.jsonl \\
      --input rounds/round1/smoke_round3_input.jsonl \\
      --annotations rounds/round0/annotations.json \\
      --out rounds/round1/calibration_round3_smoke.html
"""
import argparse
import base64
import json
import os
from pathlib import Path

SUB_LABELS = [
    ("C1_main_edit_executed",       "C1 main_edit_executed"),
    ("C2_count_literal",            "C2 count_literal"),
    ("C3_quantifier_scope",         "C3 quantifier_scope"),
    ("C4_orientation_direction",    "C4 orientation_direction"),
    ("C5_spatial_position",         "C5 spatial_position"),
    ("C6_implied_components",       "C6 implied_components"),
    ("C7_negation_removal",         "C7 negation_removal"),
    ("C8_style_typography_literal", "C8 style_typography_literal"),
    ("P1_global_tone_consistency",  "P1 global_tone_consistency"),
    ("P2_framing_camera_unchanged", "P2 framing_camera_unchanged"),
    ("P3_identity_preservation",    "P3 identity_preservation"),
    ("P4_non_target_objects",       "P4 non_target_objects"),
    ("P5_attribute_on_secondary",   "P5 attribute_on_secondary"),
    ("P6_style_scope_respected",    "P6 style_scope_respected"),
    ("R1_hand_limb_anatomy",        "R1 hand_limb_anatomy"),
    ("R2_physics_consistency",      "R2 physics_consistency"),
    ("R3_groundedness_contact",     "R3 groundedness_contact"),
    ("R4_proportion_scale",         "R4 proportion_scale"),
    ("T1_aspect_canvas_match",      "T1 aspect_canvas_match"),
    ("T2_letterbox_border",         "T2 letterbox_border"),
    ("T3_resolution_sharpness",     "T3 resolution_sharpness"),
    ("T4_compression_artifacts",    "T4 compression_artifacts"),
]


def b64_img(path):
    if not path or not os.path.exists(path):
        return ""
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    ext = "png" if path.endswith(".png") else "jpg"
    return "data:image/" + ext + ";base64," + data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--annotations", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    judge = {}
    for ln in open(args.judge, encoding="utf-8"):
        r = json.loads(ln)
        judge[r["uid"]] = r

    inputs = {}
    for ln in open(args.input, encoding="utf-8"):
        r = json.loads(ln)
        inputs[r["uid"]] = r

    human = {x["uid"]: x for x in json.load(open(args.annotations, encoding="utf-8"))}

    rows = []
    for uid, r in judge.items():
        inp = inputs.get(uid, {})
        h = human.get(uid, {})

        if r.get("status") != "ok":
            scores = {}
            llm_verdict = "(error)"
            weighted = 0
            reason = r.get("error", "")[:300]
            problem_count = 0
            worst = 0
        else:
            scores = r.get("scores", {})
            llm_verdict = r.get("verdict", "?")
            weighted = r.get("weighted", 0)
            reason = r.get("reason", "")
            vals = [scores.get(k, 1.0) for k, _ in SUB_LABELS]
            problem_count = sum(1 for v in vals if v < 1.0)
            worst = min(vals) if vals else 0

        # human side
        h_verdict = h.get("manual_verdict", "?")
        h_note = h.get("manual_note", "")
        op = h.get("op", "")
        subset = h.get("source_subset", "")

        match = "match" if h_verdict == llm_verdict else "MISMATCH"

        rows.append({
            "uid": uid,
            "src_path": inp.get("src_path", ""),
            "tgt_path": inp.get("tgt_path", ""),
            "instruction": inp.get("instruction", ""),
            "op": op,
            "subset": subset,
            "h_verdict": h_verdict,
            "h_note": h_note,
            "llm_verdict": llm_verdict,
            "weighted": weighted,
            "reason": reason,
            "scores": scores,
            "problem_count": problem_count,
            "worst": worst,
            "match": match,
        })

    # build html
    html_parts = ['<!DOCTYPE html><html><head><meta charset="utf-8">',
                  '<title>round3 smoke calibration</title>',
                  '<style>',
                  'body { font-family: -apple-system, sans-serif; margin: 20px; max-width: 1400px; }',
                  '.row { border: 1px solid #ccc; margin: 20px 0; padding: 15px; border-radius: 8px; }',
                  '.row.MISMATCH { border-color: #d33; background: #fff7f7; }',
                  '.row.match { border-color: #4a4; background: #f7fff7; }',
                  '.imgs img { max-width: 380px; max-height: 380px; border: 1px solid #aaa; vertical-align: top; }',
                  '.imgs { display: flex; gap: 16px; margin: 10px 0; }',
                  '.imgs .col { display: flex; flex-direction: column; align-items: center; }',
                  '.scores { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; margin-top: 10px; font-size: 13px; }',
                  '.score { padding: 3px 6px; border-radius: 4px; display: flex; justify-content: space-between; }',
                  '.s10 { background: #e6f4e6; }',
                  '.s9  { background: #fff9d0; }',
                  '.s8  { background: #ffe9b0; }',
                  '.s7  { background: #ffd0a0; }',
                  '.s_low { background: #ffc0c0; font-weight: bold; }',
                  '.meta { color: #555; font-size: 12px; }',
                  '.instr { background: #eef; padding: 8px; border-radius: 4px; margin: 8px 0; }',
                  '.verdict { font-weight: bold; }',
                  '.v_pass { color: #2a2; } .v_fail { color: #c33; }',
                  '.calibration { background: #ffe; padding: 8px; margin-top: 10px; border-radius: 4px; }',
                  '</style></head><body>',
                  f'<h1>round3 smoke calibration: {len(rows)} judgements</h1>',
                  '<p>For each image: left=human label, right=LLM round3 output. Click any sub-score &lt;1.0 — the human reviewer should note "agree / over / under / wrong-axis". Mismatch rows are red.</p>']

    summary_match = sum(1 for r in rows if r["match"] == "match")
    summary_total = sum(1 for r in rows if r["llm_verdict"] != "(error)")
    html_parts.append(f'<p><b>agreement: {summary_match}/{summary_total} = {summary_match/max(1,summary_total)*100:.1f}%</b></p>')

    for r in rows:
        scores_html = []
        for key, label in SUB_LABELS:
            v = r["scores"].get(key)
            if v is None:
                cls = "s_low"
                vstr = "(missing)"
            else:
                if v >= 1.0: cls = "s10"
                elif v >= 0.9: cls = "s9"
                elif v >= 0.8: cls = "s8"
                elif v >= 0.7: cls = "s7"
                else: cls = "s_low"
                vstr = f"{v:.1f}"
            scores_html.append(f'<div class="score {cls}"><span>{label}</span><span>{vstr}</span></div>')

        src_b64 = b64_img(r["src_path"])
        tgt_b64 = b64_img(r["tgt_path"])
        h_class = "v_pass" if r["h_verdict"] == "pass" else "v_fail"
        l_class = "v_pass" if r["llm_verdict"] == "pass" else "v_fail"

        html_parts.append(f'<div class="row {r["match"]}">'
                          f'<div class="meta">uid={r["uid"]} | op={r["op"]} | subset={r["subset"]}</div>'
                          f'<div class="instr"><b>Instruction:</b> {r["instruction"]}</div>'
                          f'<div class="imgs"><div class="col"><div>SOURCE</div><img src="{src_b64}"/></div>'
                          f'<div class="col"><div>TARGET</div><img src="{tgt_b64}"/></div></div>'
                          f'<div><span class="verdict {h_class}">HUMAN: {r["h_verdict"]}</span>'
                          f' &nbsp;|&nbsp; '
                          f'<span class="verdict {l_class}">LLM: {r["llm_verdict"]}</span>'
                          f' (weighted={r["weighted"]:.2f}, problem_count={r["problem_count"]}, worst={r["worst"]:.1f})</div>'
                          f'<div>LLM reason: {r["reason"]}</div>'
                          f'<div>Human note: {r["h_note"]}</div>'
                          f'<div class="scores">{"".join(scores_html)}</div>'
                          f'<div class="calibration">Calibration: '
                          f'<b>What did LLM mis-score?</b>'
                          f' &nbsp; ___________________________________________________ </div>'
                          f'</div>')

    html_parts.append('</body></html>')
    Path(args.out).write_text("\n".join(html_parts), encoding="utf-8")
    print(f"wrote {args.out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
