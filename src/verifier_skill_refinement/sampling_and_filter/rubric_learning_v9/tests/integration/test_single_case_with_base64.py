#!/usr/bin/env python3
"""
验证单个 case 并生成包含 base64 格式可视化的结果
然后生成 HTML 报告
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent))

from validate_v9_on_29_cases import validate_one_case, load_candidates


def main():
    """测试单个 case"""

    # 加载候选数据
    jsonl_path = Path(__file__).parent.parent / "rubric_learning_v7/data/candidate_groups_all.jsonl"
    candidates = load_candidates(jsonl_path)

    print(f"📂 加载候选数据: {len(candidates)} 个 group")

    # 只测试第一个
    first_group = candidates[0]

    print(f"\n🎯 测试第一个 case:")
    print(f"   group_id: {first_group['group_id']}")
    print(f"   instruction: {first_group['instruction'][:80]}...")

    # 运行验证（只运行1次，避免太慢）
    result = validate_one_case(first_group, verbose=False, num_runs=1)

    if result is None:
        print("❌ 验证失败")
        return

    # 保存结果
    output_file = Path(__file__).parent / "single_case_with_base64.jsonl"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(json.dumps(result, ensure_ascii=False) + '\n')

    print(f"\n✅ 结果已保存: {output_file}")

    # 验证 tool_results 中的图像格式
    tool_results = result.get('tool_results', {})
    if 'visualization' in tool_results:
        viz = tool_results['visualization']
        print(f"\n📊 可视化工具数量: {len(viz)}")

        base64_count = 0
        for tool_name, tool_data in viz.items():
            if isinstance(tool_data, dict) and 'image' in tool_data:
                img = tool_data['image']
                if isinstance(img, str) and len(img) > 100:
                    base64_count += 1
                    print(f"   ✓ {tool_name}: {len(img)} 字符 (base64)")
                elif isinstance(img, list):
                    print(f"   ✗ {tool_name}: 列表格式 (未转换)")

        print(f"\n📈 Base64 格式: {base64_count}/{len(viz)} 个工具")

    print(f"\n🎉 验证完成！现在可以使用 generate_html_report.py 生成 HTML 报告")


if __name__ == '__main__':
    main()
