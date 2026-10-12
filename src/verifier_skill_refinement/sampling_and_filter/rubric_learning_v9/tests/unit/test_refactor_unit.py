#!/usr/bin/env python3
"""
简单的单元测试，验证重构后的接口是否正确
不需要调用实际的 LLM API
"""
import json
import sys
from pathlib import Path
import tempfile

# 添加路径
sys.path.insert(0, str(Path(__file__).parent))


def test_metadata_interface():
    """测试元数据接口是否正确"""
    print("=" * 80)
    print("测试1: 元数据接口 (run_visualization_tools_metadata)")
    print("=" * 80)

    try:
        from src.tools.batch_visualization import run_visualization_tools_metadata
        import numpy as np

        # 创建假的对齐图像
        fake_src = np.zeros((100, 100, 3), dtype=np.uint8)
        fake_tgt = np.ones((100, 100, 3), dtype=np.uint8) * 255

        print("\n调用 run_visualization_tools_metadata()...")
        result = run_visualization_tools_metadata(fake_src, fake_tgt)

        print(f"✅ 函数执行成功，返回 {len(result)} 个结果")

        # 检查返回格式
        for tool_name, tool_result in result.items():
            # 不应该包含 'image' 字段
            if 'image' in tool_result:
                print(f"❌ {tool_name} 包含 'image' 字段，不应该存在！")
                return False

            # 应该包含 status 和 summary
            if 'status' not in tool_result:
                print(f"❌ {tool_name} 缺少 'status' 字段")
                return False

            if tool_result['status'] == 'success' and 'summary' not in tool_result:
                print(f"❌ {tool_name} 缺少 'summary' 字段")
                return False

            print(f"   ✓ {tool_name}: status={tool_result['status']}")

        # 测试是否可序列化
        print("\n测试序列化...")
        try:
            json_str = json.dumps(result, ensure_ascii=False)
            print(f"✅ 可以序列化，大小: {len(json_str)} 字节")
        except Exception as e:
            print(f"❌ 序列化失败: {e}")
            return False

        return True

    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_images_interface():
    """测试图像接口是否正确"""
    print("\n" + "=" * 80)
    print("测试2: 图像接口 (run_visualization_tools_with_images)")
    print("=" * 80)

    try:
        from src.tools.batch_visualization import run_visualization_tools_with_images
        import numpy as np
        import cv2

        # 创建临时图像文件
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "src.png"
            tgt_path = Path(tmpdir) / "tgt.png"

            # 创建简单的测试图像
            img_src = np.zeros((100, 100, 3), dtype=np.uint8)
            img_tgt = np.ones((100, 100, 3), dtype=np.uint8) * 255

            cv2.imwrite(str(src_path), img_src)
            cv2.imwrite(str(tgt_path), img_tgt)

            print(f"\n创建测试图像:")
            print(f"  {src_path}")
            print(f"  {tgt_path}")

            print("\n调用 run_visualization_tools_with_images()...")
            result = run_visualization_tools_with_images(str(src_path), str(tgt_path))

            print(f"✅ 函数执行成功，返回 {len(result)} 个结果")

            # 检查返回格式
            for tool_name, base64_str in result.items():
                # 应该是字符串
                if not isinstance(base64_str, str):
                    print(f"❌ {tool_name} 不是字符串: {type(base64_str)}")
                    return False

                # base64 字符串应该有一定长度
                if len(base64_str) < 100:
                    print(f"❌ {tool_name} base64 字符串太短: {len(base64_str)}")
                    return False

                print(f"   ✓ {tool_name}: {len(base64_str)} 字节")

            # 测试是否可以嵌入 HTML
            print("\n测试 HTML 嵌入...")
            first_tool = list(result.keys())[0]
            first_b64 = result[first_tool]
            html_snippet = f'<img src="data:image/png;base64,{first_b64}" />'
            print(f"✅ HTML 片段生成成功 (长度: {len(html_snippet)} 字节)")

            return True

    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_backward_compatibility():
    """测试向后兼容性"""
    print("\n" + "=" * 80)
    print("测试3: 向后兼容性 (run_visualization_tools)")
    print("=" * 80)

    try:
        from src.tools.batch_visualization import run_visualization_tools
        import numpy as np

        # 创建假的对齐图像
        fake_src = np.zeros((100, 100, 3), dtype=np.uint8)
        fake_tgt = np.ones((100, 100, 3), dtype=np.uint8) * 255

        print("\n调用原有的 run_visualization_tools()...")
        result = run_visualization_tools(fake_src, fake_tgt)

        print(f"✅ 函数仍然可用，返回 {len(result)} 个结果")

        # 检查返回格式（应该包含 image 字段）
        for tool_name, tool_result in result.items():
            if tool_result.get('status') == 'success':
                if 'image' not in tool_result:
                    print(f"❌ {tool_name} 缺少 'image' 字段（向后兼容性破坏）")
                    return False

                img = tool_result['image']
                if not isinstance(img, np.ndarray):
                    print(f"❌ {tool_name} 的 image 不是 numpy 数组")
                    return False

                print(f"   ✓ {tool_name}: image shape={img.shape}")

        print("\n✅ 向后兼容性保持完好")
        return True

    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """运行所有测试"""
    print("\n" + "=" * 80)
    print("重构单元测试（不需要 LLM API）")
    print("=" * 80 + "\n")

    results = []

    # 测试1: 元数据接口
    results.append(("元数据接口", test_metadata_interface()))

    # 测试2: 图像接口
    results.append(("图像接口", test_images_interface()))

    # 测试3: 向后兼容性
    results.append(("向后兼容性", test_backward_compatibility()))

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
        print("✅ 所有单元测试通过！重构的接口是正确的！")
        print("\n下一步:")
        print("  1. 运行 validate_v9_on_29_cases.py 验证完整流程")
        print("  2. 检查生成的 JSONL 文件大小")
        print("  3. 运行 generate_html_report.py 生成报告")
    else:
        print("❌ 有测试失败，请检查问题")
    print("=" * 80 + "\n")

    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())
