"""Example usage of H→E→P aggregation logic."""
from aggregator_hep import aggregate_hep
import json


def example_1_pass():
    """示例 1：所有检查通过 → pass"""
    print("=" * 60)
    print("示例 1：所有检查通过")
    print("=" * 60)

    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在且类型正确',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持不变',
            'verdict': 'authorized',
            'score': 8,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '背景保持不变',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()


def example_2_edit_quality_low():
    """示例 2：编辑质量低 → fail"""
    print("=" * 60)
    print("示例 2：编辑质量低（E < 7）")
    print("=" * 60)

    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在但类型不对',
            'verdict': 'violation',
            'score': 4,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '微笑程度不够',
            'verdict': 'violation',
            'score': 6,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持良好',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()


def example_3_hard_gate_violation():
    """示例 3：硬性门槛失败 → fail"""
    print("=" * 60)
    print("示例 3：硬性门槛失败（人脸性别变了）")
    print("=" * 60)

    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '人物性别从男变女',
            'verdict': 'violation',
            'score': 0,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': True},
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子添加正确',
            'verdict': 'authorized',
            'score': 10,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持良好',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()


def example_4_preserve_quality_low():
    """示例 4：保持质量低 → fail"""
    print("=" * 60)
    print("示例 4：保持质量低（P < 7）")
    print("=" * 60)

    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子添加正确',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色明显变白',
            'verdict': 'violation',
            'score': 5,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '背景部分变化',
            'verdict': 'violation',
            'score': 6,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()


def example_5_unknown():
    """示例 5：检测失败 → unknown"""
    print("=" * 60)
    print("示例 5：检测失败（信息不足）")
    print("=" * 60)

    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'unknown',
            'score': None,
            'reason': '人脸检测失败，无法提取肤色特征',
            'requirement_mode': 'keep',
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子添加正确',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print()


if __name__ == '__main__':
    print("\n🎯 H→E→P 聚合逻辑示例\n")

    example_1_pass()
    example_2_edit_quality_low()
    example_3_hard_gate_violation()
    example_4_preserve_quality_low()
    example_5_unknown()

    print("=" * 60)
    print("✅ 所有示例运行完成")
    print("=" * 60)
