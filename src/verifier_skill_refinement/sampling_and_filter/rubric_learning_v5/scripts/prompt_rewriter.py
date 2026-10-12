"""Rewrite a failed edit instruction using the verifier's diagnosis.

Blind retry (same prompt, new seed) wastes calls: if a prompt systematically makes
gpt-image-2 commit a given error, re-rolling reproduces the error. The verifier's
per-DP diagnosis is the signal that breaks that loop -- it says WHAT went wrong and
WHERE, so the next instruction can steer around it.

Three inputs go to the rewriter, all required (dialogue 2026-08-05):
  ORIGINAL IMAGE   the baseline for what must be preserved. Without it the rewriter
                   knows "background changed" but not what the background WAS, so it
                   writes a vague "keep the background" and the model guesses. 73% of
                   failures are preserve-class == alignment to this image, so it is
                   not optional.
  LAST GENERATION  evidence of what actually went wrong ("background became a city").
  DIAGNOSIS        the verifier's per-DP violations, localising the errors.

History accumulates across all rounds (unbounded, per user decision): the rewriter
sees every prior instruction + its diagnosis, so it can tell "I already tried
stressing background preservation and it still failed" and change tack instead of
oscillating between two errors.

Two guardrails:
  - The rewriter is told to write a NATURAL-LANGUAGE editing instruction, never to
    echo DP codes / verifier jargon. Feeding "DP4_preserve violation" into the prompt
    trains the generator to satisfy THIS verifier (gaming its blind spots), which is
    poison for an SFT target. We translate diagnosis -> plain intent here.
  - The edit intent of the ORIGINAL instruction must be preserved. The rewriter adds
    constraints and precision; it must not drop or soften the requested edit.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

V5_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(V5_ROOT / "tools"))

from llm_client.llm_client import call_mllm_refine  # noqa: E402

REWRITE_ENGINE = "gpt-5.4"

# Human-readable gloss per DP so the rewriter reasons about intent, not codes.
# The codes themselves never enter the generation prompt.
_DP_GLOSS = {
    "DP1_execution": "the requested edit was not carried out correctly or not at all",
    "DP3_scope": "the edit spilled beyond what was asked (over-editing)",
    "DP4_preserve": "something that had to stay identical to the original was changed",
    "DP5_body_skin": "body or skin regions that should be untouched were altered",
    "DP7_world_knowledge": "the result is physically or factually implausible",
    "DP8_stylize": "the style/rendering does not match what was asked",
    "DP9_local_texture": "local texture or fine detail looks wrong or artificial",
}


def _diag_to_plain(diag):
    """Turn a verifier diagnosis dict into plain-language notes -- no DP codes."""
    notes = []
    for roi in diag.get("mask_candidates", []):
        dp = roi.get("dp_category")
        gloss = _DP_GLOSS.get(dp, "an issue was found")
        label = roi.get("label") or "a region"
        notes.append(f"- In '{label}': {gloss}.")
    if not notes:
        # fall back to per-DP counts when no ROI-level detail is present
        for dp, e in (diag.get("per_dp") or {}).items():
            notes.append(f"- {_DP_GLOSS.get(dp, 'an issue was found')} "
                         f"({e.get('num_violations')}x).")
    return "\n".join(notes) if notes else "- (no localised detail available)"


def _build_prompt(original_instruction, history):
    """history: list of {instruction, plain_notes} oldest->newest (all prior rounds)."""
    lines = [
        "You are refining an image-EDITING instruction that will be given to an "
        "image editor model. A previous attempt FAILED an automated quality check.",
        "",
        "You are shown, as images: [1] the ORIGINAL source image (the ground truth "
        "for everything that must be preserved), and [2] the MOST RECENT failed "
        "generation. Compare them to see what the editor changed that it should not "
        "have, and what it failed to change.",
        "",
        f'ORIGINAL EDIT REQUEST (must be fully preserved in intent):\n"{original_instruction}"',
        "",
        "ATTEMPT HISTORY (oldest first). Each entry is a past instruction and what "
        "still went wrong with it -- use this to avoid repeating a fix that did not work:",
    ]
    for i, h in enumerate(history, 1):
        lines.append(f'  Attempt {i} instruction: "{h["instruction"]}"')
        lines.append(f"  What was still wrong:\n{h['plain_notes']}")
    lines += [
        "",
        "Write a SINGLE improved editing instruction that:",
        "  1. Still fully performs the ORIGINAL edit request -- never drop or weaken it.",
        "  2. Adds explicit, concrete constraints that prevent the observed errors, "
        "referring to the original image for anything that must stay the same "
        "(e.g. name the actual background/clothing/identity to keep, don't just say "
        "'keep the background').",
        "  3. Is written as a natural instruction to an image editor. Do NOT mention "
        "quality checks, scores, violations, or any diagnostic terminology.",
        "",
        'Return ONLY JSON: {"instruction": "<the improved instruction>", '
        '"reasoning": "<one sentence: what you changed and why>"}',
    ]
    return "\n".join(lines)


def _verify_json(json_obj=None, **kwargs):
    # llm_client calls post_verification_func(json_obj=<parsed>, **kwargs)
    obj = json_obj
    if not isinstance(obj, dict):
        return False, None, "not a dict"
    instr = obj.get("instruction")
    if not isinstance(instr, str) or not instr.strip():
        return False, None, "missing 'instruction'"
    return True, {"instruction": instr.strip(),
                  "reasoning": (obj.get("reasoning") or "").strip()}, None


def diag_to_plain(diag):
    """Public: turn a diagnosis into plain-language notes (caller builds history)."""
    return _diag_to_plain(diag)


# ---------------------------------------------------------------- preflight

# Pre-flight enhancement: fix the instruction BEFORE the first generation, not
# after a failure. Most failures are preserve-class (73%) and stem from the
# instruction never stating what to leave alone -- "turn the person into a LEGO
# figure" says nothing about the background, so the model restyles everything.
# Naming the preserve boundary up front prevents the error instead of repairing it,
# which saves the expensive verify+regenerate cycle on the most common failure mode.
#
# Inputs here are ONLY (original image + instruction) -- there is no failed
# generation or diagnosis yet. The model looks at the image, works out what the
# edit touches and what it leaves, and writes those preserve constraints in.
_PREFLIGHT_PROMPT = """You are turning a short image-EDITING instruction into a
precise one, BEFORE it is sent to an image editor. Editors tend to over-edit:
told to change one thing, they also alter the background, other people, identity,
lighting, or composition that should have stayed the same.

