#!/usr/bin/env python3
"""
测试 base64 转换功能：
1. 加载一个已有结果（包含 numpy 数组格式的图像）
2. 转换为 base64
3. 验证转换是否成功
4. 生成一个小的 HTML 报告验证显示
"""
import json
import sys
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent))

from validate_v9_on_29_cases import convert_visualization_to_base64


def test_conversion():
    """测试转换功能"""

    # 加载一个已有结果
    result_file = Path(__file__).parent / "test_with_tool_results.jsonl"

    if not result_file.exists():
        print(f"❌ 结果文件不存在: {result_file}")
        return

    print(f"📂 加载结果文件: {result_file}")

    with open(result_file, 'r') as f:
        line = f.readline()
        result = json.loads(line)

    print(f"\n✅ 加载成功")
    print(f"   group_id: {result['group_id']}")
    print(f"   candidate_id: {result['candidate_id']}")

    # 检查原始格式
    tool_results = result.get('tool_results', {})
    if 'visualization' in tool_results:
        viz = tool_results['visualization']
        print(f"\n📊 可视化工具数量: {len(viz)}")

        # 检查第一个工具的图像格式
        first_tool = list(viz.keys())[0]
        first_data = viz[first_tool]
        if 'image' in first_data:
            img = first_data['image']
            print(f"\n🔍 原始图像格式检查 ({first_tool}):")
            print(f"   类型: {type(img)}")
            if isinstance(img, list):
                print(f"   列表长度: {len(img)}")
                print(f"   格式: numpy数组（需要转换）")
            elif isinstance(img, str):
                print(f"   字符串长度: {len(img)}")
                print(f"   格式: base64字符串（已转换）")

    # 执行转换
    print(f"\n🔄 开始转换...")
    converted_tool_results = convert_visualization_to_base64(tool_results)

    # 验证转换结果
    if 'visualization' in converted_tool_results:
        conv_viz = converted_tool_results['visualization']
        print(f"\n✅ 转换完成")
        print(f"   可视化工具数量: {len(conv_viz)}")

        success_count = 0
        for tool_name, tool_data in conv_viz.items():
            if isinstance(tool_data, dict) and 'image' in tool_data:
                img = tool_data['image']
                if isinstance(img, str) and len(img) > 100:
                    success_count += 1
                    print(f"   ✓ {tool_name}: {len(img)} 字符")

        print(f"\n📈 转换统计: {success_count}/{len(conv_viz)} 个工具成功转换")

        # 生成一个简单的 HTML 测试页面
        html_path = Path(__file__).parent / "test_base64_display.html"
        generate_test_html(conv_viz, html_path)
        print(f"\n📄 生成测试页面: {html_path}")


def generate_test_html(visualization, output_path):
    """生成一个简单的测试页面显示所有转换后的图像"""

    html_parts = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        "<meta charset='utf-8'>",
        "<title>Base64 转换测试</title>",
        "<style>",
        "body { font-family: Arial, sans-serif; padding: 20px; background: #0A0D12; color: #fff; }",
        ".tool { margin-bottom: 30px; padding: 20px; background: #161D2B; border-radius: 8px; }",
        ".tool h3 { margin-top: 0; color: #38BDF8; }",
        ".tool img { max-width: 100%; height: auto; border: 1px solid #38BDF8; }",
        ".summary { color: #6EE7B7; margin: 10px 0; }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>🖼️ Base64 转换测试</h1>",
    ]

    for tool_name, tool_data in visualization.items():
        html_parts.append(f"<div class='tool'>")
        html_parts.append(f"<h3>{tool_name}</h3>")

        if isinstance(tool_data, dict):
            if 'summary' in tool_data:
                html_parts.append(f"<div class='summary'>{tool_data['summary']}</div>")

            if 'image' in tool_data and isinstance(tool_data['image'], str):
                html_parts.append(f"<img src='data:image/png;base64,{tool_data['image']}' alt='{tool_name}'>")
            elif 'reason' in tool_data:
                html_parts.append(f"<div class='summary'>未生成图像: {tool_data['reason']}</div>")

        html_parts.append("</div>")

    html_parts.extend([
        "</body>",
        "</html>"
    ])

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(html_parts))


if __name__ == '__main__':
    test_conversion()
