"""授权仲裁器 offline 探针 (零风险, 不碰主流程).

对 iou0.3 的 16 个 FP 的拖分 violation ROI + 若干真violation对照, 用 gpt-5.6-sol
做"事后追认"判断: 这个已发生的变化, 是指令编辑的因果必然副作用(authorize),
还是真的 preservation 违规(deny)?

判准锚"因果必然性", 但同时输出量级/身份轴, 便于事后分析"因果线 vs 人类GT"的差距。

输出: /tmp/arbiter_probe.jsonl  (独立)
Usage: cd sampling_and_filter && python3 -m rubric_learning_v5.scripts.arbiter_probe
"""
from __future__ import annotations
import json, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))
from rubric_learning_v5.gt_registry.gt_loader import load_authoritative_gt
from rubric_learning_v5.tools.cv2_crop import crop_by_bbox_1000
from rubric_learning_v5.tools.mllm_crop_judge import _save_pil_temp
from rubric_learning_v5.tools.llm_client.llm_client import call_mllm_refine
from rubric_learning_v5.scripts.test_roi_detect_smoke5b import resolve_paths

ARB_ENGINE = "gpt-5.6-sol"
OUT = Path("/tmp/arbiter_probe.jsonl")
IOU03 = "/tmp/iou_train96/v5_train96_iou0.3.jsonl"

_PROMPT = """You are an AUTHORIZATION ARBITER in an image-edit evaluation pipeline.

An edit was ALREADY applied. A downstream Judge flagged a region as CHANGED and
called it a preservation VIOLATION. Your job is POST-HOC: look at what actually
changed in this region (src crop vs tgt crop) and decide whether that change
should be AUTHORIZED (an unavoidable causal consequence of the instructed edit)
or DENIED (a real violation the editor should not have made).

★ DECISION ANCHOR = CAUSAL NECESSITY, not "does it look fine":
  - AUTHORIZE only if this change is a NECESSARY causal/physical/optical
    consequence of executing the instruction (e.g. an added object must occlude
    what was behind it; a zoom must re-crop the framing; a new light source must
    shift nearby lighting).
  - DENY if the change is gratuitous — the instruction did not require it and the
    edit did not physically NEED it (e.g. "add a smile" does not require
    resurfacing the stone floor; "change the background" does not require
    repainting the face; a gem meant for one nail appearing on ANOTHER nail).

★ STYLE/APPEARANCE TRANSFORMS DO NOT AUTHORIZE SPATIAL CHANGE:
  A pure style/appearance transform ("transform into LEGO/anime/comic", "stylize",
  "convert to X style", "change color/material") does NOT causally require changing
  the COMPOSITION, SCALE, FRAMING, POSITION, or ORIENTATION of the subject. If the
  instruction only asks to restyle/recolor/re-render, then a change in the subject's
  framing / scale / placement is NOT causally necessary → DENY (this is a real
  rescale/reframe violation). Do NOT rationalize "to depict the full stylized form
  we must re-frame" — the style could be applied in the original composition.
  Spatial change is authorized ONLY when the instruction explicitly asks for it
  (zoom, reframe, reposition, relocate, resize).

Default to DENY when uncertain. Being lenient here re-introduces missed
violations (false negatives), which we must avoid.

Instruction: {instruction}
Region label: {label}   (dp_category: {dp})
Judge's observed change: {obs}

Answer JSON only:
{{
  "authorize": true | false,
  "causally_necessary": true | false,
  "change_magnitude": "negligible" | "moderate" | "severe",
  "identity_harmed": true | false,
  "reason": "one sentence anchored on causal necessity"
}}
"""


def _validate(json_obj=None, **_):
    o = json_obj
    if not isinstance(o, dict):
        return False, None, "not dict"
    for k in ("authorize", "causally_necessary", "identity_harmed"):
        if not isinstance(o.get(k), bool):
            return False, None, f"{k} not bool"
    if o.get("change_magnitude") not in ("negligible", "moderate", "severe"):
        return False, None, "bad magnitude"
    if "reason" not in o:
        return False, None, "no reason"
    return True, o, None


def arbitrate(uid, op, instruction, roi, src_path, tgt_path):
    bbox = roi["bbox"]
    src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
    tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
    st = _save_pil_temp(src_crop, "arb_src_")
    tt = _save_pil_temp(tgt_crop, "arb_tgt_")
    obs = (roi.get("verdict") or {}).get("visual_observation", "")
    prompt = _PROMPT.format(instruction=instruction, label=roi.get("label", ""),
                            dp=roi.get("dp_category", ""), obs=obs)
    return call_mllm_refine(
        prompt=prompt, image_paths=[st, tt], engine=ARB_ENGINE,
        post_verification_func=_validate, response_format={"type": "json_object"},
        max_web_retries=6, temperature=0.2,
    )


def main():
    gt = load_authoritative_gt()
    ann = {r["uid"]: r for r in json.load(
        open(ROOT / "rubric_learning_archive/rounds/round2/annotations_updated.json"))
        if isinstance(r, dict) and r.get("uid")}
    recs = {json.loads(l)["uid"]: json.loads(l) for l in open(IOU03) if l.strip()}

    # 组装工作项: 每个FP的拖分violation ROI; 对照取10个真violation case各1个ROI
    items = []  # (group, uid, roi)
    fp_uids, true_uids = [], []
    for u, r in recs.items():
        g = gt.get(u)
        if g not in ("pass", "fail"):
            continue
        agg = r.get("aggregated") or {}
        v = agg.get("verdict")
        if v in (None, "errored") or agg.get("severity") == "unscored":
            continue
        p = "pass" if str(v).startswith("pass") else "fail"
        vios = [x for x in (r.get("per_roi_verdicts") or [])
                if (x.get("verdict") or {}).get("verdict") == "violation"
                and (x.get("verdict") or {}).get("certainty") == "certain"
                and x.get("_routed_outcome") == "fail"]
        if g == "pass" and p == "fail":
            fp_uids.append(u)
            for roi in vios[:2]:   # 每个FP最多取2个拖分ROI
                items.append(("FP", u, roi))
        elif g == "fail" and p == "fail" and vios and len(true_uids) < 10:
            true_uids.append(u)
            items.append(("TRUE_VIO", u, vios[0]))   # 对照取1个

    print(f"探针工作项: {len(items)} (FP组ROI + 10真violation对照)")
    print(f"FP case={len(fp_uids)} 对照case={len(true_uids)}")
    OUT.write_text("")

    def run(it):
        group, u, roi = it
        a = ann.get(u, {})
        try:
            src, tgt = resolve_paths(u, a["op"], a.get("source_subset", ""))
            res = arbitrate(u, a["op"], a.get("instruction", ""), roi, src, tgt)
            return {"group": group, "uid": u, "op": a.get("op"),
                    "roi_label": roi.get("label"), "dp": roi.get("dp_category"),
                    "gt": gt.get(u), "arb": res, "err": None}
        except Exception as e:
            return {"group": group, "uid": u, "roi_label": roi.get("label"),
                    "arb": None, "err": f"{type(e).__name__}: {e}"}

    done = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        for out in ex.map(run, items):
            done += 1
            with OUT.open("a") as f:
                f.write(json.dumps(out, ensure_ascii=False) + "\n")
            a = out.get("arb")
            tag = ("authorize" if (a and a.get("authorize")) else "DENY") if a else f"ERR({out['err']})"
            print(f"[{done}/{len(items)}] {out['group']:9s} {out['uid'][:18]} "
                  f"{(out.get('roi_label') or '')[:28]:28s} -> {tag}", flush=True)
    print("done ->", OUT)


if __name__ == "__main__":
    main()
