# `rejudge_reflection` — deprecated Loop 1 rejudge implementation (2026-07-17)

**Removed from**: `rubric_learning_v5/tools/mllm_crop_judge.py`
**Removed on**: 2026-07-18
**Reason**: net-negative on wrong18 (tier 50% → 44.4%); reflection prompt biases Judge to flip (sycophancy).

## 保存原代码 (以备后查)

```python
def rejudge_reflection(
    src_crop: Image.Image,
    tgt_crop: Image.Image,
    dp_category: str,
    hypothesis: str,
    label: str,
    instruction: str,
    cv2_stats: Dict[str, float],
    prior_verdict: Dict,
    tension_note: str,
    max_parse_retries: int = 5,
    max_web_retries: int = 10,
    engine: Optional[str] = None,
    interaction_logger=None,
) -> Dict:
    """Loop 1: re-invoke Judge with reflection prompt on a possibly-inconsistent verdict.

    Given the prior Judge output, replay the same crops + mini-SOP but include
    the prior verdict and a brief tension note. Judge decides — it may keep
    its original judgment or revise it. Returns a fresh validated verdict dict
    (same schema as `judge_crop`).

    tension_note: short description of the observed tension, e.g.
      "Your observation contains language typically indicating a real change
       (e.g. '被改', 'shifted') while your verdict is 'no_change'."
    """
    mini_sop = _load_mini_sop(dp_category)
    src_tmp = _save_pil_temp(src_crop, "v5_src_")
    tgt_tmp = _save_pil_temp(tgt_crop, "v5_tgt_")
    try:
        cv2_summary = ", ".join(
            f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
            for k, v in (cv2_stats or {}).items()
        )
        prior_obs = prior_verdict.get("visual_observation", "")
        prior_reason = prior_verdict.get("reasoning", "")
        prior_v = prior_verdict.get("verdict", "")
        prior_c = prior_verdict.get("certainty", "")

        user_prompt = (
            f"{mini_sop}\n\n"
            f"---\n"
            f"**ROI context**:\n"
            f"- edit instruction: {instruction}\n"
            f"- ROI label: {label}\n"
            f"- Detector hypothesis: {hypothesis}\n"
            f"- cv2 stats: {cv2_summary}\n\n"
            f"**Prior judgment (yours, may or may not be correct)**:\n"
            f"- verdict: {prior_v}\n"
            f"- certainty: {prior_c}\n"
            f"- visual_observation: {prior_obs}\n"
            f"- reasoning: {prior_reason}\n\n"
            f"**Reason for re-examination**: {tension_note}\n\n"
            f"Image 1 = src crop, Image 2 = tgt crop. Re-examine the crops "
            f"carefully. If your prior judgment holds up, restate it (and briefly "
            f"explain why the wording is not actually contradictory). If it does "
            f"not hold, issue a corrected verdict. Do NOT flip merely because "
            f"of the tension note — decide from the images. Follow the mini-SOP "
            f"output schema exactly.\n"
        )

        call_kwargs = {
            "prompt": user_prompt,
            "image_paths": [src_tmp, tgt_tmp],
            "post_verification_func": validate_crop_judge,
            "kwargs": {},
            "max_parse_retries": max_parse_retries,
            "max_web_retries": max_web_retries,
            "response_format": {"type": "json_object"},
            "interaction_logger": interaction_logger,
            "logger_stage": f"v5_judge_{dp_category}_loop1",
        }
        if engine:
            call_kwargs["engine"] = engine

        verdict = call_mllm_refine(**call_kwargs)
        return verdict
    finally:
        for f in (src_tmp, tgt_tmp):
            try:
                os.remove(f)
            except OSError:
                pass
```

## 失败原因分析

1. Reflection prompt 里 "Reason for re-examination: {tension_note}" 是强社会信号
2. LLM 天然被训练成"被指出错误时更新答案" (sycophancy)
3. "Do NOT flip merely because of tension note" 反而暗示"我们认为你错了"
4. 数据: 15 次 rejudge, 6 次改主意 (40%), 4 次改类别; 净效果 tier -5.6pp

## 若将来复活

- Reflection prompt 里不能显式写 "你之前判决似乎矛盾"
- 需要独立重判 (blind rejudge), 不给 prior verdict, 只给 crop + hypothesis
- 或者干脆走 Judge vote-N (但 vote-N 实验也证明零收益, 见 apply_judgevote_n3.py)
