"""Phase A -> Classifier -> C -> Router -> D orchestrator: judge one UID end-to-end.

v5 P6.6 pipeline:
  Phase A: ROI Detector (1 MLLM call) -> list of ROIs
  Phase A.5: M/P/F Classifier (per-ROI MLLM call, concurrent) -> label + optional sub-ROI split
  Phase B: cv2 Measurer for each (sub-)ROI + full-image baseline
  Phase C: Per-(sub-)ROI Judge with dimension-aware hypothesis
  Phase C.5: Router -> map (M/P/F, Judge verdict) to routed outcome
  Phase D: Aggregate -> DP scores -> final verdict + severity

Safety fallback:
  If Classifier labels ALL ROIs as F, revert to original P6.5 flow
  (no gate: run Judge over Detector ROIs directly). Marked
  `_mpf_fallback_all_f=True` on the record for audit.

Agent (this file) does NOT look at images -- all vision goes through MLLM
calls. cv2 is used only for measurement.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

from ..tools.mllm_roi_detect import detect_rois
from ..tools.mllm_crop_judge import judge_crop, DP_MINI_SOP
from ..tools.cv2_crop import crop_by_bbox_1000
from ..tools.cv2_measure import compute_baseline_stats, measure_pair
from ..tools.stylize_detect import is_stylized, stylized_by_op
from ..tools.mpf_classifier import classify_roi, expand_subrois
from ..tools.mpf_router import route_verdict, all_f_fallback
from ..tools.task_context_registry import DEFAULT_TASK
from .aggregator import aggregate


CLASSIFIER_WORKERS = 3   # matches Detector N=3 pattern

_DIMENSION_HINTS = {
    # v5 P6.7: dimension hints are PRIORITY guidance, not exclusive filter.
    # Old wording ("OUT OF SCOPE") caused Judge to ignore obvious changes
    # in other dimensions (e.g. mouth [pose] sub-ROI ignoring smile
    # expression change because "not pose"). New wording: focus first on
    # the named dimension but still report any clear violations in other
    # dimensions.
    "style": ("PRIMARY focus: visual style / texture / rendering / palette. "
              "If clear violations exist in other dimensions (identity/pose/"
              "content), still note them but keep the style dimension as "
              "your main concern."),
    "identity": ("PRIMARY focus: recognizable identity, facial structure, "
                 "distinguishing marks. Style-only changes may be authorized "
                 "if instruction allows stylization. Still note other-"
                 "dimension violations if unmistakable."),
    "pose": ("PRIMARY focus: body/head posture, gaze direction, orientation. "
             "If facial expression or content clearly changed (e.g. mouth "
             "smile appearing), that is relevant to your judgment even in a "
             "pose ROI — do not artificially ignore it."),
    "content": ("PRIMARY focus: WHAT the object is (semantic category). "
                "Style/pose changes on the same object may be authorized. "
                "Still note if content itself changed."),
    "structure": ("PRIMARY focus: geometric / anatomical / physical structure. "
                  "Style/color changes may be authorized. Still note if "
                  "structural violations are clear."),
}


def _build_hypothesis(roi: Dict) -> str:
    """Attach dimension focus hint to hypothesis for sub-ROIs.

    Regular (non-sub) ROIs pass through unchanged.
    """
    base = roi.get("hypothesis", "") or ""
    dim = roi.get("_mpf_dimension")
    if not dim:
        return base
    hint = _DIMENSION_HINTS.get(dim, "")
    if not hint:
        return base
    return f"{base}\n\n[Dimension focus: {dim}] {hint}"


def _judge_one_roi(
    roi: Dict,
    src_path: str,
    tgt_path: str,
    baseline,
    instruction: str,
    engine: Optional[str],
    interaction_logger,
    log,
    idx: int,
    total: int,
    src_image_wh: Optional[tuple] = None,
) -> Dict:
    """Run Phase B (crop + cv2) + Phase C (Judge) for a single (sub-)ROI.

    Returns a per_roi_verdict rec (before Router mapping).
    """
    dp = roi["dp_category"]
    bbox = roi["bbox"]
    label = roi.get("label")
    hypothesis = _build_hypothesis(roi)

    rec = {
        "roi_idx": idx,
        "dp_category": dp,
        "bbox": bbox,
        "label": label,
        "hypothesis": hypothesis,
        "_mpf_label": roi.get("_mpf_label"),
        "_mpf_reason": roi.get("_mpf_reason"),
        "_mpf_dimension": roi.get("_mpf_dimension"),
        "_mpf_parent_label": roi.get("_mpf_parent_label"),
        # ⭐ NEW: Preserve metadata fields from Detector
        "tier": roi.get("tier"),
        "relocation_strategy": roi.get("relocation_strategy"),
        "strict_preserve": roi.get("strict_preserve"),
        "granularity": roi.get("granularity"),
        "target_body_part": roi.get("target_body_part"),
        "exclude_dp1": roi.get("exclude_dp1"),
    }

    if dp != "no_change" and dp not in DP_MINI_SOP:
        log(f"    [{idx+1}/{total}] {dp:<22} SKIP (no mini-SOP)")
        rec["skipped"] = "no_mini_sop"
        return rec

    if dp == "no_change":
        rec["verdict"] = {"verdict": "no_change", "certainty": "plausible",
                          "visual_observation": "Detector 报告无变化",
                          "reasoning": "Detector Phase A output"}
        return rec

    try:
        # ⭐ NEW: Use src_bbox and tgt_bbox for Tier 2 ROIs
        src_bbox = roi.get('src_bbox', bbox)
        tgt_bbox = roi.get('tgt_bbox', bbox)

        src_crop = crop_by_bbox_1000(src_path, src_bbox, pad_ratio=0.30)
        tgt_crop = crop_by_bbox_1000(tgt_path, tgt_bbox, pad_ratio=0.30)

        # Store both bboxes in rec for audit
        if src_bbox != tgt_bbox:
            rec["src_bbox"] = src_bbox
            rec["tgt_bbox"] = tgt_bbox
            rec["bbox_relocated"] = True
    except Exception as e:
        rec["error"] = f"crop: {e}"
        log(f"    [{idx+1}/{total}] crop failed: {e}")
        return rec

    try:
        stats = measure_pair(
            src_crop, tgt_crop,
            baseline=baseline if isinstance(baseline, dict) and "baseline_ssim" in baseline else None,
        )
    except Exception as e:
        stats = {"error": str(e)}
    rec["cv2_stats"] = stats

    # ⭐ NEW: Compute similarity metrics for DP4_preserve ROIs
    similarity = None
    if dp == "DP4_preserve":
        try:
            from rubric_learning_v5.tools.similarity_metrics import compute_similarity_metrics
            tier = roi.get("tier", 2)  # default to Tier 2 if not specified
            similarity = compute_similarity_metrics(src_crop, tgt_crop, tier=tier)
            rec["similarity"] = similarity
        except Exception as e:
            rec["similarity"] = {"error": str(e)}

    t_r = time.time()
    try:
        # Pass similarity to judge_crop for DP4_preserve
        judge_kwargs = {
            "src_crop": src_crop, "tgt_crop": tgt_crop,
            "dp_category": dp, "hypothesis": hypothesis, "label": label,
            "instruction": instruction, "cv2_stats": stats,
            "bbox_1000": bbox,
            "src_image_wh": src_image_wh,
            "engine": engine, "interaction_logger": interaction_logger,
        }
        if similarity:
            judge_kwargs["similarity"] = similarity
            judge_kwargs["roi_tier"] = roi.get("tier")
            judge_kwargs["relocation_strategy"] = roi.get("relocation_strategy")
            judge_kwargs["incidental_reason"] = roi.get("incidental_reason")

        v = judge_crop(**judge_kwargs)
        rec["verdict"] = v
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        log(f"    [{idx+1}/{total}] {dp:<22} mpf={rec.get('_mpf_label','?')} "
            f"-> {v['verdict']:<14} ({v['certainty']}, {rec['elapsed_sec']}s)")
    except Exception as e:
        rec["error"] = f"judge: {type(e).__name__}: {e}"
        rec["elapsed_sec"] = round(time.time() - t_r, 2)
        log(f"    [{idx+1}/{total}] {dp:<22} JUDGE FAILED: {e}")
    return rec


def judge_uid(
    uid: str,
    op: str,
    instruction: str,
    src_path: str,
    tgt_path: str,
    task_context: str = DEFAULT_TASK,
    engine: Optional[str] = None,
    judge_engine: Optional[str] = None,
    interaction_logger=None,
    verbose: bool = True,
) -> Dict:
    """Judge one UID end-to-end with M/P/F gating (v5 P6.6).

    Args:
      uid, op, instruction: metadata
      src_path, tgt_path: image paths
      task_context: routes Classifier to strictness profile
        (default `precision_edit`; auto-extended via registry on unseen ID)
      engine: MLLM engine override (default None = config.py ENGINE)
      interaction_logger: optional MLLM call logger
      verbose: print progress

    Returns record:
      {
        uid, op, instruction, src_path, tgt_path, task_context,
        stylize_hint, baseline,
        rois: [<Detector output>],
        classify_results: [<Classifier output aligned with rois>],
        expanded_rois: [<sub-ROI expansion>],
        _mpf_fallback_all_f: bool,
        per_roi_verdicts: [ ... with _routed_outcome / _routed_reason ],
        aggregated: { ... },
        elapsed: {phase_a, phase_classify, phase_b_plus_c, total}
      }
    """
    t_all = time.time()
    log = print if verbose else (lambda *a, **k: None)

    # --- Stylize hint on src ---
    try:
        stylize_hint = is_stylized(src_path)
    except Exception as e:
        log(f"  stylize_detect failed: {e}")
        stylize_hint = None
    op_stylized = stylized_by_op(op)
    if op_stylized and stylize_hint:
        stylize_hint["is_stylized"] = True
        stylize_hint["reason"] = (stylize_hint.get("reason") or "") + f"; op={op}"

    # --- Phase A: ROI Detect ---
    log(f"  Phase A: ROI Detect...")
    t0 = time.time()
    try:
        rois = detect_rois(
            src_path=src_path, tgt_path=tgt_path,
            instruction=instruction, op=op,
            stylize_hint=stylize_hint,
            engine=engine, interaction_logger=interaction_logger,
        )
        elapsed_a = time.time() - t0
        log(f"    -> {len(rois)} ROIs in {elapsed_a:.1f}s")
    except Exception as e:
        return {
            "uid": uid, "op": op, "instruction": instruction,
            "src_path": src_path, "tgt_path": tgt_path,
            "task_context": task_context,
            "error": f"Phase A failed: {type(e).__name__}: {e}",
            "elapsed": {"total": round(time.time() - t_all, 2)},
        }

    # --- Phase A+: Tier 2 ROI Relocation ⭐ NEW ---
    tier2_count = sum(1 for r in rois if r.get('tier') == 2 and r.get('dp_category') == 'DP4_preserve')
    if tier2_count > 0:
        log(f"  Phase A+: Relocating {tier2_count} Tier 2 ROIs...")
        t_reloc = time.time()
        from rubric_learning_v5.tools.roi_relocate import relocate_tier2_rois
        rois = relocate_tier2_rois(
            src_path=src_path, tgt_path=tgt_path,
            rois=rois, instruction=instruction,
            engine=engine, interaction_logger=interaction_logger,
        )
        elapsed_reloc = time.time() - t_reloc
        log(f"    -> Relocation done in {elapsed_reloc:.1f}s")
    else:
        # No Tier 2, just add src_bbox = tgt_bbox for all
        # relocate_tier2_rois already handles this, but call it anyway for consistency
        from rubric_learning_v5.tools.roi_relocate import relocate_tier2_rois
        rois = relocate_tier2_rois(
            src_path=src_path, tgt_path=tgt_path,
            rois=rois, instruction=instruction,
            engine=engine, interaction_logger=interaction_logger,
        )

    # --- Phase A.5: M/P/F Classifier (concurrent per-ROI) ---
    log(f"  Phase A.5: MPF Classifier (task_context={task_context})...")
    t_cls = time.time()

    def _classify_one(roi):
        return classify_roi(
            src_path=src_path,
            bbox=roi["bbox"],
            label=roi.get("label", ""),
            dp_hint=roi.get("dp_category", "?"),
            instruction=instruction,
            task_context=task_context,
            engine=engine,
            interaction_logger=interaction_logger,
        )

    classify_results: List[Dict] = [None] * len(rois)
    if rois:
        with ThreadPoolExecutor(max_workers=CLASSIFIER_WORKERS) as ex:
            futs = {ex.submit(_classify_one, r): i for i, r in enumerate(rois)}
            for fu in futs:
                i = futs[fu]
                try:
                    classify_results[i] = fu.result()
                except Exception as e:
                    classify_results[i] = {
                        "label": "P",
                        "reason": f"classifier failure: {type(e).__name__}: {e}",
                        "_classifier_error": True,
                    }
    elapsed_cls = time.time() - t_cls
    log(f"    -> classified {len(rois)} ROIs in {elapsed_cls:.1f}s")

    # --- Expand sub-ROIs ---
    expanded_rois: List[Dict] = []
    for parent, cres in zip(rois, classify_results):
        expanded_rois.extend(expand_subrois(parent, cres))

    # Distribution log
    label_counts: Dict[str, int] = {}
    for r in expanded_rois:
        label_counts[r.get("_mpf_label", "?")] = label_counts.get(r.get("_mpf_label", "?"), 0) + 1
    log(f"    -> expanded to {len(expanded_rois)} (labels={label_counts})")

    # --- Safety fallback: all-F case -> revert to original pipeline ---
    fallback_all_f = all_f_fallback(expanded_rois)
    if fallback_all_f:
        log(f"    -> all-F fallback: reverting to original P6.5 flow")
        rois_to_judge = []
        for i, r in enumerate(rois):
            rr = dict(r)
            # Force P so Router treats them as preserve checks
            rr["_mpf_label"] = "P"
            rr["_mpf_reason"] = "all-F fallback: forced P"
            rois_to_judge.append(rr)
    else:
        rois_to_judge = expanded_rois

    # --- Phase B: baseline stats (full image) ---
    log(f"  Phase B: baseline + cv2 per ROI...")
    t_bc = time.time()
    try:
        baseline = compute_baseline_stats(src_path, tgt_path)
    except Exception as e:
        baseline = {"error": str(e)}
        log(f"    baseline failed: {e}")

    # Load source image dimensions once so Judge can reason about
    # crop-vs-original scale (v5 P6.7: mitigate zoom-in hallucination).
    src_image_wh: Optional[tuple] = None
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(src_path) as _im:
            src_image_wh = _im.size  # (W, H)
    except Exception as e:
        log(f"    src wh load failed: {e}")

    # v5 P6.7: load source image dimensions once for Judge crop context
    # (helps Judge understand where the crop sits in the original image
    #  and avoid hallucinating scale/composition changes)
    src_image_wh = None
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(src_path) as _im:
            src_image_wh = _im.size  # (W, H)
    except Exception as e:
        log(f"    load src wh failed: {e}")

    # --- Phase C: Judge each (sub-)ROI (F skipped) ---
    per_roi_verdicts: List[Dict] = []
    for j, roi in enumerate(rois_to_judge):
        if roi.get("_mpf_label") == "F":
            per_roi_verdicts.append({
                "roi_idx": j,
                "dp_category": roi.get("dp_category"),
                "bbox": roi.get("bbox"),
                "label": roi.get("label"),
                "hypothesis": roi.get("hypothesis"),
                "_mpf_label": "F",
                "_mpf_reason": roi.get("_mpf_reason"),
                "_mpf_dimension": roi.get("_mpf_dimension"),
                "_mpf_parent_label": roi.get("_mpf_parent_label"),
                "_routed_outcome": "skipped_F",
                "_routed_reason": "F: no judge needed",
                "verdict": None,
            })
            log(f"    [{j+1}/{len(rois_to_judge)}] {roi.get('dp_category','?'):<22} "
                f"mpf=F -> skipped")
            continue

        rec = _judge_one_roi(
            roi=roi,
            src_path=src_path, tgt_path=tgt_path,
            baseline=baseline, instruction=instruction,
            engine=(judge_engine or engine), interaction_logger=interaction_logger,
            log=log, idx=j, total=len(rois_to_judge),
            src_image_wh=src_image_wh,
        )

        # Apply DP-aware Router mapping (only if we have a verdict)
        routed = route_verdict(
            rec.get("_mpf_label"),
            rec.get("verdict"),
            dp_category=rec.get("dp_category"),
        )
        rec["_routed_outcome"] = routed["_routed_outcome"]
        rec["_routed_reason"] = routed["_routed_reason"]
        if routed.get("verdict") is not None:
            rec["verdict"] = routed["verdict"]

        # DP1_execution: M+no_change means "instruction was not executed".
        # The aggregator scores by raw Judge verdict; DP1 already treats
        # no_change as -6, so no synthetic violation is needed. For other
        # DP buckets Router now returns skipped_mismatch or sanity=pass
        # instead of fail, so no translation happens at all.

        per_roi_verdicts.append(rec)

    elapsed_bc = time.time() - t_bc
    log(f"  Phase B+C: {elapsed_bc:.1f}s total")

    # --- Phase C.5: Op-conditional overrides (2026-07-21 v5 P6.9) ---
    #
    # 架构变化 (对比 P6.8 教训):
    #   P6.8: Judge 自己在 CoT 里输出 change_type + verdict=authorized
    #         → Judge 用 CoT 空间为变化找理由，把 target-adjacent 变化都豁免
    #         → wrong18 从 72.2% 掉到 55.6%，7 个新 FP
    #   P6.9: Judge 只做视觉感知 (violation / no_change / unverifiable，不允许 authorized)
    #         → change_type 由独立的 text-only Classifier 补齐
    #         → Phase C.5 基于 change_type 决定 override
    #
    # change_type 语义 (由独立 Classifier 判断):
    #   - target_side_effect     : 目标动作的物理遮挡/暴露 (仅几何变化,不含属性改变)
    #   - authorized_change      : 指令明确授权
    #   - local_regen_noise      : diffusion 微差
    #   - new_object_added       : 加了 src 没有的物件 (真违规)
    #   - object_modified        : src 物件被主动改动 (真违规)
    #   - object_removed         : src 物件消失 (真违规)
    #   - global_tone_drift      : 整个 ROI 系统性色调/光照偏移 (真违规)
    #
    # Override 规则:
    #   Fix A (identity_swap / age_gender, M + DP4/DP6):
    #     - subject 就是要变，只要 change_type ∉ 真违规就 override
    #   Fix B (identity_swap / age_gender, P + DP4):
    #     - 只 override change_type ∈ {target_side_effect, local_regen_noise, authorized_change}
    #     - person label 保留 (scope violation)
    #   Fix C (stylize_preserve_id, M + DP8_stylize):
    #     - subject stylization 授权

    _PERSON_LABEL_RE = re.compile(
        r'\bperson\b|\bpeople\b|\bface\b|\bhuman\b|\bfigure\b'
        r'|\baudienc\b|\bbystander\b', re.I,
    )
    # Stricter filter for local-edit ops (clothing/accessory/body):
    # block subject-adjacent body features (eyes, hair, skin…) in addition to face/person.
    # For deep-transform ops (identity_swap/age_gender) these features are M, so
    # we keep the looser PERSON_LABEL_RE there.
    _SUBJECT_BODY_RE = re.compile(
        r'\bperson\b|\bpeople\b|\bface\b|\bhuman\b|\bfigure\b'
        r'|\baudienc\b|\bbystander\b'
        r'|\beye\b|\beyes\b|\bpupil\b|\biris\b|\beyebrow\b|\beyelash\b'
        r'|\bhair\b|\bskin\b|\bcomplexion\b|\bforehead\b|\bear\b|\blip\b'
        r'|\bnose\b|\bteeth\b|\bexpression\b|\bidentity\b', re.I,
    )
    # v5 P6.9-loose (2026-07-21): Fix A vs Fix B use different real-violation sets.
    # Fix A (M subject) — strict: 4 types are real violations.
    # Fix B (P env)     — loosened: only new_object_added and global_tone_drift.
    # Rationale: identity_swap/age_gender are DEEP transforms; diffusion
    # inevitably redraws background objects (water splash, cookie tray,
    # anvil, forge) — that is object_modified per Classifier, but the user
    # accepts these as env spillover. Only genuinely new objects (unauthorized
    # additions) and systematic tone drift stay as real violations.
    _REAL_VIOLATION_A = {
        "new_object_added", "object_modified", "object_removed",
        "global_tone_drift",
    }
    _REAL_VIOLATION_B = {"new_object_added", "global_tone_drift"}

    # Lazy import Classifier (avoid loading if op not in scope)
    _classify_fn = None

    def _get_classifier():
        nonlocal _classify_fn
        if _classify_fn is None:
            from ..tools.change_type_classifier import classify_change_type as _f
            _classify_fn = _f
        return _classify_fn

    def _fill_change_type_if_needed(rec):
        """Look up or compute change_type for this ROI's verdict.
        Only called on ROIs that are Fix A/B/C candidates. Text-only LLM.
        Modifies rec['verdict']['change_type'] in place and returns it.
        """
        v = rec.get("verdict") or {}
        ct = v.get("change_type")
        if ct:
            return ct
        try:
            classify_fn = _get_classifier()
            result = classify_fn(
                instruction=instruction,
                op=op,
                mpf_label=rec.get("_mpf_label") or "?",
                dp_category=rec.get("dp_category") or "?",
                roi_label=rec.get("label") or "",
                judge_observation=v.get("visual_observation") or "",
                judge_reasoning=v.get("reasoning") or "",
            )
            ct = result.get("change_type", "none")
            # write back to Judge's verdict so downstream sees it
            v["change_type"] = ct
            v["_change_type_reason"] = result.get("reasoning", "")
            rec["verdict"] = v
        except Exception as e:
            log(f"    change_type classify failed: {e}")
            ct = "none"
        return ct

    # Fix A + B: deep-transform ops vs local-edit ops
    # v5 P6.11 (2026-07-22): narrow extension — only accessory_edit added to local-edit.
    # clothing_edit / body_edit / other_human / pose_action were tried but caused FP
    # (offline rescore: train96 FP 14→21). These ops' P+DP4 violations are real, not spillover.
    # accessory_edit is safe to extend: small accessory replacement has documented
    # background-object color spillover (decorative panel, text label) that Classifier
    # classifies as object_modified/local_regen_noise.
    _OP_DEEP_TRANSFORM = {"identity_swap", "age_gender"}
    _OP_LOCAL_EDIT = {"accessory_edit"}
    _OP_ABSTRACT_TRANSFORM = _OP_DEEP_TRANSFORM | _OP_LOCAL_EDIT
    if op in _OP_ABSTRACT_TRANSFORM:
        label_block_re = _SUBJECT_BODY_RE if op in _OP_LOCAL_EDIT else _PERSON_LABEL_RE
        n_a = n_b = n_a_skip = n_b_skip = 0
        for r in per_roi_verdicts:
            v = r.get("verdict") or {}
            if not isinstance(v, dict) or v.get("verdict") != "violation":
                continue
            dp = r.get("dp_category", "")
            mpf = r.get("_mpf_label", "?")
            label = r.get("label", "") or ""

            # Only call classifier for candidate override ROIs to control cost
            is_a_candidate = mpf == "M" and dp in {"DP4_preserve", "DP6_spatial"}
            # Fix B (P6.11): cover P+DP4 + P+DP6_spatial (DP6: zoom side effect for deep transforms)
            is_b_candidate = mpf == "P" and dp in {"DP4_preserve", "DP6_spatial"} and \
                             not label_block_re.search(label)
            if not (is_a_candidate or is_b_candidate):
                continue

            ct = _fill_change_type_if_needed(r)

            # Fix A: subject M-labeled DP4/DP6 (strict — 4 real violation types)
            if is_a_candidate:
                if ct in _REAL_VIOLATION_A:
                    n_a_skip += 1
                    continue
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:A:ct={ct}] Subject "
                                       f"change authorized. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:A:subject_M:{dp}:ct={ct}"
                n_a += 1

            # Fix B: env/background P-labeled DP4 (loosened — only new_object_added
            # and global_tone_drift stay as real violations; object_modified /
            # object_removed on env are treated as diffusion spillover for
            # identity_swap / age_gender deep transforms)
            elif is_b_candidate:
                if ct in _REAL_VIOLATION_B:
                    n_b_skip += 1
                    continue
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:B:ct={ct}] Env spillover "
                                       f"acceptable. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:B:env_P:DP4:ct={ct}"
                n_b += 1

        if n_a or n_b or n_a_skip or n_b_skip:
            log(f"  Phase C.5 [{op}]: A={n_a}/skip={n_a_skip} subject_M, "
                f"B={n_b}/skip={n_b_skip} env_P overrides")

    # Fix C: stylize_preserve_id — M-labeled DP8_stylize violations
    # Fix C-ext (P6.11): also override P+DP3_scope stylize spillover on secondary
    # persons — when full-image stylization bleeds onto a secondary person, that
    # is expected diffusion behaviour, not a real scope violation.
    _OP_STYLIZE_ID = {"stylize_preserve_id"}
    if op in _OP_STYLIZE_ID:
        n_c = n_c_ext = 0
        for r in per_roi_verdicts:
            v = r.get("verdict") or {}
            if not isinstance(v, dict) or v.get("verdict") != "violation":
                continue
            dp = r.get("dp_category", "")
            mpf = r.get("_mpf_label", "?")
            label = r.get("label", "") or ""
            if dp == "DP8_stylize" and mpf == "M":
                new_v = dict(v, verdict="authorized",
                             reasoning=f"[op_override:{op}:C] Stylization of "
                                       f"subject is authorized. {v.get('reasoning','')}")
                r["verdict"] = new_v
                r["_routed_outcome"] = "pass"
                r["_op_override"] = f"{op}:C:subject_M:DP8"
                n_c += 1
            elif dp in {"DP3_scope", "DP8_stylize"} and mpf == "P" and \
                    not _PERSON_LABEL_RE.search(label):
                # Stylize spillover onto secondary non-person region is expected
                ct = _fill_change_type_if_needed(r)
                if ct not in _REAL_VIOLATION_B:
                    new_v = dict(v, verdict="authorized",
                                 reasoning=f"[op_override:{op}:C-ext:ct={ct}] Stylize "
                                           f"spillover on secondary region acceptable. "
                                           f"{v.get('reasoning','')}")
                    r["verdict"] = new_v
                    r["_routed_outcome"] = "pass"
                    r["_op_override"] = f"{op}:C-ext:P:{dp}:ct={ct}"
                    n_c_ext += 1
        if n_c or n_c_ext:
            log(f"  Phase C.5 [{op}]: C={n_c} DP8_stylize subject_M, "
                f"C-ext={n_c_ext} P+scope/stylize spillover overrides")

    # --- Phase D: Aggregate (only ROIs with a routable verdict) ---
    _skip_outcomes = {"skipped_F", "skipped_mismatch"}
    verdicts_for_agg = [
        r for r in per_roi_verdicts
        if r.get("_routed_outcome") not in _skip_outcomes and r.get("verdict")
    ]
    aggregated = aggregate(verdicts_for_agg)

    elapsed_total = time.time() - t_all
    log(f"  Phase D: {aggregated['verdict']} {aggregated['severity']} "
        f"(min={aggregated['min_score']} driver={aggregated['min_score_dp']})")
    log(f"  TOTAL: {elapsed_total:.1f}s")

    return {
        "uid": uid, "op": op, "instruction": instruction,
        "src_path": src_path, "tgt_path": tgt_path,
        "task_context": task_context,
        "stylize_hint": stylize_hint,
        "baseline": baseline if isinstance(baseline, dict) else None,
        "rois": rois,
        "classify_results": classify_results,
        "expanded_rois": expanded_rois,
        "_mpf_fallback_all_f": fallback_all_f,
        "_mpf_label_counts": label_counts,
        "per_roi_verdicts": per_roi_verdicts,
        "aggregated": aggregated,
        "elapsed": {
            "phase_a": round(elapsed_a, 2),
            "phase_classify": round(elapsed_cls, 2),
            "phase_b_plus_c": round(elapsed_bc, 2),
            "total": round(elapsed_total, 2),
        },
    }
