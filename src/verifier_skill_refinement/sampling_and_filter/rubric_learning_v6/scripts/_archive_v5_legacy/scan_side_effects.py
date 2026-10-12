"""Scan wrong18 instructions for side-effect verb patterns and hypothesize
which cases would benefit from a Loop 3 (副作用检查 gap-check).

Zero pipeline changes; pure text analysis + Detector output audit.
For each case:
  - detect side-effect verbs
  - list required focus_kws per verb
  - audit existing DP4 ROIs — do any label cover those focus_kws?
  - flag cases where a real gap exists
  - EMBED src/tgt thumbnails so user can visually verify

Output: HTML review + console summary.

Usage:
    cd sampling_and_filter
    python3 -m rubric_learning_v6.scripts.scan_side_effects
"""
from __future__ import annotations
import base64
import io
import json
import re
import html
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

V5 = Path(__file__).parent.parent
BASE = V5 / "rounds/round3/v5_wrong18.jsonl"
OUT_HTML = V5 / "rounds/round3/side_effect_scan.html"


# Verb -> (label, required focus keywords to cover)
# Note: focus_kws are matched against DP4_preserve ROI labels (lowercase substring).
VERB_TABLE = [
    {
        "match": r"\b(change|modify|replace|swap)\b[^.]{0,40}\bbackground\b|背景.*(白|改|换)",
        "verb": "modify_background",
        "focus_kws": ["tint", "halo", "edge", "背景污染", "招牌", "sign", "front object", "reflect"],
        "check_text": "非背景物件被 bg 变换污染 (tint/halo/edge cleanup)",
    },
    {
        "match": r"\b(modify|change|edit|update)\b[^.]{0,40}\btext\b|文字|字体",
        "verb": "modify_text",
        "focus_kws": ["text", "font", "字体", "字重", "描边", "招牌", "sign"],
        "check_text": "文字宽度/字体/颜色/招牌底色 (非内容属性)",
    },
    {
        "match": r"\brecolor\b|\bchange color of\b|\brepaint\b|改颜色|重新上色",
        "verb": "recolor",
        "focus_kws": ["texture", "material", "highlight", "纹理", "材质"],
        "check_text": "被 recolor 物件的纹理/材质/形状是否除颜色外变化",
    },
    {
        "match": r"\b(resize|scale|move|relocate|shift|reposition)\b",
        "verb": "move_or_resize",
        "focus_kws": ["exposed", "fill", "shadow", "跟随", "遮挡", "填充", "阴影"],
        "check_text": "被挪走后暴露区是否合理填充；阴影跟随",
    },
    {
        "match": r"\b(add|insert|place|overlay)\b",
        "verb": "add_object",
        "focus_kws": ["shadow", "contact", "ground", "footprint", "阴影", "接触"],
        "check_text": "新增物体落地物理接触区 (阴影/水面/地面) 合理性",
    },
    {
        "match": r"\btransform\b[^.]{0,20}\bin(to)?\b|变成|换成",
        "verb": "transform_into",
        "focus_kws": ["scale", "orient", "pose", "shadow", "identity"],
        "check_text": "变换后目标的尺度/朝向/身份连续性",
    },
]


def _match_verbs(instr: str):
    matched = []
    for v in VERB_TABLE:
        if re.search(v["match"], instr, re.IGNORECASE):
            matched.append(v)
    return matched


def _dp4_labels(row):
    return [
        (r.get("label") or "").lower()
        for r in row.get("rois", [])
        if r.get("dp_category") == "DP4_preserve"
    ]


def _covered(dp4_labels, focus_kws):
    """Return list of kw hit -> label matched (one per kw at most)."""
    hits = {}
    for kw in focus_kws:
        for lb in dp4_labels:
            if kw.lower() in lb:
                hits[kw] = lb
                break
    return hits


def audit(row):
    instr = row["instruction"]
    op = row["op"]
    # stylize op is exempted (whole image authorized to change)
    if "stylize" in op:
        return {"op_exempt": True, "verbs": []}
    verbs = _match_verbs(instr)
    dp4 = _dp4_labels(row)
    audit_rows = []
    for v in verbs:
        hits = _covered(dp4, v["focus_kws"])
        audit_rows.append({
            "verb": v["verb"],
            "check_text": v["check_text"],
            "focus_kws": v["focus_kws"],
            "hits": hits,
            "gap": len(hits) == 0,
        })
    return {"op_exempt": False, "verbs": audit_rows, "n_dp4": len(dp4)}


# Distinct hues per DP category (RGBA-friendly, opaque outlines).
_DP_COLORS = {
    "DP1_execution":       (255,  60,  60),  # red
    "DP3_scope":           (255, 165,   0),  # orange
    "DP4_preserve":        ( 30, 144, 255),  # blue
    "DP5_body_skin":       (155,  89, 182),  # purple
    "DP6_spatial":         (241, 196,  15),  # yellow
    "DP7_world_knowledge": (  0, 200, 120),  # green
    "DP2_position":        (128, 128, 128),  # gray
    "DP10_perspective":    (200, 100, 200),
    "DP13_aspect":         (100, 100, 200),
    "DP8_stylize":         (255, 100, 200),
    "DP9_local_texture":   (200, 200, 100),
}
_DEFAULT_COLOR = (180, 180, 180)


