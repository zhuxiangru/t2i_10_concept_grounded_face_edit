# encoding=utf-8
"""Taxonomy v2 —— enum 的单一真源。

为什么重做（详见 docs/TAXONOMY_V2.md）：

  旧 14 类（01_filter 的 hc_filter_prompt.py）宣称 operation_type 与 category 正交，
  但 face_edit 就是 {makeup, facial_feature, skin_beauty, facial_hair, expression}
  这五个 category 的并集 —— 它是 category 的父层，不是正交轴。输出两遍同一个轴，
  必然产生 category=hair + operation_type=face_edit 这类无法判定对错的标签。

  TAXONOMY_v1（docs/TAXONOMY_v1.md）主结构对（部位层次 × 真正交的 operation 轴），
  但 l1 混了六种划分标准：部位（面部/毛发/身体）、穿戴物（服装/配饰）、状态（姿态表情）、
  跨部位属性（年龄性别）、编辑范围（整人）、人数（多人），外加根本不是编辑类型的
  _DROP_。标准不统一 → 互斥性崩。

v2 的做法：主轴只保留「编辑作用在什么对象上」，其余各自拆成独立的正交字段。

**这个文件是 enum 的唯一定义处**。既有的 620K 回标之所以出现 23 个 l1 值和 35 个
operation 值（定义分别只有 11 和 9 个），就是因为当时没有把输出约束到 enum 并校验。
"""

# ---------------------------------------------------------------- 条目级字段

PERSON_COUNTS = ("single", "multi", "unknown")

# ------------------------------------------------------------------ 编辑级字段

# 主轴：编辑作用在什么对象上。同一划分标准，互斥。
PARTS = (
    "face",         # 面部
    "hair",         # 毛发
    "body",         # 身体
    "clothing",     # 服装
    "accessory",    # 配饰
    "person",       # 整个人（作用对象不是某个部位）
    "other_human",  # 人物编辑但不属以上（兜底）
    "non_human",    # 非人物编辑（只出现在混合指令里，见下）
)

# 人物编辑的 part —— is_human_centric=true 时至少要有一个落在这里面
HUMAN_PARTS = tuple(p for p in PARTS if p != "non_human")

# 每个 part 的二级。深度不齐是有意的 —— face/makeup 以后要下探三级
# （lipstick/eyeshadow/...），那是 08 自造数据的事，本轮不做。
ASPECTS = {
    # 面部的哪个方面。expression 从 v1 的 l1「姿态表情」降下来 ——
    # 表情本来就是五官的状态，与 features 用「永久形态 vs 瞬时状态」判据切开。
    "face": ("makeup", "features", "skin", "expression", "other"),
    # 长在哪
    "hair": ("head_hair", "facial_hair"),
    # 身体的哪个方面。pose_gesture 同样从 v1 的「姿态表情」降下来。
    "body": ("limbs", "shape", "pose_gesture", "other"),
    # 哪件单品（沿用 v1 的列表，只是它在 v1 里被称作三级、而服装没有二级）
    "clothing": (
        "shirt", "dress", "pants", "skirt", "shoes",
        "jacket_coat", "tie", "outfit", "other",
    ),
    "accessory": (
        "hat", "glasses", "sunglasses", "necklace", "ring",
        "bracelet", "earring", "scarf", "bag", "mask", "other",
    ),
    # 作用对象是整个人而非某部位。v1 里跨部位的几类都归到这：
    #   presence —— 整个人被加进来/删掉/挪位置（v1 的「增删人」）。
    #                验证轮实测：不留这个位置，36% 的编辑会全挤进 other_human
    #   age      —— 变老 = 皮肤+头发+脸型同时变，不是某一个部位的编辑
    #   gender / identity / style 同理
    "person": ("presence", "identity", "style", "age", "gender"),
    "other_human": (),
    # 非人物编辑。只在**混合指令**里出现 —— 一条指令既改人又改背景/物件时，
    # 非人物那部分需要有个如实的落点，否则模型要么忽略（信息丢失），
    # 要么硬塞进某个人物 part（误分类）。
    # 整条都不是人物编辑的，走 is_human_centric=false，不在这里展开。
    "non_human": ("object", "scene", "animal", "text", "effect", "other"),
}

# 正交轴：做了什么样的改动。v1 里唯一定义清楚且真正交的部分，原样保留。
OPERATIONS = (
    "add", "remove", "replace", "recolor", "reshape",
    "restyle", "modify_attribute", "relocate", "other",
)

# 编辑范围。替代 v1 里「整人」承担的范围含义。
SCOPES = ("local", "global")


# ---------------------------------------------------------------------- 校验

def validate_edit(edit):
    """校验单个 edit，返回错误信息列表（空表示通过）。"""
    errors = []

    if not isinstance(edit, dict):
        return ["edit must be an object, got {0}".format(type(edit).__name__)]

    part = edit.get("part")
    if part not in PARTS:
        errors.append("part={0!r} not in {1}".format(part, list(PARTS)))
        return errors  # part 不合法就没法校验 aspect

    aspect = edit.get("aspect")
    allowed = ASPECTS[part]
    if aspect is not None and aspect not in allowed:
        errors.append(
            "aspect={0!r} not valid for part={1!r}; allowed: {2}".format(
                aspect, part, list(allowed) or ["null"]
            )
        )

    operation = edit.get("operation")
    if operation not in OPERATIONS:
        errors.append("operation={0!r} not in {1}".format(operation, list(OPERATIONS)))

    scope = edit.get("scope")
    if scope not in SCOPES:
        errors.append("scope={0!r} not in {1}".format(scope, list(SCOPES)))

    return errors


def validate_label(label):
    """校验一条指令的完整标注，返回错误信息列表（空表示通过）。

    结构：
      {
        "is_human_centric": bool,
        "person_count": "single"|"multi"|"unknown",
        "edits": [ {part, aspect, operation, scope}, ... ],
        "reject_reason": str|null
      }
    """
    errors = []

    if not isinstance(label, dict):
        return ["label must be an object, got {0}".format(type(label).__name__)]

    hc = label.get("is_human_centric")
    if not isinstance(hc, bool):
        errors.append("is_human_centric must be bool, got {0!r}".format(hc))

    person_count = label.get("person_count")
    if person_count not in PERSON_COUNTS:
        errors.append(
            "person_count={0!r} not in {1}".format(person_count, list(PERSON_COUNTS))
        )

    edits = label.get("edits")
    if not isinstance(edits, list):
        errors.append("edits must be a list, got {0!r}".format(type(edits).__name__))
        return errors

    if hc is True and not edits:
        errors.append("is_human_centric=true but edits is empty")
    if hc is False and edits:
        errors.append("is_human_centric=false but edits is not empty")
    if hc is False and not label.get("reject_reason"):
        errors.append("is_human_centric=false but reject_reason is empty")

    for i, edit in enumerate(edits):
        for msg in validate_edit(edit):
            errors.append("edits[{0}]: {1}".format(i, msg))

    # hc=true 却一个人物编辑都没有 —— 说明它本该是 hc=false。
    # 防的是「整条都是非人物编辑，却被标成 human-centric 再全塞进 non_human」。
    if hc is True and edits and not errors:
        if not any(e.get("part") in HUMAN_PARTS for e in edits):
            errors.append(
                "is_human_centric=true but every edit is non_human; "
                "set is_human_centric=false with a reject_reason instead"
            )

    return errors
