# Template: copy to config.py and configure your own API keys locally.
# encoding=utf-8
"""
Project-level configuration.

Centralises:
- Default LLM engine
- Image input mode (local vs URL)
- API endpoints + keys
- Temperature safety adjustment per model family
"""

# ---- LLM ----
# Default engine can be gpt-5.4 (stable) or gpt-5.6-sol (newer).
ENGINE = "gpt-5.4"

# v5 P6.18: Detector runs on its own engine, independent of the Judge/Classifier
# engine (which stay on ENGINE). gpt-5.6-sol measured 66.7-83.3% on wrong18 vs
# gpt-5.4's 44-56%, so the Detector gets the stronger base while the rest of the
# pipeline stays on the stable one. None = fall back to ENGINE.
# 2026-07-29: temporarily switched to gpt-5.4 for IoU threshold grid on train96
# (much faster; accuracy comparison is between IoU thresholds, engine held constant).
# v5 P6.23 (2026-07-31): 试 Detector=luna-max — 14FN探针端到端修好7/14, 但**全量净负**:
# acc 70.7→64.1, FP 13→18(涨5), FN 14→15。luna框更细→治好一批tone/identity漏检,
# 但在好图上制造大量新FP+新FN(替换=用新盲区换旧盲区)。方案A否决, 回退gpt-5.4。
# 正解=多引擎ROI真并集(叠加非替换)+修_merge_roi_runs的first-wins(见方案B)。
DETECTOR_ENGINE = "gpt-5.4"  # P6.23收口: 单换引擎全部失败(luna64.1/gemini58.7净负, xhigh/sol太慢). gpt-5.4最优, 保P6.22.

# v5 P6.26 (2026-08-03): resize(align_crop_scale) 与 authorized_here 均已删除。
# resize: A2抗噪证有害-4.3(缩tgt丢细节漏检FN); authorized_here: 与Router M-skip功能重叠+
# 授权判断归口授权仲裁器(apply_arbiter,自给自足)。开关+代码已移除, 删前备份见快照p6_26。

# v5 P6.22 (2026-07-30/31): Authorization Arbiter (Phase C.6, post-hoc licensing).
# 事后追认 — 对 driving-violation ROI 判 authorize/deny(因果必然性判准 + 空间约束)。
# 离线验证(全train96): gpt-5.4 = acc 71.7%/FP12/FN14, 略优于 gpt-5.6-sol(70.7%/FP13)
# 且与流水线统一引擎、更省。判准/prompt 是关键, 非模型强弱。ENABLE_ARBITER=False 回退。
ENABLE_ARBITER = True
ARBITER_ENGINE = "gpt-5.4"

# Spatial Geometry Verifier (Phase C.7) — pixel-level verification for DP2/DP6/DP10 violations.
# Uses Canny overlay + heatmap to confirm whether fixed background structures shifted.
# Failure is silent (keeps original verdict, never blocks scoring). ENABLE=False to disable.
ENABLE_SPATIAL_VERIFIER = True
SPATIAL_VERIFIER_ENGINE = "gpt-5.4"


# ---- Image transport mode for MLLM calls ----
# "local": base64-encode local image files
# "url":   pass image URLs directly
IMAGE_MODE = "local"

# ---- API endpoints and keys ----
# {base_url: [api_key, ...]}; llm_client picks one at random per call.
MODEL_API_INFO_DICT = {
    "https://us.nbwcode.top/v1": [
        "REPLACE_WITH_YOUR_API_KEY",
    ],
    # Both keys live on api.vectorengine.cn (.ai had "无可用渠道" for opus, switched back per user 2026-07-27)
    "https://api.vectorengine.cn/v1": [
        "REPLACE_WITH_YOUR_API_KEY",
        "REPLACE_WITH_YOUR_API_KEY",
    ],
    # "https://qfgapi.com/v1": ["REPLACE_WITH_YOUR_API_KEY"],
    # "https://api.chatanywhere.tech/v1": ["REPLACE_WITH_YOUR_API_KEY"] # 37
}

# Engine → (base_url, api_key) 覆盖表。当调用 engine 名字命中这里时,
# 优先走这里而不是从 MODEL_API_INFO_DICT 里 random.choice。
# 用来支持"不同 phase 用不同底座"(e.g. Judge=Claude, Detector=GPT)。
ENGINE_ENDPOINT_OVERRIDE = {
    "claude-fable-5": (
        "https://api.vectorengine.cn/v1",
        "REPLACE_WITH_YOUR_API_KEY",
    ),
    "claude-opus-4-8": (
        "https://api.vectorengine.cn/v1",
        "REPLACE_WITH_YOUR_API_KEY",
    ),
    "gemini-3.6-flash": (
        "https://api.vectorengine.cn/v1",
        "REPLACE_WITH_YOUR_API_KEY",
    ),
}

# ---- Network ----
# (connect_timeout_s, read_timeout_s)
# NOTE: connect timeout used to be 15s, causing MLLM payloads (2 images base64,
# hundreds of KB) to fail on slow upload. Bumped to 90s for reliability.
REQUEST_TIMEOUT = (90, 300)


def get_safe_temperature(temperature, engine):
    """
    Some model families ignore or reject `temperature`.
    - Qwen-thinking variants: temperature must be > 0; clamp to >= 0.6.
    - GPT-5 family: ignores temperature server-side; pass any value.
    - Default: return as-is.
    """
    if engine is None:
        return temperature

    name = engine.lower()
    if "qwen" in name and "thinking" in name:
        return max(temperature, 0.6)
    return temperature