def _draw_rois_on_img(path: str, rois: list, max_side: int = 640) -> str:
    """Return base64 JPEG data URI with all rois' bboxes drawn on the image."""
    try:
        p = Path(path)
        if not p.exists():
            return ""
        img = Image.open(p).convert("RGB")
        w, h = img.size
        drw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype(
                "/System/Library/Fonts/Supplemental/Arial.ttf", max(12, int(h / 55))
            )
        except Exception:
            font = ImageFont.load_default()

        for i, roi in enumerate(rois):
            bb = roi.get("bbox") or []
            if len(bb) != 4:
                continue
            dp = roi.get("dp_category", "?")
            color = _DP_COLORS.get(dp, _DEFAULT_COLOR)
            x0 = int(bb[0] / 1000 * w)
            y0 = int(bb[1] / 1000 * h)
            x1 = int(bb[2] / 1000 * w)
            y1 = int(bb[3] / 1000 * h)
            # Outline
            drw.rectangle([x0, y0, x1, y1], outline=color, width=max(2, int(h / 350)))
            # Corner label (index)
            tag = f"{i}"
            # Text background
            tw, th = drw.textbbox((0, 0), tag, font=font)[2:]
            drw.rectangle([x0, y0, x0 + tw + 6, y0 + th + 4], fill=color)
            drw.text((x0 + 3, y0 + 2), tag, fill=(255, 255, 255), font=font)

        scale = min(max_side / max(w, h), 1.0)
        if scale < 1.0:
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"
    except Exception as e:
        return f"<!-- err: {e} -->"


def _thumb_uri(path: str, max_side: int = 480) -> str:
    try:
        p = Path(path)
        if not p.exists():
            return ""
        img = Image.open(p).convert("RGB")
        w, h = img.size
        scale = min(max_side / max(w, h), 1.0)
        if scale < 1.0:
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"
    except Exception:
        return ""


def render_html(cases):
    parts = []
    for row, aud in cases:
        uid = row["uid"]
        instr = html.escape(row["instruction"])
        op = row["op"]
        rois = row.get("rois", [])
        src_uri = _draw_rois_on_img(row["src_path"], rois)
        tgt_uri = _draw_rois_on_img(row["tgt_path"], rois)
        # Build ROI index legend
        legend_rows = ""
        for i, r in enumerate(rois):
            dp = r.get("dp_category", "?")
            color = _DP_COLORS.get(dp, _DEFAULT_COLOR)
            swatch = (f"<span style='display:inline-block;width:14px;height:14px;"
                      f"background:rgb{color};margin-right:4px;vertical-align:middle;"
                      f"border:1px solid #555'></span>")
            legend_rows += (
                f"<tr><td>{swatch}{i}</td><td>{html.escape(dp)}</td>"
                f"<td>{html.escape(r.get('label',''))}</td>"
                f"<td><code>{r.get('bbox')}</code></td></tr>"
            )
        legend_html = (
            "<details><summary>All ROIs (bbox, label)</summary>"
            "<table class='rois'><tr><th>#</th><th>dp</th><th>label</th><th>bbox_1000</th></tr>"
            f"{legend_rows}</table></details>"
        )
        img_html = (
            f"<div class='imgs'>"
            f"<div><b>src (with ROI boxes)</b><br><img src='{src_uri}'></div>"
            f"<div><b>tgt (with ROI boxes)</b><br><img src='{tgt_uri}'></div>"
            f"</div>"
        )
        if aud["op_exempt"]:
            parts.append(f"<section><h3>{uid} · op={op}</h3>"
                         f"<p><b>Instruction:</b> {instr}</p>"
                         f"{img_html}{legend_html}"
                         f"<p><i>stylize op — 全图 authorized, 跳过</i></p></section>")
            continue
        agg = row.get("aggregated", {})
        pred = f"{agg.get('verdict','?')}/{agg.get('severity','?')}"
        rows_html = ""
        for v in aud["verbs"]:
            gap_badge = ("<span style='background:#f88;color:#fff;padding:2px 6px'>GAP</span>"
                         if v["gap"] else
                         "<span style='background:#8f8;color:#000;padding:2px 6px'>ok</span>")
            hit_str = ("<br>".join(f"<b>{html.escape(k)}</b> → {html.escape(l)}"
                                    for k, l in v["hits"].items())
                       or "<i>no dp4 label covers focus</i>")
            rows_html += (
                f"<tr><td>{v['verb']}</td>"
                f"<td>{html.escape(v['check_text'])}</td>"
                f"<td>{', '.join(v['focus_kws'])}</td>"
                f"<td>{hit_str}</td>"
                f"<td>{gap_badge}</td></tr>"
            )
        if not aud["verbs"]:
            rows_html = "<tr><td colspan=5><i>no side-effect verbs detected</i></td></tr>"

        dp4_labels = _dp4_labels(row)
        dp4_html = ("<ul>"
                    + "".join(f"<li>{html.escape(lb)}</li>" for lb in dp4_labels)
                    + "</ul>" if dp4_labels else "<p><i>no DP4 ROIs</i></p>")
        parts.append(f"""
        <section>
          <h3>{uid} · op={op} · pred={pred}</h3>
          <p><b>Instruction:</b> {instr}</p>
          {img_html}
          {legend_html}
          <p><b>Detector 已列 DP4_preserve ROI ({aud['n_dp4']}):</b></p>
          {dp4_html}
          <table>
            <tr><th>verb</th><th>check_text</th><th>focus_kws</th>
                <th>DP4 label coverage</th><th>gap?</th></tr>
            {rows_html}
          </table>
        </section>""")

    html_out = f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<title>Side-effect scan wrong18</title>
