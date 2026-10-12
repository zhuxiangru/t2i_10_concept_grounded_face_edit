#!/usr/bin/env python3
"""
为 V9 验证结果生成可标注的 HTML 报告

从两个数据源合并信息：
1. v9_validation 结果（包含判断详情、原子检查、Q-H-E-P 分数）
2. v7 原始测试数据（包含图片路径）

生成的 HTML 包含：
- 原图和生成图
- 9 种可视化工具
- 原子检查详情（带 LLM 的 visual_observation 和 reasoning）
- Q-H-E-P 结果
- 标注区域：让用户确认判决是否正确

Usage:
    python generate_annotation_report.py --case_index 0
    python generate_annotation_report.py --case_index 0 --output annotation_case_0.html
"""

import json
import sys
import base64
import io
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.utils.image_utils import image_to_base64


def draw_rois_on_image(image_path: str, rois: List[Dict[str, Any]], colors=None) -> str:
    """Draw ROI bounding boxes on image and return as base64.

    Args:
        image_path: Path to image file
        rois: List of ROI dicts with 'bbox' and optional 'label' keys
        colors: Optional list of RGB colors for each ROI

    Returns:
        Base64 encoded PNG image
    """
    from PIL import Image, ImageDraw, ImageFont

    img = Image.open(image_path).convert('RGB')
    draw = ImageDraw.Draw(img)

    # Default colors
    if colors is None:
        colors = [
            (56, 189, 248),   # sky blue
            (34, 211, 238),   # cyan
            (79, 209, 197),   # teal
            (249, 115, 22),   # orange
            (245, 158, 11),   # amber
        ]

    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
    except:
        font = ImageFont.load_default()

    for i, roi in enumerate(rois):
        bbox = roi.get('bbox', [])
        if len(bbox) != 4:
            continue

        x1, y1, x2, y2 = map(int, bbox)
        color = colors[i % len(colors)]

        # Draw rectangle
        draw.rectangle([x1, y1, x2, y2], outline=color, width=3)

        # Draw label if provided
        label = roi.get('label', f"ROI {i+1}")
        text_bbox = draw.textbbox((x1, y1 - 20), label, font=font)
        draw.rectangle([text_bbox[0] - 2, text_bbox[1] - 2, text_bbox[2] + 2, text_bbox[3] + 2],
                      fill=(11, 14, 20))
        draw.text((x1, y1 - 20), label, fill=color, font=font)

    # Convert to base64
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    return base64.b64encode(buffer.getvalue()).decode('utf-8')


def load_test_cases(data_path: str):
    """加载测试数据

    支持三种格式：
    1. 目录路径 - 加载目录下所有 .json 文件
    2. JSON 文件 - 单个 case
    3. JSONL 文件 - 每行一个 case
    """
    import os

    if os.path.isdir(data_path):
        cases = []
        for filename in sorted(os.listdir(data_path)):
            if filename.endswith('.json'):
                filepath = os.path.join(data_path, filename)
                with open(filepath, 'r') as f:
                    cases.append(json.load(f))
        return cases
    elif data_path.endswith('.json'):
        with open(data_path, 'r') as f:
            return [json.load(f)]
    elif data_path.endswith('.jsonl'):
        cases = []
        with open(data_path, 'r') as f:
            for line in f:
                cases.append(json.loads(line))
        return cases
    else:
        raise ValueError(f"不支持的数据路径格式: {data_path}")


def normalize_case_data(case_data: Dict) -> Dict:
    """规范化 case 数据格式，确保所有必需字段存在

    处理两种可能的输入格式：
    1. HEP 格式（包含 candidates 数组）- 提取第一个候选者
    2. 扁平格式（已经是单个 case）- 直接使用
    """
    if 'candidates' in case_data:
        # HEP 格式：提取第一个候选者
        first_candidate = case_data['candidates'][0]
        return {
            'group_id': case_data.get('group_id', 'unknown'),
            'op': case_data.get('op', 'face_edit'),
            'instruction': case_data.get('instruction', ''),
            'src_path': case_data.get('src_path', ''),
            'tgt_path': first_candidate.get('tgt_path', ''),
            'candidate_id': first_candidate.get('candidate_id', 'gen1'),
            'verdict': first_candidate.get('verdict', 'unknown'),
            'Q_qualified': first_candidate.get('Q', {}).get('qualified', False),
            'H_qualified': first_candidate.get('H', {}).get('qualified', False),
            'E_score': first_candidate.get('E', 0.0),
            'P_score': first_candidate.get('P', 0.0),
            'atomic_check_results': first_candidate.get('atomic_check_results', []),
            'tool_results': first_candidate.get('tool_results', {}),
        }
    else:
        # 扁平格式：直接使用
        return case_data


