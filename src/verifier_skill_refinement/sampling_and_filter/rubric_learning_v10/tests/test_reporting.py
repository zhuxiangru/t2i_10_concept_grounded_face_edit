"""Both report CLIs read saved samples, embed exact image bytes and never run judging."""
import base64
import json
from pathlib import Path
import subprocess

from PIL import Image
import pytest

from annotation import generate_annotation_report
from src.reporting import generate_html_report
from src.orchestrator.auxiliary_image_generator import AuxiliaryImageGenerator
from src.orchestrator.judge_one_sample import JudgeOne
from src.orchestrator.rubric_aggregator import RubricAggregator


@pytest.fixture
def sample(tmp_path, question_infos):
    source, target = tmp_path / 'source.png', tmp_path / 'target.png'
    Image.new('RGB', (100, 80), 'gray').save(source)
    Image.new('RGB', (100, 80), 'white').save(target)
    auxiliary = AuxiliaryImageGenerator(str(source), str(target), tmp_path / 'auxiliary').generate_six_auxiliary_images()
    rows = [
        {**question,
         "quality_score": score, "status": "pass", "confidence": "certain",
         "visual_observation": "Visible evidence", "reasoning": "The requirement is met",
         "src_bbox": [[100, 200, 750, 900]], "tgt_bbox": [[100, 200, 750, 900]]}
        for question, score in zip(question_infos, (8, 7), strict=True)
    ]
    return {
        "uid": "sample", "instruction": "Change the shirt and preserve the background.",
        "Q_threshold": 6.0, "H_threshold": 7.0,
        "results": [{"results": rows, "score": {"Q": True, "H": True, "E": 0.8, "P": 0.7},
                     "image_paths": [str(source), str(target), *auxiliary]}],
        "best_tgt_path": str(target),
        "question_review": {"status": "pass", "revisions": 0, "issues": []},
    }


@pytest.fixture(params=[generate_html_report, generate_annotation_report], ids=['general', 'annotation'])
def render_report(request, tmp_path, monkeypatch, sample):
    def forbidden(*args, **kwargs):
        pytest.fail('Reports must only read saved results and images')
    monkeypatch.setattr(AuxiliaryImageGenerator, 'generate_six_auxiliary_images', forbidden)
    monkeypatch.setattr(JudgeOne, 'judge_one_sample', forbidden)
    monkeypatch.setattr(RubricAggregator, 'hep_aggregate', forbidden)

    def render(data):
        input_path, output = tmp_path / 'result.json', tmp_path / 'report.html'
        input_path.write_text(json.dumps(data))
        before = input_path.read_bytes()
        assert request.param.main(['--input', str(input_path), '--output', str(output)]) == 0
        assert input_path.read_bytes() == before
        html = output.read_text()
        assert ('id="annotationForm"' in html) == (request.param is generate_annotation_report)
        return html
    return render


def test_report_displays_scores_locations_and_exact_image_bytes(sample, render_report):
    html = render_report(sample)
    assert 'Score: 0.800' in html and 'Score: 0.700' in html
    assert 'aria-label="source localization"' in html and '<rect ' in html
    assert '<span class="badge E">E</span>' in html
    assert '<span class="badge modify">M (modify)</span>' in html
    assert 'correctness_hard_gate: true' in html and 'class="badge H"' not in html
    assert 'Question Review: PASS' in html
    assert 'Visible evidence' in html and 'The requirement is met' in html
    for path in sample['results'][0]['image_paths']:
        assert base64.b64encode(Path(path).read_bytes()).decode('ascii') in html
    assert 'Missing or invalid artifact' not in html


def test_failed_question_review_is_displayed_separately_from_candidate_score(sample, render_report):
    sample['question_review'] = {
        'status': 'fail', 'revisions': 3,
        'issues': ['question_index 1: split <tone> and texture'],
    }
    sample['results'][0]['results'][0]['hep_usage']['correctness_hard_gate'] = False
    html = render_report(sample)
    assert 'Question Review: FAIL' in html and 'Revisions: 3' in html
    assert 'split &lt;tone&gt; and texture' in html
    assert 'correctness_hard_gate: false' in html
    assert 'NOT QUALIFIED' not in html


@pytest.mark.parametrize('image_index', [0, 2], ids=['source', 'auxiliary'])
@pytest.mark.parametrize('damage', ['missing', 'corrupt'])
def test_missing_or_corrupt_images_are_reported_without_regeneration(sample, render_report, damage, image_index):
    path = Path(sample['results'][0]['image_paths'][image_index])
    if damage == 'missing':
        path.unlink()
    else:
        path.write_bytes(b'not an image')
    html = render_report(sample)
    assert 'Missing or invalid artifact' in html
    if damage == 'missing':
        assert not path.exists()
    else:
        assert path.read_bytes() == b'not an image'


@pytest.mark.parametrize('scenario', ['zero', 'no_ep'])
def test_zero_scores_and_absent_ep_remain_distinct(sample, render_report, scenario):
    image = sample['results'][0]
    if scenario == 'zero':
        image['score'] = {'Q': False, 'H': False, 'E': 0.0, 'P': 0.0}
        for row in image['results']:
            row.update(quality_score=0, status='fail')
        html = render_report(sample)
        assert 'Score: 0.000' in html and '0.0/10' in html
        assert 'NOT QUALIFIED' in html and 'Not applicable' not in html
    else:
        image['score'] = {'Q': True, 'H': True, 'E': None, 'P': None}
        for row in image['results']:
            row['hep_usage'] = {'correctness_hard_gate': True, 'edit_visual_quality': False, 'preserve_quality': False}
        html = render_report(sample)
        assert html.count('Not applicable') == 2
        assert 'NOT QUALIFIED' not in html


def test_annotation_form_saves_the_selected_verdict(sample, tmp_path):
    sample['uid'] = 'sample</script>"'
    sample['Q_threshold'] = 9
    sample['results'][0]['score']['Q'] = False
    output = tmp_path / 'annotation.html'
    generate_html_report.generate_html_report(sample, output, annotate=True)
    # Run the generated submit handler; replace only browser APIs.
    script = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
let submit, key, saved;
vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {
    document: {
        getElementById: id => id === 'annotationForm'
            ? {addEventListener: (_, handler) => {submit = handler;}}
            : {value: 'Human feedback'},
        querySelector: () => ({value: 'disagree'})
    },
    localStorage: {setItem: (k, v) => {key = k; saved = JSON.parse(v);}},
    alert: () => {}
});
submit({preventDefault() {}});
assert.equal(key, 'annotation_sample</script>"::0');
assert.equal(saved.group_id, 'sample</script>"::0');
assert.equal(saved.v10_verdict, 'fail');
assert.equal(saved.annotator_agreement, 'disagree');
assert.equal(saved.annotator_feedback, 'Human feedback');
assert.ok(saved.timestamp);
'''
    result = subprocess.run(['node', '-e', script, str(output)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