<style>
body{{font-family:-apple-system,Helvetica;font-size:13px;padding:20px;max-width:1400px;margin:auto}}
h1{{border-bottom:2px solid #444}}
section{{border:1px solid #ccc;border-radius:4px;padding:12px;margin:16px 0}}
h3{{margin:0 0 8px 0;color:#358}}
.imgs{{display:flex;gap:12px;margin:12px 0}}
.imgs>div{{flex:1;text-align:center}}
.imgs img{{max-width:100%;max-height:520px;border:1px solid #999;border-radius:3px}}
ul{{margin:4px 0 8px 20px;padding:0;font-size:12px}}
li{{margin:1px 0}}
table{{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px}}
th,td{{border:1px solid #bbb;padding:4px 6px;text-align:left;vertical-align:top}}
th{{background:#f4f4f4}}
table.rois td:first-child{{font-family:monospace;font-weight:bold;white-space:nowrap}}
details{{margin:6px 0}}
details summary{{cursor:pointer;font-weight:bold;padding:4px 0}}
code{{background:#f4f4f4;padding:1px 4px;border-radius:2px;font-size:11px}}
</style></head><body>
<h1>Side-effect verb scan · wrong18</h1>
<p>诊断 Detector 输出的 DP4_preserve ROI 是否覆盖 instruction 隐含的副作用区。
"gap" = 该动词对应的所有 focus_kws 都没被现有 DP4 label 覆盖 → Loop 3 (Detector prompt hint) 可能补上。</p>
<p><b>颜色约定</b>：DP1 红 / DP3 橙 / DP4 蓝 / DP5 紫 / DP6 黄 / DP7 绿。</p>
{''.join(parts)}
</body></html>"""
    OUT_HTML.write_text(html_out)
    print(f"HTML → {OUT_HTML} ({len(html_out)//1024} KB)")


def main():
    rows = [json.loads(x) for x in BASE.open() if x.strip()]
    audited = [(r, audit(r)) for r in rows]

    n = len(rows)
    n_stylize = sum(1 for _, a in audited if a["op_exempt"])
    n_hit_verb = sum(1 for _, a in audited if not a["op_exempt"] and a["verbs"])
    n_gap = 0
    n_gap_per_verb = {}
    for _, a in audited:
        if a["op_exempt"]:
            continue
        for v in a["verbs"]:
            if v["gap"]:
                n_gap += 1
                n_gap_per_verb[v["verb"]] = n_gap_per_verb.get(v["verb"], 0) + 1

    print(f"=== side-effect verb scan (n={n}) ===")
    print(f"stylize op (exempt):     {n_stylize}")
    print(f"cases with ≥1 verb hit:  {n_hit_verb}")
    print(f"total gap verbs (across cases): {n_gap}")
    print(f"\nby verb:")
    for v, c in sorted(n_gap_per_verb.items(), key=lambda kv: -kv[1]):
        print(f"  {v:<22} {c} gap(s)")

    print(f"\n--- per-case brief ---")
    for r, a in audited:
        if a["op_exempt"]:
            print(f"  {r['uid'][:20]}  op={r['op']:<24}  [stylize, skip]")
            continue
        gap_verbs = [v["verb"] for v in a["verbs"] if v["gap"]]
        cover_verbs = [v["verb"] for v in a["verbs"] if not v["gap"]]
        note = ""
        if gap_verbs:
            note = f"gap: {','.join(gap_verbs)}"
        elif cover_verbs:
            note = f"covered: {','.join(cover_verbs)}"
        else:
            note = "no verb match"
        print(f"  {r['uid'][:20]}  op={r['op']:<24}  #dp4={a['n_dp4']:<3}  {note}")

    render_html(audited)


if __name__ == "__main__":
    main()
