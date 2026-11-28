# Template: copy to model_registry.py and configure your own API keys locally.
# encoding=utf-8
"""
Model → endpoint registry. 唯一维护 API 凭证的地方。

设计原则（2026-07-27）:
- 调用方只关心「模型名」，完全不碰 url / api_key。
- 每个模型确定性地映射到自己的 (base_url, api_key)。
- 绝不在多个 key 里 random.choice —— 那会导致某模型被随机分到不属于它
  分组的 key，服务端返回 503「无可用渠道（distributor）」，看起来像 API 抖动，
  实则是配置错配。这类错误重试永远好不了。

新增模型时，只改这一个文件。
"""

# key 是调用时传入的 engine，可作为别名；value 可添加 "model": "真实模型名"。
# 未配置 model（或为空）时，请求体中的模型名沿用 key。
# 每个模型 → 它专属的 (base_url, api_key)
MODEL_REGISTRY = {
    "gpt-5.4-mini": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gpt-5.6-sol": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    # gpt-5.6-sol-xhigh:
    "gpt-5.6-sol-xhigh": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    # gpt-5.6-luna-max:
    "gpt-5.6-luna-max": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    # gpt-5.6-luna:
    "gpt-5.6-luna": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gpt-6-astra": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gpt-5.4": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "claude-opus-4-8": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "claude-fable-5": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "claude-sonnet-5": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "claude-opus-5": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    
    "gemini-3.6-flash": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gemini-3.5-flash-lite": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gemini-3.1-flash-lite": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gemini-2.0-flash-exp": {
        "base_url": "https://api.vectorengine.cn/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "gemini-3.8-flash": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    # 其他
    "MiniMax-M3": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "qwen3.5-flash": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
    "glm-5.3-flash": {
        "base_url": "https://api.tiantoken.com/v1",
        "api_key": "REPLACE_WITH_YOUR_API_KEY",
    },
}


def resolve_endpoint(model):
    """model 名 → (base_url, api_key)。未注册的模型直接报错，绝不猜。"""
    if not model:
        raise ValueError("resolve_endpoint: model 为空")
    entry = MODEL_REGISTRY.get(model)
    if entry is None:
        raise KeyError(
            "model '%s' 不在 MODEL_REGISTRY 里。"
            "请到 tools/llm_client/model_registry.py 添加它的 (base_url, api_key)。"
            % model
        )
    return entry["base_url"], entry["api_key"]


def resolve_model_name(model):
    """索引名 → 请求体中的模型名；未配置 model 时沿用索引名。"""
    if not isinstance(model, str) or not model.strip():
        raise ValueError("resolve_model_name: model 为空")
    entry = MODEL_REGISTRY.get(model)
    if entry is None:
        raise KeyError(
            "model '%s' 不在 MODEL_REGISTRY 里。请先注册它。" % model
        )
    configured_name = entry.get("model")
    if isinstance(configured_name, str) and configured_name.strip():
        return configured_name.strip()
    return model.strip()
