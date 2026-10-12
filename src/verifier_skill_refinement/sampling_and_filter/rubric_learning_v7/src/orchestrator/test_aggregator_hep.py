"""Test suite for H→E→P aggregation logic."""
import pytest
from aggregator_hep import aggregate_hep


def test_hard_gate_failure():
    """测试 1：Hard Gate 失败 → fail (reason: hard_gate)"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '人物性别变了',
            'verdict': 'violation',
            'score': 0,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': True},
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'fail'
    assert result['reason'] == 'hard_gate'
    assert 'DP5_person' in result['failed_checks']
    assert '人物性别变了' in result['failed_hypotheses']


def test_edit_quality_low():
    """测试 2：Edit Quality 低 → fail (reason: edit_quality_low)"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'violation',
            'score': 5,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '微笑程度',
            'verdict': 'authorized',
            'score': 7,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'fail'
    assert result['reason'] == 'edit_quality_low'
    assert result['E'] == 6.0  # (5 + 7) / 2
    assert result['E_detail']['count'] == 2
    assert result['E_detail']['min'] == 5
    assert result['threshold'] == 7.0


def test_preserve_quality_low():
    """测试 3：Preserve Quality 低 → fail (reason: preserve_quality_low)"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'violation',
            'score': 6,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': False, 'preserve_quality': True},
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'fail'
    assert result['reason'] == 'preserve_quality_low'
    assert result['P'] == 6.0
    assert result['E'] == 9.0
    assert result['threshold'] == 7.0


def test_modify_and_keep_both_fail():
    """测试 4：modify + keep 都失败 → E 优先"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'violation',
            'score': 5,
            'requirement_mode': 'modify',
            'hep_usage': {'hard_gate': False, 'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'violation',
            'score': 6,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': False, 'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    # E 的检查优先于 P，所以先返回 edit_quality_low
    assert result['verdict'] == 'fail'
    assert result['reason'] == 'edit_quality_low'
    assert result['E'] == 5.0
    assert result['P'] == 6.0


def test_empty_list():
    """测试 5：空列表 → fail (reason: no_checks)"""
    per_roi_verdicts = []

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'fail'
    assert result['reason'] == 'no_checks'
    assert result['E'] is None
    assert result['P'] is None


def test_unknown_verdict():
    """测试 6：Unknown verdict → unknown (reason: insufficient_evidence)"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'unknown',
            'score': None,
            'reason': '人脸检测失败',
            'requirement_mode': 'keep',
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'unknown'
    assert result['reason'] == 'insufficient_evidence'
    assert result['E'] == 9.0  # modify 检查项已知
    assert result['P'] is None  # keep 检查项未知
    assert len(result['unknown_checks']) == 1
    assert result['unknown_checks'][0]['dp_category'] == 'DP5_person'


def test_pass_all_checks():
    """测试 7：所有检查都通过 → pass"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'authorized',
            'score': 8,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'pass'
    assert result['E'] == 9.0
    assert result['P'] == 8.0
    assert result['E_detail']['count'] == 1
    assert result['P_detail']['count'] == 1


def test_only_modify_checks():
    """测试 8：只有 modify 检查项（E 存在，P 为 None）"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子类型正确',
            'verdict': 'authorized',
            'score': 8,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'pass'
    assert result['E'] == 8.5  # (9 + 8) / 2
    assert result['P'] is None
    assert result['E_detail']['count'] == 2


def test_only_keep_checks():
    """测试 9：只有 keep 检查项（P 存在，E 为 None）"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '肤色保持',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
        {
            'dp_category': 'DP5_person',
            'hypothesis': '背景保持',
            'verdict': 'authorized',
            'score': 8,
            'requirement_mode': 'keep',
            'hep_usage': {'preserve_quality': True},
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    assert result['verdict'] == 'pass'
    assert result['E'] is None
    assert result['P'] == 8.5  # (9 + 8) / 2
    assert result['P_detail']['count'] == 2


def test_hard_gate_priority_over_unknown():
    """测试 10：Hard Gate 优先于 Unknown"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP5_person',
            'hypothesis': '性别变了',
            'verdict': 'violation',
            'score': 0,
            'requirement_mode': 'keep',
            'hep_usage': {'hard_gate': True},
        },
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'unknown',
            'score': None,
            'reason': '检测失败',
            'requirement_mode': 'modify',
        },
    ]

    result = aggregate_hep(per_roi_verdicts)

    # Hard Gate 失败优先于 Unknown
    assert result['verdict'] == 'fail'
    assert result['reason'] == 'hard_gate'


def test_custom_thresholds():
    """测试 11：自定义阈值"""
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '帽子存在',
            'verdict': 'authorized',
            'score': 6.5,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
    ]

    # 使用默认阈值 7.0 → fail
    result1 = aggregate_hep(per_roi_verdicts)
    assert result1['verdict'] == 'fail'
    assert result1['reason'] == 'edit_quality_low'

    # 使用自定义阈值 6.0 → pass
    result2 = aggregate_hep(per_roi_verdicts, edit_threshold=6.0)
    assert result2['verdict'] == 'pass'
    assert result2['E'] == 6.5


if __name__ == '__main__':
    # Run all tests
    print("Running H→E→P aggregator tests...\n")

    tests = [
        ("Hard Gate 失败", test_hard_gate_failure),
        ("Edit Quality 低", test_edit_quality_low),
        ("Preserve Quality 低", test_preserve_quality_low),
        ("E 和 P 都失败（E 优先）", test_modify_and_keep_both_fail),
        ("空列表", test_empty_list),
        ("Unknown verdict", test_unknown_verdict),
        ("所有检查通过", test_pass_all_checks),
        ("只有 modify 检查", test_only_modify_checks),
        ("只有 keep 检查", test_only_keep_checks),
        ("Hard Gate 优先于 Unknown", test_hard_gate_priority_over_unknown),
        ("自定义阈值", test_custom_thresholds),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            print(f"✅ {name}")
            passed += 1
        except AssertionError as e:
            print(f"❌ {name}: {e}")
            failed += 1
        except Exception as e:
            print(f"💥 {name}: {type(e).__name__}: {e}")
            failed += 1

    print(f"\n{'='*60}")
    print(f"Total: {passed + failed} | Passed: {passed} | Failed: {failed}")
    print(f"{'='*60}")

    if failed == 0:
        print("🎉 所有测试通过！")
    else:
        print(f"⚠️  {failed} 个测试失败")
        exit(1)