You are shown the ORIGINAL image. Study it, then rewrite the instruction so it:
  1. Still performs the exact edit requested -- do not add, drop, or weaken it.
  2. Names concretely, based on what you SEE in the image, everything that must
     stay unchanged: the specific background/scene, any other people or objects,
     the subject's identity and body where not part of the edit, and the overall
     lighting and composition. Refer to actual contents (e.g. "keep the grey studio
     backdrop and the two people on the left unchanged"), not vague phrases like
     "keep the background".
  3. Restricts the edit to only the region/subject the instruction targets.
  4. Reads as a natural instruction to an image editor -- no jargon, no mention of
     rules or checks.

ORIGINAL EDIT REQUEST:
"{instruction}"

Return ONLY JSON: {{"instruction": "<the precise instruction>", "reasoning": "<one
sentence: what preserve boundaries you added and why>"}}"""


def preflight_enhance(original_instruction, src_path, engine=REWRITE_ENGINE):
    """Sharpen an instruction from the ORIGINAL image alone, before generating.

    Returns {instruction, reasoning}. Raises on repeated API failure (caller
    records and falls back to the original instruction rather than blocking).
    """
    return call_mllm_refine(
        prompt=_PREFLIGHT_PROMPT.format(instruction=original_instruction),
        image_paths=[str(src_path)],          # original image only
        engine=engine,
        temperature=0.4,
        post_verification_func=_verify_json,
        response_format={"type": "json_object"},
    )


def rewrite_instruction(original_instruction, src_path, last_gen_path,
                        history, engine=REWRITE_ENGINE):
    """Produce an improved instruction from the accumulated failure history.

    history: full list of {instruction, plain_notes} for ALL failed rounds so far,
    oldest first, INCLUDING the round that just failed. The caller appends each
    failed round (with plain_notes from diag_to_plain) before calling this.
    last_gen_path is the most recent failed generation (shown as image [2]).

    Returns {instruction, reasoning}. Raises on repeated API failure (llm_client
    policy): caller records and stops that case rather than scoring on partial info.
    """
    prompt = _build_prompt(original_instruction, history)
    return call_mllm_refine(
        prompt=prompt,
        image_paths=[str(src_path), str(last_gen_path)],  # [1] original, [2] last gen
        engine=engine,
        temperature=0.4,
        post_verification_func=_verify_json,
        response_format={"type": "json_object"},
    )
