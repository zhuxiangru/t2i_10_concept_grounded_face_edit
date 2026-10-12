#!/usr/bin/env python3
"""
Generate HTML report for V9 judgment process visualization.

This script runs judge_one on a single case and generates a comprehensive HTML
report showing:
- All 9 visualization tools with images
- ROI annotations
- LLM questions and answers for each check
- Individual check scores
- Q-H-E-P layer results
- Final verdict

Usage:
    python generate_html_report.py --case_index 0
    python generate_html_report.py --case_index 0 --output report.html
"""

import json
import os
import sys
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.orchestrator.judge_one import judge_one
from src.data.loaders import load_test_cases, load_single_case
from src.utils.image_utils import image_to_base64


def generate_html_report(
    case_data: Dict[str, Any],
    judgment_result: Dict[str, Any],
    output_path: str = "v9_judgment_report.html"
):
    """
    Generate comprehensive HTML report for a single case judgment.

    Args:
        case_data: Original case data (uid, op, instruction, etc.)
        judgment_result: Result from judge_one()
        output_path: Output HTML file path
    """

    # Extract key information
    uid = case_data['uid']
    op = case_data['op']
    instruction = case_data['instruction']
    src_path = case_data['src_path']
    tgt_path = case_data['tgt_path']

    aggregated = judgment_result.get('aggregated', {})
    atomic_check_results = judgment_result.get('atomic_check_results', [])

    # Generate visualizations fresh (don't use tool_results from judgment)
    print("🎨 生成可视化图像...")
    from src.tools.batch_visualization import run_visualization_tools_with_images
    visualization_results = run_visualization_tools_with_images(src_path, tgt_path)
    print(f"✅ 生成了 {len(visualization_results)} 个可视化图像")

    # Q-H-E-P results
    Q_result = aggregated.get('Q', {})
    H_result = aggregated.get('H', {})
    E_result = aggregated.get('E', {})
    P_result = aggregated.get('P', {})

    # Start HTML
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>V9 Judgment Report - {uid}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
                         'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #0A0D12 0%, #1E2636 100%);
            color: #E5E7EB;
            padding: 2rem;
            line-height: 1.6;
        }}

        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: #0F131C;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
            overflow: hidden;
        }}

        .header {{
            background: linear-gradient(135deg, #1E2636 0%, #161D2B 100%);
            padding: 2rem;
            border-bottom: 2px solid #38BDF8;
        }}

        .header h1 {{
            font-size: 2rem;
            font-weight: 600;
            margin-bottom: 0.5rem;
            color: #38BDF8;
        }}

        .header .meta {{
            color: #9CA3AF;
            font-size: 0.9rem;
        }}

        .content {{
            padding: 2rem;
        }}

        .section {{
            margin-bottom: 2rem;
            background: #161D2B;
            border-radius: 12px;
            padding: 1.5rem;
            border: 1px solid #1E2636;
        }}

        .section-title {{
            font-size: 1.5rem;
            font-weight: 600;
            margin-bottom: 1rem;
            color: #6EE7B7;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }}

        .section-title::before {{
            content: '';
            width: 4px;
            height: 1.5rem;
            background: #6EE7B7;
            border-radius: 2px;
        }}

        .case-info {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 1rem;
        }}

        .info-item {{
            background: #0F131C;
            padding: 1rem;
            border-radius: 8px;
            border: 1px solid #1E2636;
        }}

        .info-label {{
            color: #9CA3AF;
            font-size: 0.85rem;
            margin-bottom: 0.5rem;
        }}

        .info-value {{
            color: #E5E7EB;
            font-weight: 500;
        }}

        .images-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 1.5rem;
            margin-top: 1rem;
        }}

        .image-card {{
            background: #0F131C;
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid #1E2636;
        }}

        .image-card img {{
            width: 100%;
            height: auto;
            display: block;
        }}

        .image-caption {{
            padding: 0.75rem;
            color: #9CA3AF;
            font-size: 0.9rem;
            text-align: center;
            background: #0A0D12;
        }}

        .qhep-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 1rem;
            margin-top: 1rem;
        }}

        .qhep-card {{
            background: #0F131C;
            border-radius: 8px;
            padding: 1.5rem;
            text-align: center;
            border: 2px solid;
            position: relative;
        }}

        .qhep-card.pass {{
            border-color: #6EE7B7;
            background: linear-gradient(135deg, #0F131C 0%, #1a3a2e 100%);
        }}

        .qhep-card.fail {{
            border-color: #F87171;
            background: linear-gradient(135deg, #0F131C 0%, #3a1a1a 100%);
        }}

        .qhep-layer {{
            font-size: 2rem;
            font-weight: 700;
            margin-bottom: 0.5rem;
        }}

        .qhep-card.pass .qhep-layer {{
            color: #6EE7B7;
        }}

        .qhep-card.fail .qhep-layer {{
            color: #F87171;
        }}

        .qhep-status {{
            font-size: 1.2rem;
            font-weight: 600;
            margin-bottom: 0.5rem;
        }}

        .qhep-score {{
            color: #9CA3AF;
            font-size: 0.9rem;
        }}

        .check-item {{
            background: #0F131C;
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
            font-size: 1.1rem;
            font-weight: 600;
            color: #E5E7EB;
        }}

        .check-score {{
            font-size: 1.5rem;
            font-weight: 700;
            padding: 0.25rem 0.75rem;
            border-radius: 6px;
            background: #1E2636;
        }}

        .check-score.high {{
            color: #6EE7B7;
        }}

        .check-score.medium {{
            color: #E9A568;
        }}

        .check-score.low {{
            color: #F87171;
        }}

        .check-question {{
            background: #1E2636;
            padding: 0.75rem;
            border-radius: 6px;
            margin-bottom: 0.75rem;
            font-size: 0.9rem;
        }}

        .check-answer {{
            color: #D1D5DB;
            line-height: 1.8;
        }}

        .badge {{
            display: inline-block;
            padding: 0.25rem 0.75rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
        }}

        .badge.E {{
            background: #38BDF8;
            color: #0A0D12;
        }}

        .badge.P {{
            background: #6EE7B7;
            color: #0A0D12;
        }}

        .badge.H {{
            background: #E9A568;
            color: #0A0D12;
        }}

        .viz-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
            gap: 1.5rem;
            margin-top: 1rem;
        }}

        .viz-card {{
            background: #0F131C;
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid #1E2636;
        }}

        .viz-card img {{
            width: 100%;
            height: auto;
            display: block;
            background: #000;
        }}

        .viz-title {{
            padding: 1rem;
            background: #0A0D12;
            font-weight: 600;
            color: #38BDF8;
            border-top: 1px solid #1E2636;
        }}

        .viz-description {{
            padding: 0.75rem 1rem 1rem 1rem;
            color: #9CA3AF;
            font-size: 0.85rem;
            line-height: 1.6;
            background: #0A0D12;
        }}

        .final-verdict {{
            background: linear-gradient(135deg, #1E2636 0%, #161D2B 100%);
            border-radius: 12px;
            padding: 2rem;
            text-align: center;
            border: 3px solid;
            margin-top: 2rem;
        }}

        .final-verdict.pass {{
            border-color: #6EE7B7;
        }}

        .final-verdict.fail {{
            border-color: #F87171;
        }}

        .final-verdict-title {{
            font-size: 2rem;
            font-weight: 700;
            margin-bottom: 0.5rem;
        }}

        .final-verdict.pass .final-verdict-title {{
            color: #6EE7B7;
        }}

        .final-verdict.fail .final-verdict-title {{
            color: #F87171;
        }}

        .timestamp {{
            text-align: center;
            color: #6B7280;
            font-size: 0.85rem;
            margin-top: 2rem;
            padding-top: 2rem;
            border-top: 1px solid #1E2636;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>V9 Judgment Report</h1>
            <div class="meta">UID: {uid} | Operation: {op}</div>
        </div>

        <div class="content">
            <!-- Case Information -->
            <div class="section">
                <h2 class="section-title">📋 Case Information</h2>
                <div class="case-info">
                    <div class="info-item">
                        <div class="info-label">UID</div>
                        <div class="info-value">{uid}</div>
                    </div>
                    <div class="info-item">
                        <div class="info-label">Operation</div>
                        <div class="info-value">{op}</div>
                    </div>
                    <div class="info-item">
                        <div class="info-label">Instruction</div>
                        <div class="info-value">{instruction}</div>
                    </div>
                </div>
            </div>
"""

    # Original Images
    html += """
            <!-- Original Images -->
            <div class="section">
                <h2 class="section-title">🖼️ Original Images</h2>
                <div class="images-grid">
"""

    # Source image
    src_b64 = image_to_base64(src_path)
    if src_b64:
        html += f"""
                    <div class="image-card">
                        <img src="data:image/jpeg;base64,{src_b64}" alt="Source">
                        <div class="image-caption">Source Image</div>
                    </div>
"""

    # Target image
    tgt_b64 = image_to_base64(tgt_path)
    if tgt_b64:
        html += f"""
                    <div class="image-card">
                        <img src="data:image/jpeg;base64,{tgt_b64}" alt="Target">
                        <div class="image-caption">Target Image (Generated)</div>
                    </div>
"""

    html += """
                </div>
            </div>
"""

    # Q-H-E-P Results
    html += """
            <!-- Q-H-E-P Results -->
            <div class="section">
                <h2 class="section-title">🎯 Q-H-E-P Layer Results</h2>
                <div class="qhep-grid">
"""

    # Q layer
    Q_pass = Q_result.get('qualified', False)
    Q_class = 'pass' if Q_pass else 'fail'
    Q_status = '✅ PASS' if Q_pass else '❌ FAIL'
    Q_details = f"All checks >= {Q_result.get('threshold', 6.0)}"
    html += f"""
                    <div class="qhep-card {Q_class}">
                        <div class="qhep-layer">Q</div>
                        <div class="qhep-status">{Q_status}</div>
                        <div class="qhep-score">{Q_details}</div>
                    </div>
"""

    # H layer
    H_pass = H_result.get('qualified', False)
    H_class = 'pass' if H_pass else 'fail'
    H_status = '✅ PASS' if H_pass else '❌ FAIL'
    H_details = f"Hard gates >= {H_result.get('threshold', 7.0)}"
    html += f"""
                    <div class="qhep-card {H_class}">
                        <div class="qhep-layer">H</div>
                        <div class="qhep-status">{H_status}</div>
                        <div class="qhep-score">{H_details}</div>
                    </div>
"""

    # E layer
    E_score = E_result.get('score', 0.0)
    E_class = 'pass'  # E layer doesn't fail, just ranks
    E_status = f"Score: {E_score:.3f}"
    html += f"""
                    <div class="qhep-card {E_class}">
                        <div class="qhep-layer">E</div>
                        <div class="qhep-status">{E_status}</div>
                        <div class="qhep-score">Edit Quality</div>
                    </div>
"""

    # P layer
    P_score = P_result.get('score', 0.0)
    P_class = 'pass'  # P layer doesn't fail, just ranks
    P_status = f"Score: {P_score:.3f}"
    html += f"""
                    <div class="qhep-card {P_class}">
                        <div class="qhep-layer">P</div>
                        <div class="qhep-status">{P_status}</div>
                        <div class="qhep-score">Preserve Quality</div>
                    </div>
"""

    html += """
                </div>
            </div>
"""

    # Visualization Tools
    if visualization_results:
        html += """
            <!-- Visualization Tools -->
            <div class="section">
                <h2 class="section-title">🎨 Visualization Tools</h2>
                <div class="viz-grid">
"""

        viz_order = [
            ('overlay_visualization', '阴阳图 (Overlay)', 'Source和Target叠加显示，红色=source，青色=target，用于检测位置偏移'),
            ('brightness_change', '亮度变化图 (Brightness Change)', '显示明暗对比变化，蓝色=变暗，黄色=变亮'),
            ('chroma_change', '色度变化图 (Chroma Change)', '显示饱和度变化，蓝色=饱和度降低，红色=饱和度提高'),
            ('diff_heatmap', '差异热力图 (Diff Heatmap)', '快速定位变化区域，红色表示差异大'),
            ('alpha_blend', '50%叠图 (Alpha Blend)', '检测细微的几何变化'),
            ('canny_overlay', 'Canny边缘叠加 (Edge Overlay)', '红色=source边缘，绿色=target边缘'),
            ('canny_comparison', 'Canny边缘对比 (Edge Comparison)', '黑底更清晰的边缘对比'),
            ('sift_matching', 'SIFT特征匹配 (Feature Matching)', '验证对齐质量，绿线=匹配点'),
            ('roi_annotation', 'ROI标注 (ROI Annotation)', '标注关注区域，红框=ROI'),
        ]

        for key, title, desc in viz_order:
            if key in visualization_results:
                img_b64 = visualization_results[key]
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
"""

    # Atomic Checks
    html += """
            <!-- Atomic Checks -->
            <div class="section">
                <h2 class="section-title">🔍 Atomic Check Details</h2>
"""

    for check in atomic_check_results:
        check_id = check.get('check_id', 'unknown')
        description = check.get('description', 'No description')

        # The actual fields from judge_atomic_checks_batch
        visual_observation = check.get('visual_observation', '')
        reasoning = check.get('reasoning', '')
        confidence = check.get('confidence', 'unknown')
        score = check.get('quality_score', 0.0)

        # Get HEP usage
        hep_usage = check.get('hep_usage', {})
        is_hard_gate = hep_usage.get('hard_gate', False)
        is_edit_quality = hep_usage.get('edit_quality', False)
        is_preserve_quality = hep_usage.get('preserve_quality', False)

        # Determine check type
        if is_edit_quality:
            check_type = 'E'
        elif is_preserve_quality:
            check_type = 'P'
        else:
            check_type = 'H'

        # Determine pass/fail
        check_class = 'pass' if score >= 6.0 else 'fail'

        # Score color
        if score >= 7.0:
            score_class = 'high'
        elif score >= 5.0:
            score_class = 'medium'
        else:
            score_class = 'low'

        # Type badge
        type_badge = f'<span class="badge {check_type}">{check_type}</span>'
        if is_hard_gate:
            type_badge += ' <span class="badge H">HARD GATE</span>'

        html += f"""
                <div class="check-item {check_class}">
                    <div class="check-header">
                        <div>
                            <div class="check-title">{description}</div>
                            <div style="margin-top: 0.5rem;">{type_badge}</div>
                        </div>
                        <div class="check-score {score_class}">{score:.1f}/10</div>
                    </div>
"""

        # Visual Observation section
        if visual_observation:
            html += f"""
                    <div class="check-question">
                        <strong>Visual Observation:</strong> {visual_observation}
                    </div>
"""

        # Reasoning section
        if reasoning:
            html += f"""
                    <div class="check-answer">
                        <strong>Reasoning:</strong> {reasoning}
                    </div>
"""

        # Confidence
        html += f"""
                    <div style="margin-top: 0.5rem; color: #9CA3AF; font-size: 0.85rem;">
                        <strong>Confidence:</strong> {confidence}
                    </div>
                </div>
"""

    html += """
            </div>
"""

    # Final Verdict
    overall_pass = Q_pass and H_pass
    verdict_class = 'pass' if overall_pass else 'fail'
    verdict_text = '✅ QUALIFIED' if overall_pass else '❌ NOT QUALIFIED'
    verdict_message = 'This candidate passes Q and H layers.' if overall_pass else 'This candidate failed Q or H layer.'

    html += f"""
            <!-- Final Verdict -->
            <div class="final-verdict {verdict_class}">
                <div class="final-verdict-title">{verdict_text}</div>
                <div style="color: #9CA3AF; margin-top: 0.5rem;">{verdict_message}</div>
                <div style="margin-top: 1rem; color: #D1D5DB;">
                    E-score: {E_score:.3f} | P-score: {P_score:.3f}
                </div>
            </div>

            <div class="timestamp">
                Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} by V9 Report Generator
            </div>
        </div>
    </div>
</body>
</html>
"""

    # Write HTML file
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"✅ HTML report generated: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Generate HTML report for V9 judgment')
    parser.add_argument('--case_index', type=int, default=0,
                      help='Index of test case (0-28)')
    parser.add_argument('--output', type=str, default='v9_judgment_report.html',
                      help='Output HTML file path')
    parser.add_argument('--Q_threshold', type=float, default=6.0,
                      help='Q layer threshold')
    parser.add_argument('--H_threshold', type=float, default=7.0,
                      help='H layer threshold')

    args = parser.parse_args()

    # Load single test case
    print(f"Loading test case {args.case_index}...")
    try:
        case_data = load_single_case(case_index=args.case_index)
    except (FileNotFoundError, IndexError) as e:
        print(f"Error: {e}")
        return 1
    print(f"\n{'='*60}")
    print(f"Running judgment on case {args.case_index}: {case_data['uid']}")
    print(f"{'='*60}\n")

    # Run judgment
    print("Running judge_one...")
    result = judge_one(
        uid=case_data['uid'],
        op=case_data['op'],
        instruction=case_data['instruction'],
        src_path=case_data['src_path'],
        tgt_path=case_data['tgt_path'],
        detector_engine='gpt-5.6-luna',
        classifier_engine='gpt-5.6-luna',
        judge_engine='gpt-5.6-luna',
        arbiter_engine='gpt-5.6-luna',
        verifier_engine='gpt-5.6-luna',
        Q_threshold=args.Q_threshold,
        H_threshold=args.H_threshold,
        use_enhanced_tools=True,
        use_roi_refinement=True,
        verbose=True,
    )

    print("\nJudgment complete. Generating HTML report...")

    # Generate HTML report
    generate_html_report(
        case_data=case_data,
        judgment_result=result,
        output_path=args.output
    )

    print(f"\n{'='*60}")
    print(f"✅ Report generated successfully!")
    print(f"Open in browser: file://{os.path.abspath(args.output)}")
    print(f"{'='*60}\n")

    return 0


if __name__ == '__main__':
    sys.exit(main())
