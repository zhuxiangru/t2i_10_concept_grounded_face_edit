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

# ---- Image transport mode for MLLM calls ----
# "local": base64-encode local image files
# "url":   pass image URLs directly
IMAGE_MODE = "local"

# ---- API endpoints and keys ----
# {base_url: [api_key, ...]}; llm_client picks one at random per call.
MODEL_API_INFO_DICT = {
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
# 用来支持 Planner、question generation、Judge 使用不同模型。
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
