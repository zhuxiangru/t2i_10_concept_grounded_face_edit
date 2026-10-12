#!/usr/bin/env python3
"""
快速测试重构后的系统是否正常工作
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent))

from src.orchestrator.judge_one import judge_one


def test_judge_one_serialization():
    """测试 judge_one 的结果是否可以序列化到 JSONL"""
    print("=" * 80)
    print("测试1: judge_one 结果是否可序列化")
    print("=" * 80)

    # 加载一个测试用例
    cases_file = Path(__file__).parent / "../rubric_learning_v7/data/candidate_groups_all.jsonl"

    with open(cases_file, 'r') as f:
        first_line = f.readline()
        data = json.loads(first_line)

    # 提取第一个候选
    group_id = data.get('group_id', 'unknown')
    src_path = data.get('src_path', '')
    candidates = data.get('candidates', [])

    if not candidates:
        print("❌ 没有找到候选图像")
        return False

    cand = candidates[0]
    tgt_path = cand.get('tgt_path', '')
    instruction = data.get('instruction', '')
    op = data.get('op', 'edit')

    print(f"\n测试用例: {group_id}")
    print(f"指令: {instruction[:80]}...")

    # 运行 judge_one
    print(f"\n运行 judge_one...")
    try:
        result = judge_one(
            uid=f"{group_id}::test",
            op=op,
            instruction=instruction,
            src_path=src_path,
            tgt_path=tgt_path,
            detector_engine='gpt-5.6-luna',
            classifier_engine='gpt-5.6-luna',
            judge_engine='gpt-5.6-luna',
            arbiter_engine='gpt-5.6-luna',
            verifier_engine='gpt-5.6-luna',
            use_enhanced_tools=True,
            use_roi_refinement=False,
            verbose=False,
        )
        print("✅ judge_one 执行成功")
    except Exception as e:
        print(f"❌ judge_one 执行失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 检查 tool_results 是否只包含元数据
    print(f"\n检查 tool_results...")
    tool_results = result.get('tool_results', {})
    visualization = tool_results.get('visualization', {})

    if visualization:
        # 检查是否包含 numpy 数组
        for tool_name, tool_result in visualization.items():
            if 'image' in tool_result:
                print(f"❌ 发现 numpy 数组在 {tool_name}: 'image' 字段不应该存在")
                return False

            # 应该只包含 status 和 summary
            if not all(k in ['status', 'summary', 'reason'] for k in tool_result.keys()):
                print(f"❌ {tool_name} 包含意外的字段: {tool_result.keys()}")
                return False

        print(f"✅ visualization 只包含元数据 ({len(visualization)} 个工具)")

    # 尝试序列化到 JSON
    print(f"\n尝试序列化到 JSON...")
    try:
        json_str = json.dumps(result, ensure_ascii=False)
        json_size = len(json_str)
        print(f"✅ 序列化成功，大小: {json_size:,} 字节 ({json_size/1024:.1f} KB)")

        # 如果超过 1MB，可能有问题
        if json_size > 1_000_000:
            print(f"⚠️  警告: JSON 大小超过 1MB，可能包含大对象")
            return False

    except Exception as e:
        print(f"❌ 序列化失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True


def test_visualization_with_images():
    """测试可视化图像生成是否正常工作"""
    print("\n" + "=" * 80)
    print("测试2: 可视化图像生成")
    print("=" * 80)

    # 加载一个测试用例
    cases_file = Path(__file__).parent / "../rubric_learning_v7/data/candidate_groups_all.jsonl"

    with open(cases_file, 'r') as f:
        first_line = f.readline()
        data = json.loads(first_line)

    src_path = data.get('src_path', '')
    candidates = data.get('candidates', [])

    if not candidates:
        print("❌ 没有找到候选图像")
        return False

    tgt_path = candidates[0].get('tgt_path', '')

    print(f"\n测试图像:")
    print(f"  src: {src_path}")
    print(f"  tgt: {tgt_path}")

    # 测试新的接口
    print(f"\n调用 run_visualization_tools_with_images()...")
    try:
        from src.tools.batch_visualization import run_visualization_tools_with_images
        viz_results = run_visualization_tools_with_images(src_path, tgt_path)
        print(f"✅ 生成了 {len(viz_results)} 个可视化图像")

        # 检查返回的是 base64 字符串
        for tool_name, b64_str in viz_results.items():
            if not isinstance(b64_str, str):
                print(f"❌ {tool_name} 不是字符串: {type(b64_str)}")
                return False

            if len(b64_str) < 100:
                print(f"❌ {tool_name} base64 字符串太短: {len(b64_str)} 字节")
                return False

        print(f"✅ 所有可视化结果都是有效的 base64 字符串")

        # 显示大小统计
        total_size = sum(len(s) for s in viz_results.values())
        avg_size = total_size / len(viz_results) if viz_results else 0
        print(f"   总大小: {total_size:,} 字节 ({total_size/1024/1024:.1f} MB)")
        print(f"   平均大小: {avg_size:,.0f} 字节 ({avg_size/1024:.1f} KB)")

    except Exception as e:
        print(f"❌ 可视化生成失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True


def main():
    """运行所有测试"""
    print("\n" + "=" * 80)
    print("重构验证测试")
    print("=" * 80 + "\n")

    results = []

    # 测试1: judge_one 结果可序列化
    results.append(("judge_one 结果可序列化", test_judge_one_serialization()))

    # 测试2: 可视化图像生成
    results.append(("可视化图像生成", test_visualization_with_images()))

    # 总结
    print("\n" + "=" * 80)
    print("测试总结")
    print("=" * 80)

    for test_name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"  {status}  {test_name}")

    all_passed = all(passed for _, passed in results)

    print("\n" + "=" * 80)
    if all_passed:
        print("✅ 所有测试通过！重构成功！")
    else:
        print("❌ 有测试失败，请检查问题")
    print("=" * 80 + "\n")

    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())
