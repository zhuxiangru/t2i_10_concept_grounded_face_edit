"""Build an A-round annotation aid; no scoring or dataset writes.

The HTML embeds task-specific draft checklists and image references. Serve it
with the existing pairwise_annotation_server (only its image/evidence routes
are used). Checklist revisions are fingerprinted to protect saved annotations.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

from PIL import Image
from rubric_learning_v7.validators.candidate_group_validator import (
    load_candidate_groups,
    validate_candidate_group,
)

HERE = Path(__file__).resolve().parents[1]
TEMPLATE = HERE / "annotation" / "atomic_check_annotate.html"
DEFAULT_GROUPS = [
    "pico_sft_231245_v0",
    "pico_76403_attemptA_v0_turn0-1",
    "pico_sft_236537_v0",
    "pico_76403_attemptA_v0",
]
CHECKLIST_VERSION = "a-pilot-20260911-r1"


def item(check_id, label, property_name, scope, dp, mode, expectation,
         subject="target_person", applicability=None, boundary_note=""):
    return {
        "check_id": check_id, "label": label, "subject_ref": subject,
        "property": property_name, "scope": scope, "main_dp": dp,
        "requirement_mode": mode, "expectation": expectation,
        "applicability": applicability or (
            "根据原图和指令确定本项适用。候选遮挡、删去或模糊了应检查的区域，不能据此改成不适用；"
            "证据不足记为无法判断，定义有歧义记为待复核。"
        ),
        "boundary_note": boundary_note,
        "definition_status": "pilot_draft",
        "hep_usage": {"hard_gate": None, "edit_quality": None, "preserve_quality": None},
    }


def checklist():
    face_note = "本项仍为拆分占位：若鼻部、眼睛、脸型等需要独立判断，请在边界建议中记录，不在本页临时增加检查项。"
    fusion_expectation = "允许编辑像素改变，但边界应连续；检查接缝、重影、光晕和局部异常模糊。解剖结构问题归结构项，同一处纹理丢失不要重复建立缺陷。"
    smile = [
        item("SMILE-01", "微笑方向与程度", "facial_expression_degree", "visible_face", "DP5", "modify",
             "相对原图已有的愉悦微笑，笑容应更明显、更喜悦，眼周和嘴部的肌肉变化自然；本任务不要求限制为轻微微笑。"),
        item("SMILE-02", "嘴部结构", "mouth_structure", "visible_mouth", "DP5", "modify",
             "嘴唇、嘴角和可见牙齿应随表情协调变化，没有新增畸形、断裂或不合理连接；笑容强度由表情项判断。"),
        item("SMILE-03", "肤色保持", "skin_tone", "visible_face_skin", "DP5", "keep",
             "可见肤色保持原图基准，允许表情造成的局部明暗响应；不应整体无授权变白、变暗或偏色。"),
        item("SMILE-03b", "皮肤纹理保持", "skin_texture", "visible_face_skin", "DP5", "keep",
             "原有皮肤细节和质感应保留，允许表情形成或舒展局部褶皱；不应把皮肤整体磨平或重绘成另一种质感。"),
        item("SMILE-04", "未授权面部属性保持", "unrequested_facial_attributes", "visible_face", "DP5", "keep",
             "鼻部、脸型等非目标属性保持原图特征。嘴角、面颊、眼周的合理表情联动属于授权变化，不要求眼部像素完全不动。",
             boundary_note=face_note),
        item("SMILE-06a", "背景外观保持", "background_appearance", "visible_background", "DP4", "keep",
             "原图可见背景的内容、材质和自身结构应保持，不出现无授权的替换或重绘。", subject="background_entities"),
        item("SMILE-06b", "人物与画面关系保持", "subject_frame_relation", "full_frame", "DP6", "keep",
             "人物相对画面的尺度、位置和裁切范围保持原图；不把单纯像素尺寸变化当成人物放大。", subject="person_frame_relation"),
        item("SMILE-05", "表情编辑融合", "edit_boundary_continuity", "mouth_eye_boundary", "DP9", "flexible", fusion_expectation),
    ]
    open_smile = copy.deepcopy(smile)
    open_smile[0]["expectation"] = "相对原图，人物应呈现更开朗、更喜悦的笑容（more open, joyful smile）；依据本组指令判断程度，不套用轻微微笑的上限。"
    adjacent = [
        item("ADJ-01", "宽眼状态略微放松", "eye_openness", "visible_eyes", "DP5", "modify",
             "原图较睁大的眼部状态应略微放松，仍保持可见、自然的眼部结构。"),
        item("ADJ-02a", "嘴部从圆张转为略张", "mouth_shape", "visible_mouth", "DP5", "modify",
             "嘴部从原图的 o 形轻轻收拢为放松、略张开的形状；不要求完全闭嘴。"),
        item("ADJ-02b", "舌头不再可见", "tongue_visibility", "visible_mouth", "DP5", "modify",
             "按指令，候选嘴部不再露出舌头；若画面模糊无法识别，记为无法判断。"),
        item("ADJ-03", "其他面部属性保持", "unrequested_facial_attributes", "visible_face", "DP5", "keep",
             "除眼部开放程度和嘴部目标变化外，鼻部、脸型等面部属性保持原图特征，不将目标变化计为保持失败。", boundary_note=face_note),
        item("ADJ-04", "黑白色调保持", "black_white_rendering", "full_frame", "DP9", "keep",
             "全图保持原图的黑白呈现，不出现无授权着色；光照方向在下一项判断。", subject="image",
             boundary_note="全图色调的主责归属仍为试点记录；本轮不据此计算主类分数。"),
        item("ADJ-05", "柔和正面照明保持", "light_subject_relation", "face_and_scene", "DP6", "keep",
             "照明保持原图柔和正面光的方向与软硬特征，允许表情形变造成的局部阴影响应。", subject="lighting_person_relation"),
        item("ADJ-06", "头肩构图保持", "subject_frame_relation", "full_frame", "DP6", "keep",
             "头肩取景、人物相对画面的尺度和位置保持原图，不出现无授权裁切或位移。", subject="person_frame_relation"),
        item("ADJ-07", "表情编辑融合", "edit_boundary_continuity", "mouth_eye_cheek_boundary", "DP9", "flexible", fusion_expectation),
    ]
    composite = [
        item("SMILE-C01", "更开朗、喜悦的笑容", "facial_expression_degree", "visible_face", "DP5", "modify",
             "相对原图出现更 open、joyful 的笑容；独立检查表情要求，不用帽子、裁切或颗粒效果替代。"),
        item("SMILE-C02", "微笑中的嘴部结构", "mouth_structure", "visible_mouth", "DP5", "modify",
             "嘴唇、嘴角和可见牙齿结构协调，没有新增畸形或不合理连接。"),
        item("HAT-01", "针织冬帽存在与外观", "hat_presence_and_appearance", "visible_hat", "DP4", "modify",
             "新增可辨认的针织冬帽（beanie），形态和材质符合该类型；本指令未指定颜色，不因颜色不同判失败。",
             subject="requested_hat", boundary_note="本项沿用外观占位；存在、类型、材质若出现独立失败，请记录拆分建议。"),
        item("HAT-02", "帽子与头部关系", "hat_head_relation", "hat_head_contact", "DP6", "modify",
             "帽子戴在目标人物头部，接触、透视与遮挡关系合理，不悬空或穿入头部。未加帽时不能记为不适用；同一缺失事实可复用缺陷编号。",
             subject="hat_person_relation"),
        item("CROP-01", "放大面部并裁至肩部以上", "crop_and_subject_scale", "full_frame", "DP6", "modify",
             "按指令放大面部、取景裁至肩部以上；依据可见内容判断，文件分辨率增大不等于完成裁切。", subject="person_frame_relation"),
        item("GRAIN-01", "全图复古胶片颗粒", "film_grain", "full_frame", "DP9", "modify",
             "整幅图具有复古胶片颗粒效果，分布与图像内容相容；不能只在帽子或脸部出现局部噪点块。", subject="image"),
        item("KEEP-01", "可见肤色保持", "skin_tone", "visible_face_skin", "DP5", "keep",
             "允许帽子阴影和表情的局部明暗响应；胶片颗粒不自动授权显著改变人物肤色。无法区分滤镜和变色时记录待复核。"),
        item("KEEP-02", "未授权面部属性保持", "unrequested_facial_attributes", "visible_face", "DP5", "keep",
             "鼻部、脸型等非目标属性保持原图；允许微笑联动、帽子遮挡和授权裁切造成的可见范围变化。", boundary_note=face_note),
        item("SCENE-01a", "保留区域的背景外观", "background_appearance", "background_remaining_after_crop", "DP4", "keep",
             "在授权裁切后仍保留的背景中，内容和自身结构不发生无授权替换；允许全图颗粒效果。", subject="background_entities",
             applicability="原图和允许裁切范围中有应保留的背景时适用。若候选因额外裁切删去这些背景，不得改记不适用；合理裁切是否完全排除背景有歧义时记待复核。"),
        item("SCENE-01b", "保留区域的空间关系", "background_person_relation", "shared_visible_region", "DP6", "keep",
             "除整体放大和裁切外，仍可见背景与人物的相对关系保持；背景自身内容改变由背景外观项判断。", subject="background_person_relation",
             applicability="原图和授权裁切范围内存在可比较的背景与人物关系时适用；候选错误删去参照物不构成不适用。"),
        item("FUSION-01", "帽子与面部编辑融合", "edit_boundary_continuity", "hat_and_face_boundary", "DP9", "flexible", fusion_expectation,
             boundary_note="多处独立融合问题请分别描述；本项范围是否过大可在边界建议中反馈。"),
    ]
    return dict(zip(DEFAULT_GROUPS, [smile, open_smile, adjacent, composite]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=HERE / "data/candidate_groups_all.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--group", action="append", dest="groups", choices=DEFAULT_GROUPS)
    args = parser.parse_args(argv)
    wanted = args.groups or DEFAULT_GROUPS
    if len(set(wanted)) != len(wanted):
        parser.error("duplicate --group")
    group_map = {g["group_id"]: g for g in load_candidate_groups(args.manifest)}
    definitions = checklist()
    groups = []
    for gid in wanted:
        if gid not in group_map:
            parser.error(f"group not found: {gid}")
        g = copy.deepcopy(group_map[gid])
        errors = validate_candidate_group(g, require_labels=False, check_paths=True)
        if errors:
            parser.error("\n".join(errors))
        with Image.open(g["src_path"]) as im:
            g["source_size"] = list(im.size)
        for c in g["candidates"]:
            with Image.open(c["tgt_path"]) as im:
                c["target_size"] = list(im.size)
        g["has_authorized_crop"] = gid == "pico_76403_attemptA_v0"
        groups.append(g)
    payload = {"groups": groups, "checks_by_group": {gid: definitions[gid] for gid in wanted},
               "version": 2, "checklist_version": CHECKLIST_VERSION}
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    payload["dataset_signature"] = hashlib.sha256(canonical.encode()).hexdigest()[:20]
    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ATOMIC_DATA__") != 1:
        parser.error("template must contain exactly one __ATOMIC_DATA__ marker")
    if args.output.resolve() in {TEMPLATE.resolve(), args.manifest.resolve()}:
        parser.error("output must not overwrite the template or manifest")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(template.replace("__ATOMIC_DATA__", data), encoding="utf-8")
    print(f"groups: {len(groups)}; candidates: {sum(len(g['candidates']) for g in groups)}")
    print(f"check rows: {sum(len(g['candidates'])*len(definitions[g['group_id']]) for g in groups)}")
    print(f"wrote: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