def generate_annotation_html(case_data: Dict, output_path: str):
    """生成可标注的 HTML 报告"""

    group_id = case_data['group_id']
    op = case_data['op']
    instruction = case_data['instruction']
    src_path = case_data['src_path']
    tgt_path = case_data['tgt_path']

    verdict = case_data['verdict']
    Q_qualified = case_data['Q_qualified']
    H_qualified = case_data['H_qualified']
    E_score = case_data['E_score']
    P_score = case_data['P_score']
    atomic_checks = case_data['atomic_check_results']

    # V8 对比
    v8_verdict = case_data.get('v8_verdict')
    v8_H_qualified = case_data.get('v8_H_qualified')

    # 加载图片
    print(f"📷 加载图片...")
    src_b64 = image_to_base64(src_path)
    tgt_b64 = image_to_base64(tgt_path)

    # 生成可视化工具图像
    print(f"🎨 生成可视化工具...")
    from src.tools.batch_visualization import run_visualization_tools_with_images
    tool_results = case_data.get('tool_results', {})
    task_type = tool_results.get('task_type', 'auto')
    viz_results = run_visualization_tools_with_images(src_path, tgt_path, task_type=task_type)
    print(f"✅ 生成了 {len(viz_results)} 个可视化图像")

    # 获取 ROI 信息并生成带 ROI 标注的图像
    print(f"🎯 生成 ROI 标注图像...")
    roi_detection_result = tool_results.get('roi_detection', {})

    src_rois = roi_detection_result.get('src_rois', [])
    tgt_rois = roi_detection_result.get('tgt_rois', [])

    # 生成带 ROI 的图像
    src_with_rois_b64 = None
    tgt_with_rois_b64 = None

    if src_rois:
        src_with_rois_b64 = draw_rois_on_image(src_path, src_rois)
        print(f"   ✓ Source 图像标注了 {len(src_rois)} 个 ROI")

    if tgt_rois:
        tgt_with_rois_b64 = draw_rois_on_image(tgt_path, tgt_rois)
        print(f"   ✓ Target 图像标注了 {len(tgt_rois)} 个 ROI")

    # 获取对齐信息
    alignment_result = tool_results.get('alignment', {})
    aligned_method = alignment_result.get('best_method', 'none')

    # 如果有对齐结果，显示对齐后的图像信息
    aligned_src_b64 = None
    aligned_tgt_b64 = None
    if aligned_method != 'none' and alignment_result.get(aligned_method, {}).get('status') == 'success':
        print(f"   ✓ 使用对齐方法: {aligned_method}")

    # === HTML 开始 ===
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>V9 Annotation - {group_id}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: #0B0E14;
            color: #F8FAFC;
            line-height: 1.6;
            padding: 0;
        }}

        .container {{
            max-width: 1600px;
            margin: 0 auto;
        }}

        .header {{
            background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
            padding: 2rem;
            border-bottom: 3px solid #38BDF8;
            position: sticky;
            top: 0;
            z-index: 100;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.5);
        }}

        .header h1 {{
            font-size: 1.75rem;
            font-weight: 700;
            color: #38BDF8;
            margin-bottom: 0.5rem;
        }}

        .header .meta {{
            color: #94A3B8;
            font-size: 0.9rem;
        }}

        .content {{
            padding: 2rem;
        }}

        .section {{
            background: #111827;
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
            border: 1px solid #1E293B;
        }}

        .section-title {{
            font-size: 1.5rem;
            font-weight: 700;
            color: #4FD1C5;
            margin-bottom: 1.5rem;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }}

        .section-title::before {{
            content: '';
            width: 4px;
            height: 1.75rem;
            background: #4FD1C5;
            border-radius: 2px;
        }}

        /* 图片网格 */
        .images-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 2rem;
        }}

        .image-card {{
            background: #0F172A;
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid #1E293B;
        }}

        .image-card img {{
            width: 100%;
            height: auto;
            display: block;
        }}

        .image-caption {{
            padding: 1rem;
            text-align: center;
            font-weight: 600;
            font-size: 0.95rem;
            color: #38BDF8;
            background: #0B0E14;
        }}

        /* Q-H-E-P 卡片 */
        .qhep-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 1.5rem;
            margin-bottom: 2rem;
        }}

        .qhep-card {{
            background: #0F172A;
            border-radius: 12px;
            padding: 2rem;
            text-align: center;
            border: 3px solid;
        }}

        .qhep-card.pass {{
            border-color: #6EE7B7;
            background: linear-gradient(135deg, #0F172A 0%, #1a3a2e 100%);
        }}

        .qhep-card.fail {{
            border-color: #F87171;
            background: linear-gradient(135deg, #0F172A 0%, #3a1a1a 100%);
        }}

        .qhep-layer {{
            font-size: 2.5rem;
            font-weight: 800;
            margin-bottom: 0.5rem;
        }}

        .qhep-card.pass .qhep-layer {{
            color: #6EE7B7;
        }}

        .qhep-card.fail .qhep-layer {{
            color: #F87171;
        }}

        .qhep-status {{
            font-size: 1.25rem;
            font-weight: 700;
            margin-bottom: 0.5rem;
        }}

        .qhep-score {{
            color: #94A3B8;
            font-size: 0.9rem;
        }}

        /* 可视化工具网格 */
        .viz-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
            gap: 1.5rem;
        }}

        .viz-card {{
            background: #0F172A;
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid #1E293B;
        }}

        .viz-card img {{
            width: 100%;
            height: auto;
            display: block;
            background: #000;
        }}

        .viz-title {{
            padding: 1rem;
            font-weight: 700;
            color: #38BDF8;
            background: #0B0E14;
            border-top: 1px solid #1E293B;
        }}

        .viz-description {{
            padding: 0.75rem 1rem 1rem;
            color: #94A3B8;
            font-size: 0.85rem;
            background: #0B0E14;
        }}

        /* 原子检查项 */
        .check-item {{
            background: #0F172A;
            border-radius: 8px;
            padding: 1.5rem;
            margin-bottom: 1rem;
            border-left: 4px solid;
        }}

        .check-item.pass {{
            border-left-color: #6EE7B7;
        }}

        .check-item.fail {{
            border-left-color: #F87171;
        }}

        .check-header {{
            display: flex;
            justify-content: space-between;
            align-items: start;
            margin-bottom: 1rem;
        }}

        .check-title {{
            font-size: 1.05rem;
            font-weight: 600;
            color: #F8FAFC;
            flex: 1;
        }}

        .check-score {{
            font-size: 1.75rem;
            font-weight: 800;
            padding: 0.25rem 1rem;
            border-radius: 8px;
            background: #1E293B;
            min-width: 80px;
            text-align: center;
        }}

        .check-score.high {{ color: #6EE7B7; }}
        .check-score.medium {{ color: #F59E0B; }}
        .check-score.low {{ color: #F87171; }}

        .check-content {{
            color: #CBD5E1;
            font-size: 0.95rem;
            line-height: 1.7;
        }}

        .check-label {{
            color: #38BDF8;
            font-weight: 600;
            margin-top: 1rem;
            margin-bottom: 0.25rem;
        }}

        .badge {{
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            margin-right: 0.5rem;
        }}

        .badge.E {{ background: #38BDF8; color: #0B0E14; }}
        .badge.P {{ background: #6EE7B7; color: #0B0E14; }}
        .badge.H {{ background: #F59E0B; color: #0B0E14; }}

        /* 标注区域 */
        .annotation-section {{
            background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
            border-radius: 16px;
            padding: 2.5rem;
            margin-top: 3rem;
            border: 3px solid #F59E0B;
            box-shadow: 0 10px 40px rgba(245, 158, 11, 0.3);
        }}

        .annotation-title {{
            font-size: 1.75rem;
            font-weight: 700;
            color: #F59E0B;
            margin-bottom: 2rem;
            text-align: center;
        }}

        .verdict-display {{
            background: #0F172A;
            padding: 2rem;
            border-radius: 12px;
            margin-bottom: 2rem;
            text-align: center;
            border: 2px solid;
        }}

        .verdict-display.pass {{
            border-color: #6EE7B7;
        }}

        .verdict-display.fail {{
            border-color: #F87171;
        }}

        .verdict-label {{
            font-size: 1rem;
            color: #94A3B8;
            margin-bottom: 0.5rem;
        }}

        .verdict-value {{
            font-size: 2rem;
            font-weight: 800;
        }}

        .verdict-display.pass .verdict-value {{
            color: #6EE7B7;
        }}

        .verdict-display.fail .verdict-value {{
            color: #F87171;
        }}

        .annotation-form {{
            display: flex;
            flex-direction: column;
            gap: 2rem;
        }}

        .form-group {{
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }}

        .form-label {{
            font-size: 1.1rem;
            font-weight: 600;
            color: #F8FAFC;
        }}

        .radio-group {{
            display: flex;
            gap: 1.5rem;
        }}

        .radio-option {{
            flex: 1;
            background: #0F172A;
            padding: 1.5rem;
            border-radius: 12px;
            border: 2px solid #1E293B;
            cursor: pointer;
            transition: all 0.2s;
            text-align: center;
        }}

        .radio-option:hover {{
            border-color: #38BDF8;
            transform: translateY(-2px);
        }}

        .radio-option input[type="radio"] {{
            display: none;
        }}

        .radio-option input[type="radio"]:checked + label {{
            color: #38BDF8;
            font-weight: 700;
        }}

        .radio-option.correct {{
            border-color: #6EE7B7;
        }}

        .radio-option.incorrect {{
            border-color: #F87171;
        }}

        textarea {{
            width: 100%;
            min-height: 120px;
            padding: 1rem;
            background: #0F172A;
            border: 2px solid #1E293B;
            border-radius: 8px;
            color: #F8FAFC;
            font-family: inherit;
            font-size: 0.95rem;
            resize: vertical;
        }}

        textarea:focus {{
            outline: none;
            border-color: #38BDF8;
        }}

        .submit-button {{
            background: linear-gradient(135deg, #38BDF8 0%, #22D3EE 100%);
            color: #0B0E14;
            padding: 1rem 2rem;
            border: none;
            border-radius: 8px;
            font-size: 1.1rem;
            font-weight: 700;
            cursor: pointer;
            transition: all 0.2s;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}

        .submit-button:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 30px rgba(56, 189, 248, 0.4);
        }}

        .timestamp {{
            text-align: center;
            color: #64748B;
            font-size: 0.85rem;
            margin-top: 3rem;
            padding-top: 2rem;
            border-top: 1px solid #1E293B;
        }}

        .info-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 1rem;
            margin-bottom: 2rem;
        }}

        .info-item {{
            background: #0F172A;
            padding: 1rem;
            border-radius: 8px;
            border: 1px solid #1E293B;
        }}

        .info-label {{
            color: #94A3B8;
            font-size: 0.85rem;
            margin-bottom: 0.5rem;
        }}

        .info-value {{
            color: #F8FAFC;
            font-weight: 600;
            font-size: 0.95rem;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎯 V9 Judgment Annotation</h1>
            <div class="meta">Case: {group_id} | Operation: {op}</div>
        </div>

        <div class="content">
            <!-- Case Information -->
            <div class="section">
                <h2 class="section-title">📋 Case Information</h2>
                <div class="info-grid">
                    <div class="info-item">
                        <div class="info-label">Group ID</div>
                        <div class="info-value">{group_id}</div>
                    </div>
                    <div class="info-item">
                        <div class="info-label">Operation</div>
                        <div class="info-value">{op}</div>
                    </div>
                    <div class="info-item">
                        <div class="info-label">V9 Verdict</div>
                        <div class="info-value" style="color: {'#6EE7B7' if verdict == 'pass' else '#F87171'}">
                            {verdict.upper()}
                        </div>
                    </div>
"""

    # 如果有 v8 结果，显示对比
    if v8_verdict:
        html += f"""
                    <div class="info-item">
                        <div class="info-label">V8 Verdict (对比)</div>
                        <div class="info-value" style="color: {'#6EE7B7' if v8_verdict == 'pass' else '#F87171'}">
                            {v8_verdict.upper()}
                        </div>
                    </div>
"""

    html += f"""
                </div>
                <div class="info-item" style="margin-top: 1rem;">
                    <div class="info-label">Instruction</div>
                    <div class="info-value" style="line-height: 1.6;">{instruction}</div>
                </div>
            </div>

            <!-- Original Images -->
            <div class="section">
                <h2 class="section-title">🖼️ Source vs Target</h2>
                <div class="images-grid">
                    <div class="image-card">
                        <img src="data:image/jpeg;base64,{src_b64}" alt="Source">
                        <div class="image-caption">Source Image</div>
                    </div>
                    <div class="image-card">
                        <img src="data:image/jpeg;base64,{tgt_b64}" alt="Target">
                        <div class="image-caption">Generated Image</div>
                    </div>
                </div>
            </div>
"""

    # Add ROI visualization section if available
    if src_with_rois_b64 or tgt_with_rois_b64:
        html += f"""
            <!-- ROI Detection -->
            <div class="section">
                <h2 class="section-title">🎯 ROI Detection Results</h2>
                <div class="images-grid">
"""
        if src_with_rois_b64:
            html += f"""
                    <div class="image-card">
                        <img src="data:image/png;base64,{src_with_rois_b64}" alt="Source with ROIs">
                        <div class="image-caption">Source Image ({len(src_rois)} ROIs detected)</div>
                    </div>
"""
        if tgt_with_rois_b64:
            html += f"""
                    <div class="image-card">
                        <img src="data:image/png;base64,{tgt_with_rois_b64}" alt="Target with ROIs">
                        <div class="image-caption">Target Image ({len(tgt_rois)} ROIs detected)</div>
                    </div>
"""
        html += """
                </div>
            </div>
"""

    html += f"""
            <!-- Q-H-E-P Results -->
            <div class="section">
                <h2 class="section-title">🎯 Q-H-E-P Layer Results</h2>
                <div class="qhep-grid">
"""

    # Q layer
    Q_class = 'pass' if Q_qualified else 'fail'
    Q_status = '✅ PASS' if Q_qualified else '❌ FAIL'
    html += f"""
                    <div class="qhep-card {Q_class}">
                        <div class="qhep-layer">Q</div>
                        <div class="qhep-status">{Q_status}</div>
                        <div class="qhep-score">Baseline Quality</div>
                    </div>
"""

    # H layer
    H_class = 'pass' if H_qualified else 'fail'
    H_status = '✅ PASS' if H_qualified else '❌ FAIL'
    html += f"""
                    <div class="qhep-card {H_class}">
                        <div class="qhep-layer">H</div>
                        <div class="qhep-status">{H_status}</div>
                        <div class="qhep-score">Hard Gate</div>
                    </div>
"""

    # E layer
    html += f"""
                    <div class="qhep-card pass">
                        <div class="qhep-layer">E</div>
                        <div class="qhep-status">{E_score:.3f}</div>
                        <div class="qhep-score">Edit Quality</div>
                    </div>
"""

    # P layer
    html += f"""
                    <div class="qhep-card pass">
                        <div class="qhep-layer">P</div>
                        <div class="qhep-status">{P_score:.3f}</div>
                        <div class="qhep-score">Preserve Quality</div>
                    </div>
                </div>
            </div>

            <!-- Visualization Tools -->
            <div class="section">
                <h2 class="section-title">🎨 Visualization Tools</h2>
                <div class="viz-grid">
"""

    # 可视化工具顺序和描述（使用实际的 key 名称）
    viz_order = [
        ('overlay_color', '阴阳图 (Overlay)', 'Source和Target叠加显示，红色=source，青色=target'),
        ('overlay_brightness', '亮度变化图', '蓝色=变暗，黄色=变亮'),
        ('chroma_change', '色度变化图', '蓝色=饱和度降低，红色=饱和度提高'),
        ('diff_heatmap', '差异热力图', '红色表示差异大的区域'),
        ('canny_overlay', 'Canny边缘叠加', '红色=source边缘，绿色=target边缘'),
        ('canny_black', 'Canny边缘对比', '黑底清晰的边缘对比'),
        ('sift_keypoints_overlay', 'SIFT特征匹配', '绿线=匹配点，验证对齐质量'),
    ]

    for key, title, desc in viz_order:
        if key in viz_results:
            img_b64 = viz_results[key]
            if img_b64:
                html += f"""
                    <div class="viz-card">
                        <img src="data:image/png;base64,{img_b64}" alt="{title}">
                        <div class="viz-title">{title}</div>
                        <div class="viz-description">{desc}</div>
                    </div>
"""

    html += """
                </div>
            </div>

            <!-- Atomic Checks -->
            <div class="section">
                <h2 class="section-title">🔍 Atomic Check Details</h2>
"""

    # 原子检查项
    for check in atomic_checks:
        description = check.get('description', 'N/A')
        score = check.get('quality_score', 0.0)
        visual_obs = check.get('visual_observation', '')
        reasoning = check.get('reasoning', '')
        confidence = check.get('confidence', 'unknown')

        # HEP usage
        hep_usage = check.get('hep_usage', {})
        is_hard_gate = hep_usage.get('hard_gate', False)
        is_edit = hep_usage.get('edit_quality', False)
        is_preserve = hep_usage.get('preserve_quality', False)

        # Get relevant ROIs for this check
        relevant_rois = check.get('relevant_rois', [])

        # 分类
        check_class = 'pass' if score >= 6.0 else 'fail'

        if score >= 7.0:
            score_class = 'high'
        elif score >= 5.0:
            score_class = 'medium'
        else:
            score_class = 'low'

        # Badge
        badges = []
        if is_edit:
            badges.append('<span class="badge E">E</span>')
        if is_preserve:
            badges.append('<span class="badge P">P</span>')
        if is_hard_gate:
            badges.append('<span class="badge H">HARD GATE</span>')

        html += f"""
                <div class="check-item {check_class}">
                    <div class="check-header">
                        <div class="check-title">
                            {description}
                            <div style="margin-top: 0.5rem;">{''.join(badges)}</div>
                        </div>
                        <div class="check-score {score_class}">{score:.1f}</div>
                    </div>
                    <div class="check-content">
"""

        # Add ROI visualization if relevant ROIs exist
        if relevant_rois and (src_rois or tgt_rois):
            html += """
                        <div class="check-label">Relevant ROIs:</div>
                        <div class="images-grid" style="margin-bottom: 1rem;">
"""
            # Generate images with only relevant ROIs highlighted
            if src_rois:
                relevant_src_rois = [roi for roi in src_rois if roi.get('roi_id') in relevant_rois]
                if relevant_src_rois:
                    src_relevant_b64 = draw_rois_on_image(src_path, relevant_src_rois)
                    html += f"""
                            <div class="image-card">
                                <img src="data:image/png;base64,{src_relevant_b64}" alt="Source ROIs">
                                <div class="image-caption">Source ({len(relevant_src_rois)} relevant ROIs)</div>
                            </div>
"""
            if tgt_rois:
                relevant_tgt_rois = [roi for roi in tgt_rois if roi.get('roi_id') in relevant_rois]
                if relevant_tgt_rois:
                    tgt_relevant_b64 = draw_rois_on_image(tgt_path, relevant_tgt_rois)
                    html += f"""
                            <div class="image-card">
                                <img src="data:image/png;base64,{tgt_relevant_b64}" alt="Target ROIs">
                                <div class="image-caption">Target ({len(relevant_tgt_rois)} relevant ROIs)</div>
                            </div>
"""
            html += """
                        </div>
"""

        if visual_obs:
            html += f"""
                        <div class="check-label">Visual Observation:</div>
                        <div>{visual_obs}</div>
"""

        if reasoning:
            html += f"""
                        <div class="check-label">Reasoning:</div>
                        <div>{reasoning}</div>
"""

        html += f"""
                        <div style="margin-top: 1rem; color: #64748B; font-size: 0.85rem;">
                            Confidence: {confidence}
                        </div>
                    </div>
                </div>
"""

    html += """
            </div>

            <!-- Annotation Section -->
            <div class="annotation-section">
                <h2 class="annotation-title">✍️ 标注确认</h2>

                <div class="verdict-display """ + ('pass' if verdict == 'pass' else 'fail') + """">
                    <div class="verdict-label">V9 系统判决</div>
                    <div class="verdict-value">""" + verdict.upper() + """</div>
                </div>

                <form class="annotation-form" id="annotationForm">
                    <div class="form-group">
                        <label class="form-label">你是否同意这个判决？</label>
                        <div class="radio-group">
                            <div class="radio-option correct">
                                <input type="radio" name="agreement" value="agree" id="agree">
                                <label for="agree" style="cursor: pointer; display: block; padding: 1rem 0;">
                                    <div style="font-size: 2rem; margin-bottom: 0.5rem;">✅</div>
                                    <div style="font-size: 1.1rem; font-weight: 600;">同意</div>
                                    <div style="font-size: 0.85rem; color: #94A3B8; margin-top: 0.5rem;">判决正确</div>
                                </label>
                            </div>
                            <div class="radio-option incorrect">
                                <input type="radio" name="agreement" value="disagree" id="disagree">
                                <label for="disagree" style="cursor: pointer; display: block; padding: 1rem 0;">
                                    <div style="font-size: 2rem; margin-bottom: 0.5rem;">❌</div>
                                    <div style="font-size: 1.1rem; font-weight: 600;">不同意</div>
                                    <div style="font-size: 0.85rem; color: #94A3B8; margin-top: 0.5rem;">判决有误</div>
                                </label>
                            </div>
                        </div>
                    </div>

                    <div class="form-group">
                        <label class="form-label" for="feedback">标注说明（可选）</label>
                        <textarea id="feedback" name="feedback" placeholder="请说明你的理由，特别是如果你不同意系统判决的话..."></textarea>
                    </div>

                    <button type="submit" class="submit-button">提交标注</button>
                </form>
            </div>

            <div class="timestamp">
                Generated on """ + datetime.now().strftime('%Y-%m-%d %H:%M:%S') + """ by V9 Annotation Report Generator
            </div>
        </div>
    </div>

    <script>
        // 表单提交处理
        document.getElementById('annotationForm').addEventListener('submit', function(e) {
            e.preventDefault();

            const agreement = document.querySelector('input[name="agreement"]:checked');
            const feedback = document.getElementById('feedback').value;

            if (!agreement) {
                alert('请选择是否同意判决');
                return;
            }

            const annotationData = {
                group_id: '""" + group_id + """',
                v9_verdict: '""" + verdict + """',
                annotator_agreement: agreement.value,
                annotator_feedback: feedback,
                timestamp: new Date().toISOString()
            };

            console.log('标注数据:', annotationData);

            // 保存到 localStorage
            const key = 'annotation_' + annotationData.group_id;
            localStorage.setItem(key, JSON.stringify(annotationData));

            // 也输出为 JSON（方便复制）
            const jsonOutput = JSON.stringify(annotationData, null, 2);

            alert('标注已保存！\\n\\n' + jsonOutput);

            // 可以在这里添加实际的提交逻辑（如发送到后端）
        });

        // Radio 选项点击效果
        document.querySelectorAll('.radio-option').forEach(option => {
            option.addEventListener('click', function() {
                const radio = this.querySelector('input[type="radio"]');
                radio.checked = true;
            });
        });
    </script>
</body>
</html>
"""

    # 写入文件
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"✅ 标注报告已生成: {output_path}")
    print(f"📊 包含 {len(atomic_checks)} 个原子检查项")
    print(f"🎨 包含 {len(viz_results)} 个可视化工具")


def main():
    import argparse

    parser = argparse.ArgumentParser(description='生成标注报告')
    parser.add_argument('--input', type=str, required=True,
                      help='测试数据路径（JSON/JSONL 文件或目录）')
    parser.add_argument('--case_index', type=int, default=0,
                      help='测试用例索引（默认 0）')
    parser.add_argument('--output', type=str, default=None,
                      help='输出 HTML 文件路径')

    args = parser.parse_args()

    print(f"{'='*60}")
    print(f"从数据文件加载: {args.input}")
    print(f"{'='*60}\n")

    # 加载数据
    print("📂 加载测试数据...")
    cases = load_test_cases(args.input)
    print(f"✅ 加载了 {len(cases)} 个 case\n")

    # 检查索引
    if args.case_index >= len(cases):
        print(f"❌ 错误: case_index {args.case_index} 超出范围（共 {len(cases)} 个 case）")
        return 1

    # 规范化数据
    case_data = normalize_case_data(cases[args.case_index])

    # 默认输出文件名
    if args.output is None:
        args.output = f'annotation_case_{args.case_index}.html'

    # 生成报告
    print(f"🎨 生成 Case {args.case_index} 的标注报告...\n")
    generate_annotation_html(case_data, args.output)

    print(f"\n{'='*60}")
    print(f"✅ 完成！")
    print(f"📄 打开浏览器查看: file://{Path(args.output).absolute()}")
    print(f"{'='*60}\n")

    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
