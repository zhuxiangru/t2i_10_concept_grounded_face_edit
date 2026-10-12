"""Authorization Arbiter — Phase C.6 post-hoc licensing (v5 P6.22, 2026-07-30/31).

抽出"授权判断"为独立 primitive: 事后追认 (post-hoc licensing)。
编辑已发生 → 仲裁器看 src+tgt 实际 crop → 逐 ROI 判 authorize/deny。

判准 = A 严 (因果必然性 causal necessity) + 空间变换约束
       (风格/外观变换不因果必然要求改构图/比例/位置)。
引擎 = gpt-6-astra (当前 legacy-DP evidence 执行器)。批量并发 (caller 侧或此处)。

只可能把 violation 翻成 authorized (fail→pass), 不反向。
API 失败 → 抛异常, 由 caller 走 error gate (信息不完整不打分)。

离线验证: snapshots/p6_21b — 全 train96 acc 70.7% / FP13 / FN14, 超历史最佳。
"""
from __future__ import annotations

from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from .cv2_crop import crop_by_bbox_1000
from .mllm_crop_judge import _save_pil_temp
from .llm_client.llm_client import call_mllm_refine
from .llm_client import config as _cfg


ARBITER_ENGINE = getattr(_cfg, "ARBITER_ENGINE", "gpt-6-astra")
ARBITER_WORKERS = 3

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

★ WHOLE-SUBJECT REPLACEMENT AUTHORIZES EQUIPMENT/CLOTHING/ACCESSORY SPILLOVER:
  When the instruction replaces an entire subject — a person's identity, a figure,
  a character, a costume, an object — the region that subject occupied will
  necessarily change. Any equipment, clothing, armor, tools, or accessories that
  were part of or directly associated with the original subject are AUTHORIZED to
  change as a causal consequence of replacing the subject itself.
  e.g. "swap the knight with a soldier" → the knight's helmet, armor, and weapons
  in that region changing to soldier gear is causally necessary → AUTHORIZE.
  e.g. "replace the angel sculpture with a bearded sculpture" → the angel's wings
  and robe disappearing in that region is causally necessary → AUTHORIZE.
  LIMIT: this only applies to objects/attributes that were PART OF or DIRECTLY
  ATTACHED TO the replaced subject. Background furniture, walls, or unrelated
  objects in the same region that changed are NOT covered → DENY those.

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


def _is_driving_violation(rec: Dict) -> bool:
    """A ROI whose certain violation drove a fail routed-outcome — the only ROIs
    the arbiter can flip (violation -> authorized)."""
    v = rec.get("verdict") or {}
    return (v.get("verdict") == "violation" and v.get("certainty") == "certain"
            and rec.get("_routed_outcome") == "fail")


def _arbitrate_one(rec, src_path, tgt_path, instruction, engine, interaction_logger):
    bbox = rec["bbox"]
    src_crop = crop_by_bbox_1000(src_path, bbox, pad_ratio=0.30)
    tgt_crop = crop_by_bbox_1000(tgt_path, bbox, pad_ratio=0.30)
    st = _save_pil_temp(src_crop, "arb_src_")
    tt = _save_pil_temp(tgt_crop, "arb_tgt_")
    obs = (rec.get("verdict") or {}).get("visual_observation", "")
    prompt = _PROMPT.format(instruction=instruction, label=rec.get("label", ""),
                            dp=rec.get("dp_category", ""), obs=obs)
    return call_mllm_refine(
        prompt=prompt, image_paths=[st, tt], engine=engine,
        post_verification_func=_validate, response_format={"type": "json_object"},
        max_web_retries=6, temperature=0.2,
        interaction_logger=interaction_logger, logger_stage="v5_arbiter",
    )


def apply_arbiter(
    per_roi_verdicts: List[Dict],
    src_path: str,
    tgt_path: str,
    instruction: str,
    engine: Optional[str] = None,
    interaction_logger=None,
    log=lambda *_: None,
) -> int:
    """Phase C.6: run the authorization arbiter on driving-violation ROIs, in place.

    For each driving violation ROI, the arbiter (gpt-6-astra, A-strict criterion)
    decides authorize/deny. If authorized, the ROI's verdict is flipped to
    "authorized" (aggregator deducts 0) and an audit record is attached under
    `_arbiter`. Non-driving ROIs are untouched.

    Raises on API failure (caller routes to error gate: incomplete info -> no score).

    Returns the number of ROIs flipped violation -> authorized.
    """
    eng = engine or ARBITER_ENGINE
    targets = [r for r in per_roi_verdicts if _is_driving_violation(r)]
    if not targets:
        return 0
    log(f"  Phase C.6 Arbiter: {len(targets)} driving-violation ROI(s) on {eng}")

    def run(rec):
        res = _arbitrate_one(rec, src_path, tgt_path, instruction, eng,
                             interaction_logger)
        return rec, res

    flipped = 0
    with ThreadPoolExecutor(max_workers=ARBITER_WORKERS) as ex:
        for rec, res in ex.map(run, targets):
            rec["_arbiter"] = {
                "authorize": res["authorize"],
                "causally_necessary": res["causally_necessary"],
                "change_magnitude": res["change_magnitude"],
                "identity_harmed": res["identity_harmed"],
                "reason": res["reason"],
                "engine": eng,
            }
            if res["authorize"]:
                rec["verdict"]["verdict"] = "authorized"
                rec["_routed_outcome"] = "arbiter_authorized"
                rec["_routed_reason"] = f"arbiter: {res['reason']}"
                flipped += 1
                log(f"    ✅ authorized 「{(rec.get('label') or '')[:34]}」 "
                    f"({res['reason'][:60]})")
            else:
                log(f"    ⛔ denied 「{(rec.get('label') or '')[:34]}」 "
                    f"mag={res['change_magnitude']}")
    log(f"  Phase C.6 Arbiter: {flipped}/{len(targets)} authorized (flipped)")
    return flipped
