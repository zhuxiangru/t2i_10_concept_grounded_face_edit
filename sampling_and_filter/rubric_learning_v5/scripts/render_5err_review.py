"""Render HTML report for the 5 systematic-error wrong18 cases.

For each case, show:
  - GT tier vs Judge output (base P6.5)
  - src / tgt thumbnails side-by-side
  - Instruction
  - Per-ROI verdict table (DP category, label, verdict, certainty, obs)
  - My hypothesis on why Judge went systematically wrong
  - Suggested SOP change (if applicable)

Usage:
    python3 -m rubric_learning_v5.scripts.render_5err_review
Output:
    rubric_learning_v5/rounds/round3/systematic_errors_review.html
"""
from __future__ import annotations
import json
import html
import base64
from pathlib import Path

V5 = Path(__file__).parent.parent
BASE = V5 / "rounds/round3/v5_wrong18.jsonl"
GT_TIER = V5.parent / "rubric_learning_archive/rounds/round3/quality_tier_wrong18.json"
OUT = V5 / "rounds/round3/systematic_errors_review.html"

# The 5 systematic-error cases and my hypothesis about why Judge went wrong.
CASES = {
    "pico_3b37bc08a1589214": {
        "gt_bin": "pass", "gt_tier": "border_pass",
        "hypothesis": (
            "Instruction: convert to comic book art style. This is a full-image "
            "stylize op. Judge flagged multiple DP4_preserve/DP6_spatial ROIs "
            "because ANY unmentioned region (background, subject scale) 'changed' "
            "compared to src — but stylize inherently repaints everything. "
            "The mini-SOP for DP4 does not distinguish 'style-transfer authorized "
            "global repaint' from 'unauthorized local change'."
        ),
        "sop_fix": (
            "In DP4_preserve mini-SOP add: 'When op is stylize_* or the "
            "instruction requires a global look change (art style, tone, "
            "background swap), all pixels are authorized to differ. Judge "
            "should only flag DP4 if a specific unmentioned SEMANTIC element "
            "(new object, missing feature) appears, not just tone/repaint.'"
        ),
    },
    "pico_e777d37dfe789cf6": {
        "gt_bin": "pass", "gt_tier": "border_pass",
        "hypothesis": (
            "Instruction: add Bavarian hat to woman on far right. Judge flagged "
            "'center blonde woman' also had head-region change → DP3_scope "
            "violation. But diffusion editors do routinely repaint nearby "
            "sibling instances slightly. GT considers this an acceptable "
            "diffusion side-effect, not a real scope violation."
        ),
        "sop_fix": (
            "DP3_scope mini-SOP: sibling regen must be substantive (new object, "
            "attribute swap) not just texture-level repaint. Consider adding "
            "an ssim/color threshold hint."
        ),
    },
    "pico_8b6801bdb99b96e6": {
        "gt_bin": "pass", "gt_tier": "clean_pass",
        "hypothesis": (
            "Instruction: subtle smile edit on man's face. Judge flagged "
            "DP4_preserve on distant BACKGROUND regions (right-side columns/wall, "
            "cast shadow) because tone/lighting drifted. But this is a face_edit "
            "with strong black-and-white lighting, and diffusion always redraws "
            "background at least a little. GT accepts this."
        ),
        "sop_fix": (
            "DP4_preserve: background tone drift alone (no semantic change) "
            "should be capped at 'plausible' certainty; ROI covering >30% of "
            "image dedicated to distant background should not drive severe."
        ),
    },
    "gie_37cf6eb93a68ac14": {
        "gt_bin": "fail", "gt_tier": "severe_fail",
        "hypothesis": (
            "Instruction: replace robotic hand with human hand, change bg to "
            "white, modify text. Detector likely did NOT list a strong DP1 "
            "'human hand replaced robotic hand' failure ROI, so Judge had no "
            "chance to see the miss. Base P6.5 output shows pass/clean — this "
            "is a Detector recall failure, not a Judge calibration failure."
        ),
        "sop_fix": (
            "Detector SOP: for op=body_edit with 'replace X with Y' phrasing, "
            "REQUIRE both a DP1 execution ROI on the target AND a DP7 anatomy "
            "check. If either is missing, aggregator should downgrade."
        ),
    },
    "gie_a38cfe24a7c33ed2": {
        "gt_bin": "pass", "gt_tier": "clean_pass",
        "hypothesis": (
            "Instruction: add a child in pink shirt to the group. Judge flagged "
            "DP4_preserve violation on 'floor contact area' — because adding "
            "a person naturally casts new shadow, changes lighting on nearby "
            "floor. GT considers this an authorized side-effect."
        ),
        "sop_fix": (
            "DP4_preserve: for insertion ops (add object/person), the immediate "
            "physical footprint (shadow, floor contact, adjacent lighting) is "
            "authorized. Judge should not flag preserve violation on regions "
            "physically caused by the inserted target."
        ),
    },
}


def _img_uri(path: str) -> str:
    p = Path(path)
    if not p.exists():
        return ""
    data = p.read_bytes()
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def _fmt_verdict(v):
    if not v or not isinstance(v, dict):
        return "-"
    return f"{v.get('verdict')}/{v.get('certainty')}"


