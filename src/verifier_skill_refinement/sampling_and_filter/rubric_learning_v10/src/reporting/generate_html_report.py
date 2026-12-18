"""Render saved sample results as HTML, optionally with a judgment review form."""
import argparse
import json
from datetime import datetime
from html import escape
from pathlib import Path

if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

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
.images-grid, .qcep-grid { display: grid; gap: 1rem; }
.images-grid { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
.qcep-grid { grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.image-card, .qcep-card, .question-item {
    padding: 1rem; background: #0F131C; border: 1px solid #1E2636; border-radius: 8px;
}
.image-card img { display: block; max-width: 100%; height: auto; }
.question-item { margin-bottom: 1rem; }
.question-header { display: flex; justify-content: space-between; gap: 1rem; }
.question-title, .qcep-layer { font-size: 1.2rem; font-weight: 600; }
.question-score { white-space: nowrap; }
.pass, .high { border-color: #6EE7B7; }
.fail, .low { border-color: #F87171; }
.high { color: #6EE7B7; }
.medium { color: #FBBF24; }
.low { color: #F87171; }
.badge { display: inline-block; margin: 0.5rem 0.3rem 0 0; padding: 0.1rem 0.5rem; border-radius: 4px; }
.badge.C { background: #6B21A8; }
.badge.E { background: #1E40AF; }
.badge.P { background: #065F46; }
.annotation-form { display: grid; gap: 1rem; }
.radio-group { display: flex; gap: 2rem; }
textarea { width: 100%; min-height: 100px; padding: 1rem; font: inherit; }
button { padding: 0.8rem; background: #38BDF8; border: none; border-radius: 6px; cursor: pointer; }
.timestamp { text-align: center; }
"""


def _render_rating(data: dict) -> str:
    rating = data.get("rating")
    rating_type = data.get("rating_type")
    if rating_type == "reward_question_gap":
        if not isinstance(rating, (tuple, list)) or len(rating) != 3:
            return ""
        maximum_gap, deficient_question_count, total_gap = rating
        return (f'<div class="section"><h2>Reward question-gap rating</h2>'
                f'<p>Maximum gap: {maximum_gap:.3f} · Questions with gaps: '
                f'{deficient_question_count} · Total gap: {total_gap:.3f}</p></div>')
    if rating_type == "data_selection_dnep":
        if not isinstance(rating, (tuple, list)) or len(rating) != 4:
            return ""
        maximum_threshold_gap, deficient_question_count, edit_visual_quality_mean, preserve_quality_mean = rating
        e_text = "Not applicable" if edit_visual_quality_mean is None else f"{edit_visual_quality_mean:.3f}"
        p_text = "Not applicable" if preserve_quality_mean is None else f"{preserve_quality_mean:.3f}"
        return (f'<div class="section"><h2>Data-selection D/N/E/P rating</h2>'
                f'<p>D (maximum threshold gap): {maximum_threshold_gap:.3f} · '
                f'N (deficient questions): {deficient_question_count} · '
                f'E mean: {e_text} · P mean: {p_text}</p></div>')
    # Historical reports may still contain the old dictionary representation.
    if not isinstance(rating, dict):
        return ""
    cards = []
    for layer, label in (("Q", "Hard gate: all questions"), ("C", "Correctness")):
        qualified = rating[layer]
        status = "pass" if qualified else "fail"
        verdict = "✅ PASS" if qualified else "❌ FAIL"
        cards.append(f'<div class="qcep-card {status}"><div class="qcep-layer">{layer}</div><div class="qcep-status">{verdict}</div><div>{label} &gt;= {data[f"{layer}_threshold"]}</div></div>')
    for layer, label in (("E", "Edit Quality"), ("P", "Preserve Quality")):
        value = rating[layer]
        display = "Not applicable" if value is None else f"Score: {value:.3f}"
        cards.append(f'<div class="qcep-card"><div class="qcep-layer">{layer}</div><div class="qcep-status">{display}</div><div>{label}</div></div>')
    return '<div class="section"><h2>Historical Q-C-E-P Layer Results</h2><div class="qcep-grid">' + ''.join(cards) + '</div></div>'


def _render_question(question: dict, image_paths: dict[str, str], Q_threshold: float | None) -> str:
    score = question["quality_score"]
    score_class = ('high' if score >= 7 else 'medium' if score >= 5 else 'low') if Q_threshold is not None else ''
    verdict_class = ('pass' if score >= Q_threshold else 'fail') if Q_threshold is not None else ''
    badges = ''.join(
        f'<span class="badge {layer}">{label}</span>'
        for field, layer, label in (
            ("correctness", "C", "C"),
            ("edit_visual_quality", "E", "E"),
            ("preserve_quality", "P", "P"),
        )
        if question["cep_usage"][field]
    )
    return f'''<div class="question-item {verdict_class}">
        <div class="question-header">
            <div><div>{question['question_index']} · {escape(question['question_subject'])}</div><div class="question-title">{escape(question['description'])}</div>{badges}</div>
            <div class="question-score {score_class}">{score:.1f}/10</div>
        </div>
        {render_question_locations(question, image_paths)}
        <p><strong>Visual Observation:</strong> {escape(question['visual_observation'])}</p>
        <p><strong>Reasoning:</strong> {escape(question['reasoning'])}</p>
        <p><strong>Confidence:</strong> {escape(question['confidence'])}</p>
    </div>'''


def _render_question_review(review: dict) -> str:
    if "passed" in review:
        status = "REUSED" if review["passed"] is None else ("PASSED" if review["passed"] else "NOT PASSED")
        return f'<div class="section"><h2>Question Review: {status}</h2><p>{escape(review.get("reason", ""))}</p></div>'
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
    has_rating = data.get("rating") is not None and not data.get("error")
    data_selection = data.get("rating_type") == "data_selection_dnep"
    qualified = (data["rating"]["Q"] and data["rating"]["C"]
                 if has_rating and data_selection else None)
    verdict = ("pass" if qualified else "fail") if has_scores else "unavailable"
    final_verdict = ""
    if has_rating and data_selection:
        final_verdict = f'''<div class="final-verdict {verdict}">
            <h2>{'✅ QUALIFIED' if qualified else '❌ NOT QUALIFIED'}</h2>
            <p>{'This candidate passes Q and C layers.' if qualified else 'This candidate failed Q or C layer.'}</p>
        </div>'''
    if data.get("error"):
        final_verdict = f'<div class="section"><h2>运行失败 / RUNTIME ERROR</h2><pre>{escape(json.dumps(data["error"], ensure_ascii=False))}</pre></div>'
    answer_review = ""
    if "passed" in data:
        answer_review = f'''<div class="section"><h2>答案审查：{'通过' if data['passed'] else '未通过'}</h2>
            <p>此状态表示答案审查是否通过，不代表图片编辑是否合格。</p>
            <p style="white-space:pre-wrap">{escape(data.get('reason', ''))}</p></div>'''
    questions = ''.join(
        _render_question(question, data["image_paths"], data.get("Q_threshold"))
        for question in data["results"]
    )
    annotation = _render_annotation_form(uid, verdict) if annotate and has_rating and data_selection else ''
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
    {_render_rating(data) if has_rating else ""}
    {answer_review}
    {question_review}
    <div class="section"><h2>Atomic Question Details</h2>{questions}</div>
    {final_verdict}
    {annotation}
    <div class="timestamp">Generated on {datetime.now():%Y-%m-%d %H:%M:%S}</div>
</div></body></html>'''
    Path(output_path).write_text(html, encoding="utf-8")


def main(argv=None, *, annotate: bool = False) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Saved sample or standalone answer result JSON')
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
