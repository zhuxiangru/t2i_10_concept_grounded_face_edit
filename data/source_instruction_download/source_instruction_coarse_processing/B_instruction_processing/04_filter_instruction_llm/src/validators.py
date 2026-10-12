# encoding=utf-8
"""批响应校验。

挂到 llm_client.call_llm_refine 的 post_verification_func 上 ——
签名 (json_obj, **kwargs) -> (bool, result, error_msg)，失败时客户端会带着
error_msg 作为提示重试。

要防的两件事：
  1. **批内错位** —— 批处理引入的唯一新风险。要求模型回传 index，这里逐条核对
     条数、无重复、无缺失、顺序。
  2. **enum 越界** —— 既有的 620K 回标出现 23 个 l1 值和 35 个 operation 值
     （定义分别只有 11 和 9 个），就是因为这一层当时没接上。
"""

from . import taxonomy


def _looks_like_labels(value):
    """这个 list 像不像「一批标注」而不是某个字段的值。

    必要：单个塌陷的标注对象里 `edits` 也是 list，不加这道检查就会被误当成
    结果数组拆开（实测 gpt-5.4 在 json_object 模式下就会产出这种塌陷对象）。
    """
    if not isinstance(value, list) or not value:
        return False
    head = value[0]
    return isinstance(head, dict) and (
        "index" in head or "is_human_centric" in head
    )


def check_batch_response(json_obj, expected_size=None, **kwargs):
    """校验一批的响应。

    Args:
        json_obj:      模型返回并解析后的对象，期望是 list
        expected_size: 这批发出去多少条

    Returns:
        (ok, result, error_msg)
        result 是按 index 排好序的 list[dict]
    """
    if json_obj is None:
        return False, None, "response is None or unparseable"

    # 有些模型会把数组包一层对象。先认常见键名，再退而求其次：
    # 若对象里恰好只有一个「看起来是标注列表」的键，就当它是结果数组。
    if isinstance(json_obj, dict):
        for key in ("results", "output", "outputs", "labels", "data", "items"):
            if _looks_like_labels(json_obj.get(key)):
                json_obj = json_obj[key]
                break
        else:
            candidates = [v for v in json_obj.values() if _looks_like_labels(v)]
            if len(candidates) == 1:
                json_obj = candidates[0]

    if not isinstance(json_obj, list):
        return False, None, (
            "expected a JSON array of {0} objects, got a single {1}. Return a "
            "bare JSON array — one object per input instruction, never a single "
            "object.".format(expected_size, type(json_obj).__name__)
        )

    if expected_size is not None and len(json_obj) != expected_size:
        return False, None, (
            "expected exactly {0} objects (one per input instruction), got {1}. "
            "Return one object per input, same order, index copied through."
            .format(expected_size, len(json_obj))
        )

    # ---- index 对齐 ----
    by_index = {}
    for i, item in enumerate(json_obj):
        if not isinstance(item, dict):
            return False, None, (
                "element {0} is {1}, expected an object".format(i, type(item).__name__)
            )
        idx = item.get("index")
        if not isinstance(idx, int):
            return False, None, (
                "element {0} has index={1!r}; every object must carry the integer "
                "index copied from its input".format(i, idx)
            )
        if idx in by_index:
            return False, None, "index {0} appears more than once".format(idx)
        by_index[idx] = item

    if expected_size is not None:
        missing = [i for i in range(expected_size) if i not in by_index]
        if missing:
            return False, None, (
                "missing objects for index {0}; return exactly one object per "
                "input instruction".format(missing)
            )
        extra = [i for i in by_index if i < 0 or i >= expected_size]
        if extra:
            return False, None, (
                "index {0} is out of range 0..{1}".format(extra, expected_size - 1)
            )

    # ---- 逐条 enum 校验 ----
    errors = []
    for idx in sorted(by_index):
        for msg in taxonomy.validate_label(by_index[idx]):
            errors.append("index {0}: {1}".format(idx, msg))
        if len(errors) >= 8:      # 错误提示不宜过长，够模型改正即可
            errors.append("... (more errors suppressed)")
            break

    if errors:
        return False, None, "schema violations:\n  " + "\n  ".join(errors)

    return True, [by_index[i] for i in sorted(by_index)], None


def make_verifier(expected_size):
    """绑定 expected_size，产出符合 call_llm_refine 要求的校验函数。"""
    def _verify(json_obj, **kwargs):
        return check_batch_response(json_obj, expected_size=expected_size, **kwargs)
    return _verify
