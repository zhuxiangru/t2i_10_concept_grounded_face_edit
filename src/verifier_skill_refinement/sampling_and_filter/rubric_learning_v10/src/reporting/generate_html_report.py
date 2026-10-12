"""Render saved sample results as HTML, optionally with a judgment review form."""
import argparse
import json
from datetime import datetime
from html import escape
from pathlib import Path

from src.reporting.prepare_report_data import sample_candidate_for_report
from src.reporting.render_images_and_bboxes import render_judge_evidence, render_question_locations


STYLE = """
* { box-sizing: border-box; }
body {
    margin: 0; padding: 2rem; background: #0A0D12; color: #E5E7EB;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; line-height: 1.6;
}
.container { max-width: 1400px; margin: auto; }
.header, .section, .annotation-section, .final-verdict {
    margin-bottom: 2rem; padding: 1.5rem; background: #161D2B;
    border: 1px solid #1E2636; border-radius: 12px;
}
h1 { color: #38BDF8; }
h2 { color: #6EE7B7; }
.meta, .timestamp { color: #9CA3AF; }
.images-grid, .qhep-grid { display: grid; gap: 1rem; }
.images-grid { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
.qhep-grid { grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.image-card, .qhep-card, .question-item {
    padding: 1rem; background: #0F131C; border: 1px solid #1E2636; border-radius: 8px;
}
.image-card img { display: block; max-width: 100%; height: auto; }
.question-item { margin-bottom: 1rem; }
.question-header { display: flex; justify-content: space-between; gap: 1rem; }
.question-title, .qhep-layer { font-size: 1.2rem; font-weight: 600; }
.question-score { white-space: nowrap; }
.pass, .high { border-color: #6EE7B7; }
.fail, .low { border-color: #F87171; }
.high { color: #6EE7B7; }
.medium { color: #FBBF24; }
.low { color: #F87171; }
.badge { display: inline-block; margin: 0.5rem 0.3rem 0 0; padding: 0.1rem 0.5rem; border-radius: 4px; }
.badge.modify { background: #713F12; }
.badge.keep { background: #374151; }
.badge.E { background: #1E40AF; }
.badge.P { background: #065F46; }
.annotation-form { display: grid; gap: 1rem; }
.radio-group { display: flex; gap: 2rem; }
textarea { width: 100%; min-height: 100px; padding: 1rem; font: inherit; }
button { padding: 0.8rem; background: #38BDF8; border: none; border-radius: 6px; cursor: pointer; }
.timestamp { text-align: center; }
"""


def _render_scores(data: dict) -> str:
    score = data["score"]
    cards = []
    for layer, label in (("Q", "All questions"), ("H", "Hard gates")):
        qualified = score[layer]
        cards.append(f'''<div class="qhep-card {'pass' if qualified else 'fail'}">
            <div class="qhep-layer">{layer}</div>
            <div class="qhep-status">{'✅ PASS' if qualified else '❌ FAIL'}</div>
            <div>{label} &gt;= {data[f'{layer}_threshold']}</div></div>''')
    for layer, label in (("E", "Edit Quality"), ("P", "Preserve Quality")):
        value = score[layer]
        display = "Not applicable" if value is None else f"Score: {value:.3f}"
        cards.append(f'''<div class="qhep-card"><div class="qhep-layer">{layer}</div>
            <div class="qhep-status">{display}</div><div>{label}</div></div>''')
    return '<div class="section"><h2>Q-H-E-P Layer Results</h2><div class="qhep-grid">' + ''.join(cards) + '</div></div>'


def _render_question(question: dict, image_paths: list[str], Q_threshold: float) -> str:
    score = question["quality_score"]
    score_class = 'high' if score >= 7 else 'medium' if score >= 5 else 'low'
    badges = ''.join(
        f'<span class="badge {layer}">{label}</span>'
        for field, layer, label in (
            ("edit_visual_quality", "E", "E"),
            ("preserve_quality", "P", "P"),
        )
        if question["hep_usage"][field]
    )
    mode = question["requirement_mode"]
    badges = f'<span class="badge {mode}">{"M (modify)" if mode == "modify" else "Keep"}</span>' + badges
    hard_gate = str(question["hep_usage"]["correctness_hard_gate"]).lower()
    return f'''<div class="question-item {'pass' if score >= Q_threshold else 'fail'}">
        <div class="question-header">
            <div><div class="question-title">{escape(question['description'])}</div>{badges}</div>
            <div class="question-score {score_class}">{score:.1f}/10</div>
        </div>
        <p>correctness_hard_gate: {hard_gate}</p>
        {render_question_locations(question, image_paths)}
        <p><strong>Visual Observation:</strong> {escape(question['visual_observation'])}</p>
        <p><strong>Reasoning:</strong> {escape(question['reasoning'])}</p>
        <p><strong>Status:</strong> {escape(question['status'])} |
           <strong>Confidence:</strong> {escape(question['confidence'])}</p>
    </div>'''


