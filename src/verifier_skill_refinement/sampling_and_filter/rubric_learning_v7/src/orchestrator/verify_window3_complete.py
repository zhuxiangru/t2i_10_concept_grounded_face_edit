#!/usr/bin/env python3
"""验证窗口 3 的所有交付物是否完整且可用"""
import os
import sys


def verify_files_exist():
    """验证所有必要文件是否存在"""
    print("=" * 60)
    print("Step 1: 验证文件存在")
    print("=" * 60)

    required_files = [
        'aggregator_hep.py',
        'test_aggregator_hep.py',
        'example_aggregator_hep.py',
        'README_aggregator_hep.md',
        'WINDOW_3_COMPLETION_REPORT.md',
    ]

    all_exist = True
    for filename in required_files:
        exists = os.path.exists(filename)
        status = "✅" if exists else "❌"
        print(f"{status} {filename}")
        if not exists:
            all_exist = False

    print()
    return all_exist


def verify_import():
    """验证模块可以正常导入"""
    print("=" * 60)
    print("Step 2: 验证模块导入")
    print("=" * 60)

    try:
        from aggregator_hep import aggregate_hep
        print("✅ aggregate_hep 导入成功")
        print(f"   函数签名: {aggregate_hep.__name__}")
        print(f"   文档字符串: {len(aggregate_hep.__doc__)} 字符")
        print()
        return True
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        print()
        return False


def verify_basic_functionality():
    """验证基本功能"""
    print("=" * 60)
    print("Step 3: 验证基本功能")
    print("=" * 60)

    from aggregator_hep import aggregate_hep

    # 测试 1: Pass 场景
    per_roi_verdicts = [
        {
            'dp_category': 'DP4_objects',
            'hypothesis': '测试',
            'verdict': 'authorized',
            'score': 9,
            'requirement_mode': 'modify',
            'hep_usage': {'edit_quality': True},
        },
    ]

    try:
        result = aggregate_hep(per_roi_verdicts)
        assert result['verdict'] == 'pass'
        assert result['E'] == 9.0
        print("✅ Pass 场景测试通过")
    except Exception as e:
        print(f"❌ Pass 场景测试失败: {e}")
        return False

    # 测试 2: Fail 场景
    per_roi_verdicts[0]['score'] = 5

    try:
        result = aggregate_hep(per_roi_verdicts)
        assert result['verdict'] == 'fail'
        assert result['reason'] == 'edit_quality_low'
        print("✅ Fail 场景测试通过")
    except Exception as e:
        print(f"❌ Fail 场景测试失败: {e}")
        return False

    # 测试 3: Empty 场景
    try:
        result = aggregate_hep([])
        assert result['verdict'] == 'fail'
        assert result['reason'] == 'no_checks'
        print("✅ Empty 场景测试通过")
    except Exception as e:
        print(f"❌ Empty 场景测试失败: {e}")
        return False

    print()
    return True


def run_test_suite():
    """运行完整测试套件"""
    print("=" * 60)
    print("Step 4: 运行完整测试套件")
    print("=" * 60)

    import subprocess

    result = subprocess.run(
        ['python', 'test_aggregator_hep.py'],
        capture_output=True,
        text=True
    )

    if result.returncode == 0:
        # 只显示测试通过的行和总结
        lines = result.stdout.split('\n')
        for line in lines:
            if '✅' in line or '=' in line or '🎉' in line or 'Total:' in line:
                print(line)
        print()
        return True
    else:
        print(f"❌ 测试套件失败")
        print(result.stdout)
        print(result.stderr)
        print()
        return False


def verify_documentation():
    """验证文档完整性"""
    print("=" * 60)
    print("Step 5: 验证文档完整性")
    print("=" * 60)

    # 检查 README
    with open('README_aggregator_hep.md', 'r', encoding='utf-8') as f:
        readme_content = f.read()

    required_sections = [
        '快速开始',
        '输入格式',
        '输出格式',
        '测试',
        '判决逻辑详解',
    ]

    all_present = True
    for section in required_sections:
        present = section in readme_content
        status = "✅" if present else "❌"
        print(f"{status} README 包含 '{section}' 章节")
        if not present:
            all_present = False

    # 检查完成报告
    with open('WINDOW_3_COMPLETION_REPORT.md', 'r', encoding='utf-8') as f:
        report_content = f.read()

    print(f"✅ 完成报告: {len(report_content)} 字符")

    print()
    return all_present


def main():
    print("\n🎯 窗口 3 完成验证脚本\n")

    results = []

    # 运行所有验证步骤
    results.append(("文件存在", verify_files_exist()))
    results.append(("模块导入", verify_import()))
    results.append(("基本功能", verify_basic_functionality()))
    results.append(("测试套件", run_test_suite()))
    results.append(("文档完整性", verify_documentation()))

    # 汇总结果
    print("=" * 60)
    print("验证结果汇总")
    print("=" * 60)

    all_passed = True
    for name, passed in results:
        status = "✅" if passed else "❌"
        print(f"{status} {name}")
        if not passed:
            all_passed = False

    print("=" * 60)

    if all_passed:
        print("\n🎉 窗口 3 所有验证通过！")
        print("\n✅ 可以开始集成到 Phase D 主流程")
        print()
        return 0
    else:
        print("\n⚠️  部分验证失败，请检查上述错误")
        print()
        return 1


if __name__ == '__main__':
    sys.exit(main())