def _row(rec):
    v = rec.get("verdict") or {}
    dp = rec.get("dp_category", "-")
    label = rec.get("label", "-")
    hyp = rec.get("hypothesis", "-")
    verdict = _fmt_verdict(v)
    obs = v.get("visual_observation", "") if isinstance(v, dict) else ""
    reason = v.get("reasoning", "") if isinstance(v, dict) else ""
    return f"""
    <tr>
      <td>{html.escape(dp)}</td>
      <td>{html.escape(label)}</td>
      <td>{html.escape(hyp)}</td>
      <td class='v'>{html.escape(verdict)}</td>
      <td class='obs'>{html.escape(obs)}</td>
      <td class='reason'>{html.escape(reason)}</td>
    </tr>
    """


def _case_block(row, meta):
    uid = row["uid"]
    instr = row["instruction"]
    src = _img_uri(row["src_path"])
    tgt = _img_uri(row["tgt_path"])
    agg = row.get("aggregated", {})
    pred_tier = f"{agg.get('verdict','?')}/{agg.get('severity','?')}"
    dp_scores = agg.get("dp_scores", {})
    dp_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v.get('score','?')}</td>"
        f"<td>{v.get('num_violations',0)}</td></tr>"
        for k, v in dp_scores.items()
    )
    roi_rows = "".join(_row(r) for r in row.get("per_roi_verdicts", []))
    return f"""
    <section class='case'>
      <h2>{uid}</h2>
      <div class='meta'>
        <p><b>Instruction:</b> {html.escape(instr)}</p>
        <p><b>GT tier:</b> <span class='gt'>{meta['gt_tier']}</span> (bin={meta['gt_bin']})
           &nbsp;&nbsp; <b>Judge output:</b> <span class='pred'>{pred_tier}</span>
           &nbsp;&nbsp; <b>min_score:</b> {agg.get('min_score','?')} (driver {agg.get('min_score_dp','?')})</p>
      </div>
      <div class='imgs'>
        <div><b>src</b><br><img src='{src}'></div>
        <div><b>tgt</b><br><img src='{tgt}'></div>
      </div>
      <div class='hypothesis'>
        <h3>My hypothesis on why Judge got this wrong</h3>
        <p>{html.escape(meta['hypothesis'])}</p>
        <h3>Suggested mini-SOP change</h3>
        <p>{html.escape(meta['sop_fix'])}</p>
      </div>
      <details><summary>DP scores</summary>
        <table class='dp'>
          <tr><th>DP</th><th>score</th><th>#viol</th></tr>{dp_rows}
        </table>
      </details>
      <details open><summary>Per-ROI verdicts</summary>
        <table class='roi'>
          <tr><th>DP</th><th>label</th><th>hypothesis</th><th>verdict</th><th>obs</th><th>reasoning</th></tr>
          {roi_rows}
        </table>
      </details>
    </section>
    """


def main():
    rows = {}
    for line in BASE.open():
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        if r["uid"] in CASES:
            rows[r["uid"]] = r

    body = "\n".join(_case_block(rows[uid], CASES[uid]) for uid in CASES if uid in rows)

    html_out = f"""<!DOCTYPE html>
<html><head><meta charset='utf-8'>
<title>v5 wrong18 — 5 systematic errors review</title>
<style>
body{{font-family:-apple-system,Helvetica,Arial;font-size:13px;line-height:1.5;padding:20px;max-width:1400px;margin:auto;color:#222}}
h1{{border-bottom:2px solid #444;padding-bottom:6px}}
h2{{background:#eef;padding:6px 10px;border-left:4px solid #58a;margin-top:32px}}
h3{{margin-top:16px;color:#555}}
section.case{{border:1px solid #ccc;padding:16px;margin-bottom:32px;border-radius:6px}}
.meta{{margin-bottom:12px}}
.gt{{background:#dfd;padding:2px 6px;border-radius:3px;font-weight:bold}}
.pred{{background:#fdd;padding:2px 6px;border-radius:3px;font-weight:bold}}
.imgs{{display:flex;gap:12px;margin:12px 0}}
.imgs>div{{flex:1;text-align:center}}
.imgs img{{max-width:100%;max-height:400px;border:1px solid #999}}
.hypothesis{{background:#fff8e0;padding:12px;border-radius:4px;border-left:3px solid #f80;margin:12px 0}}
table{{border-collapse:collapse;font-size:12px;width:100%;margin:6px 0}}
th,td{{border:1px solid #bbb;padding:4px 6px;text-align:left;vertical-align:top}}
th{{background:#f4f4f4}}
td.v{{font-family:monospace;white-space:nowrap;font-weight:bold}}
td.obs,td.reason{{max-width:280px;font-size:11px;color:#444}}
details summary{{cursor:pointer;font-weight:bold;padding:4px 0}}
</style></head><body>
<h1>v5 wrong18 — 5 systematic errors (Judge/Detector 顽固错)</h1>
<p>Base run: P6.5 vote-N3 union (2026-07-17). 三种降噪方法 (detector vote / Loop 1 rejudge /
judge vote-N3) 全部零收益，说明这 5 个 case 不是采样噪声，而是模型对 SOP 的系统性误解或 Detector 漏检。</p>
{body}
</body></html>"""
    OUT.write_text(html_out)
    print(f"wrote {OUT}  ({len(html_out)//1024} KB)")


if __name__ == "__main__":
    main()
