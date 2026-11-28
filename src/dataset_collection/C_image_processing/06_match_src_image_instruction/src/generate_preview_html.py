#!/usr/bin/env python3
"""
Generate HTML preview for annotation from hc_labeled.jsonl files.
"""
import json
import random
import argparse
import base64
from pathlib import Path
import sys as _image_path_sys
_image_path_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from image_paths import resolve_image_path
from datetime import datetime


def image_to_base64(image_path):
    """Convert image to base64 string."""
    try:
        with open(image_path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')
    except Exception as e:
        print(f"Warning: Failed to encode image {image_path}: {e}")
        return None


HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Forward Instruction Quality Review - {dataset_name}</title>
  <style>
    * {{
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }}

    :root {{
      --surface-0: #05070C;
      --surface-1: #0A0D12;
      --surface-2: #0F131C;
      --surface-3: #161D2B;
      --surface-4: #1E2636;
      --accent: #38BDF8;
      --accent-dim: #1E5A7A;
      --text-primary: #E8EBF0;
      --text-secondary: #9BA3B4;
      --text-dim: #6B7280;
      --border: #2A3441;
      --success: #6EE7B7;
      --warning: #F59E0B;
      --error: #EF4444;
    }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
      background: var(--surface-0);
      color: var(--text-primary);
      line-height: 1.6;
      padding: clamp(1rem, 3vw, 2rem);
    }}

    .header {{
      max-width: 1400px;
      margin: 0 auto 2rem;
      padding: 1.5rem;
      background: var(--surface-2);
      border-radius: 12px;
      border: 1px solid var(--border);
    }}

    h1 {{
      font-size: clamp(1.5rem, 4vw, 2rem);
      font-weight: 600;
      letter-spacing: -0.02em;
      margin-bottom: 0.5rem;
      color: var(--text-primary);
    }}

    .dataset-info {{
      font-size: 0.875rem;
      color: var(--text-dim);
      margin-top: 0.5rem;
    }}

    .stats {{
      display: flex;
      gap: 2rem;
      margin-top: 1rem;
      flex-wrap: wrap;
    }}

    .stat {{
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }}

    .stat-label {{
      font-size: 0.875rem;
      color: var(--text-dim);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}

    .stat-value {{
      font-size: 1.5rem;
      font-weight: 600;
      color: var(--accent);
    }}

    .container {{
      max-width: 1400px;
      margin: 0 auto;
      display: grid;
      gap: 1.5rem;
    }}

    .sample-card {{
      background: var(--surface-2);
      border-radius: 12px;
      border: 1px solid var(--border);
      overflow: hidden;
      display: grid;
      grid-template-columns: 400px 1fr;
      gap: 1.5rem;
      transition: border-color 0.2s;
    }}

    .sample-card:hover {{
      border-color: var(--accent-dim);
    }}

    .image-section {{
      background: var(--surface-1);
      padding: 1rem;
      display: flex;
      flex-direction: column;
      gap: 0.75rem;
    }}

    .image-wrapper {{
      position: relative;
      width: 100%;
      aspect-ratio: 4/3;
      background: var(--surface-0);
      border-radius: 8px;
      overflow: hidden;
    }}

    .image-wrapper img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
    }}

    .image-meta {{
      font-size: 0.75rem;
      color: var(--text-dim);
      font-family: "SF Mono", Monaco, monospace;
    }}

    .content-section {{
      padding: 1.5rem;
      display: flex;
      flex-direction: column;
      gap: 1.25rem;
    }}

    .uid {{
      font-family: "SF Mono", Monaco, monospace;
      font-size: 0.875rem;
      color: var(--text-secondary);
      padding: 0.5rem 0.75rem;
      background: var(--surface-3);
      border-radius: 6px;
      width: fit-content;
    }}

    .instruction-box {{
      background: var(--surface-3);
      padding: 1rem;
      border-radius: 8px;
      border-left: 3px solid var(--accent);
    }}

    .instruction-box.fixed {{
      border-left-color: var(--warning);
    }}

    .instruction-label {{
      font-size: 0.75rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-dim);
      margin-bottom: 0.5rem;
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }}

    .badge {{
      padding: 0.125rem 0.5rem;
      border-radius: 999px;
      font-size: 0.625rem;
      font-weight: 600;
    }}

    .badge-fixed {{
      background: var(--warning);
      color: var(--surface-0);
    }}

    .badge-passed {{
      background: var(--success);
      color: var(--surface-0);
    }}

    .instruction-text {{
      font-size: 0.9375rem;
      line-height: 1.6;
      color: var(--text-primary);
    }}

    .meta-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 1rem;
    }}

    .meta-item {{
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }}

    .meta-label {{
      font-size: 0.75rem;
      color: var(--text-dim);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}

    .meta-value {{
      font-size: 0.875rem;
      color: var(--text-secondary);
    }}

    .tag {{
      display: inline-block;
      padding: 0.25rem 0.75rem;
      background: var(--surface-4);
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 500;
      color: var(--text-secondary);
    }}

    .annotation-section {{
      background: var(--surface-3);
      padding: 1rem;
      border-radius: 8px;
      margin-top: auto;
    }}

    .annotation-label {{
      font-size: 0.875rem;
      margin-bottom: 0.75rem;
      color: var(--text-secondary);
    }}

    .button-group {{
      display: flex;
      gap: 0.75rem;
    }}

    button {{
      flex: 1;
      padding: 0.75rem;
      border: none;
      border-radius: 999px;
      font-size: 0.875rem;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.2s;
      font-family: inherit;
    }}

    .btn-good {{
      background: var(--success);
      color: var(--surface-0);
    }}

    .btn-good:hover {{
      filter: brightness(1.1);
    }}

    .btn-bad {{
      background: var(--error);
      color: white;
    }}

    .btn-bad:hover {{
      filter: brightness(1.1);
    }}

    .btn-skip {{
      background: var(--surface-4);
      color: var(--text-secondary);
    }}

    .btn-skip:hover {{
      background: var(--border);
    }}

    button.selected {{
      box-shadow: 0 0 0 3px var(--accent);
    }}

    .export-section {{
      position: fixed;
      bottom: 2rem;
      right: 2rem;
      z-index: 1000;
    }}

    .export-btn {{
      padding: 1rem 2rem;
      background: var(--accent);
      color: var(--surface-0);
      border: none;
      border-radius: 999px;
      font-size: 1rem;
      font-weight: 600;
      cursor: pointer;
      box-shadow: 0 4px 12px rgba(56, 189, 248, 0.3);
      transition: all 0.2s;
    }}

    .export-btn:hover {{
      transform: translateY(-2px);
      box-shadow: 0 6px 16px rgba(56, 189, 248, 0.4);
    }}

    @media (max-width: 1024px) {{
      .sample-card {{
        grid-template-columns: 1fr;
      }}

      .image-section {{
        max-width: 500px;
        margin: 0 auto;
        width: 100%;
      }}
    }}
  </style>
</head>
<body>
  <div class="header">
    <h1>Forward Instruction Quality Review</h1>
    <div class="dataset-info">
      Dataset: {dataset_name} | Generated: {timestamp}
    </div>
    <div class="stats">
      <div class="stat">
        <div class="stat-label">With Judge Info</div>
        <div class="stat-value">{judged_samples:,}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Preview Samples</div>
        <div class="stat-value" id="preview-count">{preview_count}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Annotated</div>
        <div class="stat-value" id="annotated-count">0</div>
      </div>
    </div>
  </div>

  <div class="container" id="samples-container"></div>

  <div class="export-section">
    <button class="export-btn" onclick="exportAnnotations()">Export Annotations</button>
  </div>

  <script>
    const samples = {samples_json};
    const annotations = {{}};

    function renderSamples() {{
      const container = document.getElementById('samples-container');

      samples.forEach((sample, index) => {{
        const card = document.createElement('div');
        card.className = 'sample-card';
        card.id = `sample-${{index}}`;

        const imageSrc = sample.image_base64 ? `data:image/jpeg;base64,${{sample.image_base64}}` : '';

        const instructionBoxClass = sample.instruction_source === 'fixed' ? 'instruction-box fixed' : 'instruction-box';
        const instructionBadge = sample.instruction_source === 'fixed'
          ? '<span class="badge badge-fixed">FIXED</span>'
          : '<span class="badge badge-passed">PASSED</span>';

        // Compare instructions to show if changed
        const showComparison = sample.instruction !== sample.original_instruction;

        card.innerHTML = `
          <div class="image-section">
            <div class="image-wrapper">
              <img src="${{imageSrc}}" alt="Source image" onerror="this.parentElement.innerHTML='<div style=\\'display:flex;align-items:center;justify-content:center;height:100%;color:var(--text-dim)\\'>Image not found</div>'">
            </div>
            <div class="image-meta">${{sample.real_image_ref}}</div>
          </div>

          <div class="content-section">
            <div class="uid">${{sample.uid}}</div>

            ${{showComparison ? `
            <div class="instruction-box">
              <div class="instruction-label">Original Instruction</div>
              <div class="instruction-text">${{sample.original_instruction}}</div>
            </div>
            ` : ''}}

            <div class="${{instructionBoxClass}}">
              <div class="instruction-label">
                ${{showComparison ? 'Fixed' : 'Forward'}} Instruction
                ${{instructionBadge}}
              </div>
              <div class="instruction-text">${{sample.instruction}}</div>
            </div>

            <div class="meta-grid">
              <div class="meta-item">
                <div class="meta-label">Edit Type</div>
                <div class="meta-value"><span class="tag">${{sample.edit_type}}</span></div>
              </div>
              <div class="meta-item">
                <div class="meta-label">Person Count</div>
                <div class="meta-value"><span class="tag">${{sample.person_count}}</span></div>
              </div>
              <div class="meta-item">
                <div class="meta-label">Judge Verdict</div>
                <div class="meta-value"><span class="tag">${{sample.judge_verdict}}</span></div>
              </div>
            </div>

            <div class="annotation-section">
              <div class="annotation-label">Quality Assessment:</div>
              <div class="button-group">
                <button class="btn-good" onclick="annotate(${{index}}, 'good')">Good</button>
                <button class="btn-bad" onclick="annotate(${{index}}, 'bad')">Bad</button>
                <button class="btn-skip" onclick="annotate(${{index}}, 'skip')">Skip</button>
              </div>
            </div>
          </div>
        `;

        container.appendChild(card);
      }});
    }}

    function annotate(index, rating) {{
      annotations[samples[index].uid] = {{
        uid: samples[index].uid,
        rating: rating,
        timestamp: new Date().toISOString()
      }};

      const card = document.getElementById(`sample-${{index}}`);
      const buttons = card.querySelectorAll('button');
      buttons.forEach(btn => btn.classList.remove('selected'));

      const selectedButton = card.querySelector(`.btn-${{rating}}`);
      if (selectedButton) {{
        selectedButton.classList.add('selected');
      }}

      updateStats();
    }}

    function updateStats() {{
      const count = Object.keys(annotations).length;
      document.getElementById('annotated-count').textContent = count;
    }}

    function exportAnnotations() {{
      const data = {{
        dataset: '{dataset_name}',
        judged_samples: {judged_samples},
        preview_samples: samples.length,
        annotated_count: Object.keys(annotations).length,
        annotations: Object.values(annotations),
        export_time: new Date().toISOString()
      }};

      const blob = new Blob([JSON.stringify(data, null, 2)], {{ type: 'application/json' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `forward_instruction_annotations_{dataset_name}_${{new Date().toISOString().split('T')[0]}}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      console.log('Exported annotations:', data);
      alert(`Exported ${{Object.keys(annotations).length}} annotations`);
    }}

    renderSamples();
  </script>
</body>
</html>
'''


def load_samples(jsonl_path, image_base_path, num_samples=30, seed=42):
    """Load and sample from JSONL file - only samples with judge_info."""
    with open(jsonl_path, 'r') as f:
        lines = f.readlines()

    # Filter samples that have judge_info
    filtered_samples = []
    for idx, line in enumerate(lines):
        data = json.loads(line)
        if 'judge_info' in data and data['judge_info']:
            filtered_samples.append((idx, data))

    if len(filtered_samples) == 0:
        print(f"Warning: No samples with judge_info found in {jsonl_path}")
        return [], len(lines)

    random.seed(seed)
    if len(filtered_samples) <= num_samples:
        selected = filtered_samples
    else:
        selected = random.sample(filtered_samples, num_samples)

    samples = []
    for idx, data in selected:
        # Use fix_info.instruction if it was changed, otherwise use instructions[0]
        if 'fix_info' in data and data['fix_info']:
            if data['fix_info'].get('changed', False):
                instruction = data['fix_info']['instruction']
                instruction_source = 'fixed'
            else:
                instruction = data['instructions'][0]
                instruction_source = 'original_passed'
        else:
            instruction = data['instructions'][0]
            instruction_source = 'original'

        # Convert image to base64
        image_path = resolve_image_path(image_base_path, data.get('real_image_ref', ''))
        image_base64 = image_to_base64(image_path) if image_path.exists() else None

        samples.append({
            'uid': data['uid'],
            'instruction': instruction,
            'original_instruction': data['instructions'][0],  # Always show original
            'real_image_ref': data.get('real_image_ref', ''),
            'src_image_ref': data['src_image_ref'],
            'edit_type': data['source_edit_type'],
            'person_count': data.get('label', {}).get('person_count', 'unknown'),
            'instruction_source': instruction_source,
            'judge_verdict': data['judge_info'].get('verdict', 'unknown'),
            'fix_changed': data.get('fix_info', {}).get('changed', False),
            'image_base64': image_base64
        })

    return samples, len(lines)


def generate_html(jsonl_path, output_path, image_base_path, num_samples=30, seed=42):
    """Generate HTML preview from JSONL file."""
    samples, total_samples = load_samples(jsonl_path, image_base_path, num_samples, seed)

    # Extract dataset name from path
    dataset_name = Path(jsonl_path).parent.name

    html_content = HTML_TEMPLATE.format(
        dataset_name=dataset_name,
        timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        judged_samples=len(samples) if num_samples >= len(samples) else f"{len(samples)}+",
        preview_count=len(samples),
        samples_json=json.dumps(samples, ensure_ascii=False)
    )

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"✓ Generated HTML preview: {output_path}")
    print(f"  Samples with judge_info: {len(samples)}")
    print(f"  Dataset: {dataset_name}")


def main():
    parser = argparse.ArgumentParser(description='Generate HTML preview for annotation')
    parser.add_argument('--jsonl', type=str, required=True, help='Path to hc_labeled.jsonl file')
    parser.add_argument('--output', type=str, help='Output HTML path (default: outputs/preview_annotation_<dataset>.html)')
    parser.add_argument('--image-base', type=str,
                        default='/home/featurize/work/t2i_10_concept_grounded_face_edit/data/source_image_download/pico_download/outputs/source_images/',
                        help='Base path for images')
    parser.add_argument('--num-samples', type=int, default=30, help='Number of samples to preview')
    parser.add_argument('--seed', type=int, default=42, help='Random seed for sampling')

    args = parser.parse_args()

    jsonl_path = Path(args.jsonl)
    if not jsonl_path.exists():
        print(f"Error: JSONL file not found: {jsonl_path}")
        return 1

    if args.output:
        output_path = Path(args.output)
    else:
        dataset_name = jsonl_path.parent.name
        output_dir = jsonl_path.parent.parent.parent.parent
        output_path = output_dir / f'preview_annotation_{dataset_name}.html'

    generate_html(jsonl_path, output_path, args.image_base, args.num_samples, args.seed)
    return 0


if __name__ == '__main__':
    exit(main())
