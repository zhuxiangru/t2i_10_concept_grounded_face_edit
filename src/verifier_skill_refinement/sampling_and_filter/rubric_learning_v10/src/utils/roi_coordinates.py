"""Image-relative coordinates used by Judge outputs and human review overlays."""
from typing import Any, List, Tuple

NORMALIZED_COORD_MAX = 1000


def normalize_boxes(value: Any) -> Tuple[bool, List[List[int]], str]:
    """将单框/多框统一为列表；None 和 [] 表示该侧没有对应区域。

    坐标必须是 [0, 1000] 内的整数且面积为正；不缩放、裁剪或猜测单位。
    """
    if value is None or value == []:
        return True, [], ""
    if isinstance(value, (tuple, list)) and len(value) == 4 and all(
        isinstance(x, int) and not isinstance(x, bool) for x in value
    ):
        value = [value]
    if not isinstance(value, list) or not value:
        return False, [], "must be one bbox or a non-empty list of bboxes"

    out: List[List[int]] = []
    for index, box in enumerate(value):
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            return False, [], f"bbox[{index}] must contain four integers"
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in box):
            return False, [], f"bbox[{index}] coordinates must be integers"
        x1, y1, x2, y2 = box
        if not (
            0 <= x1 < x2 <= NORMALIZED_COORD_MAX
            and 0 <= y1 < y2 <= NORMALIZED_COORD_MAX
        ):
            return (
                False,
                [],
                f"bbox[{index}] must satisfy 0 <= min < max <= {NORMALIZED_COORD_MAX}",
            )
        out.append([x1, y1, x2, y2])
    return True, out, ""