def _render_question_review(review: dict) -> str:
    issues = ''.join(f'<li>{escape(issue)}</li>' for issue in review["issues"])
    return f'''<div class="section">
        <h2>Question Review: {escape(review['status'].upper())}</h2>
        <p>Revisions: {review['revisions']}</p>
        <ul>{issues}</ul>
    </div>'''


def _render_annotation_form(uid: str, verdict: str) -> str:
    identity = json.dumps({"group_id": uid, "v10_verdict": verdict}, ensure_ascii=False).replace('<', '\\u003c')
    return '''<div class="annotation-section"><h2>标注确认</h2>
        <form class="annotation-form" id="annotationForm">
            <div>你是否同意这个判决？</div>
            <div class="radio-group">
                <label><input type="radio" name="agreement" value="agree" required> 同意</label>
                <label><input type="radio" name="agreement" value="disagree"> 不同意</label>
            </div>
            <label for="feedback">标注说明（可选）</label>
            <textarea id="feedback"></textarea>
            <button type="submit">保存标注</button>
        </form></div>
        <script>
        document.getElementById('annotationForm').addEventListener('submit', function(event) {
            event.preventDefault();
            const annotationData = {
                ...''' + identity + ''',
                annotator_agreement: document.querySelector('input[name="agreement"]:checked').value,
                annotator_feedback: document.getElementById('feedback').value,
                timestamp: new Date().toISOString()
            };
            localStorage.setItem('annotation_' + annotationData.group_id, JSON.stringify(annotationData));
            alert('标注已保存！\\n\\n' + JSON.stringify(annotationData, null, 2));
        });
        </script>'''


def generate_html_report(
    sample: dict,
    output_path: str | Path,
    candidate_index: int = 0,
    *,
    annotate: bool = False,
) -> None:
    """Display one saved candidate; E/P=None means no applicable questions."""
    data = sample_candidate_for_report(sample, candidate_index)
    uid = data["uid"]
    qualified = data["score"]["Q"] and data["score"]["H"]
    verdict = "pass" if qualified else "fail"
    questions = ''.join(
        _render_question(question, data["image_paths"], data["Q_threshold"])
        for question in data["results"]
    )
    annotation = _render_annotation_form(uid, verdict) if annotate else ''
    question_review = _render_question_review(sample["question_review"]) if "question_review" in sample else ''
    html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>v10 {'Annotation' if annotate else 'Judgment Report'} - {escape(uid)}</title>
<style>{STYLE}</style></head><body><div class="container">
    <div class="header"><h1>v10 {'Judgment Annotation' if annotate else 'Judgment Report'}</h1>
        <div class="meta">UID: {escape(uid)}</div>
        <p>{escape(data['instruction'])}</p></div>
    {render_judge_evidence(data['image_paths'])}
    {_render_scores(data)}
    {question_review}
    <div class="section"><h2>Atomic Question Details</h2>{questions}</div>
    <div class="final-verdict {verdict}">
        <h2>{'✅ QUALIFIED' if qualified else '❌ NOT QUALIFIED'}</h2>
        <p>{'This candidate passes Q and H layers.' if qualified else 'This candidate failed Q or H layer.'}</p>
    </div>
    {annotation}
    <div class="timestamp">Generated on {datetime.now():%Y-%m-%d %H:%M:%S}</div>
</div></body></html>'''
    Path(output_path).write_text(html, encoding="utf-8")


def main(argv=None, *, annotate: bool = False) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Saved sample result JSON')
    parser.add_argument('--candidate-index', type=int, default=0)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    sample = json.loads(args.input.read_text(encoding='utf-8'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    generate_html_report(sample, args.output, args.candidate_index, annotate=annotate)
    print(f"HTML report generated: {args.output}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
