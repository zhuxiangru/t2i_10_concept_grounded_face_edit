# Rubric Learning V9 - Q-H-E-P Layered Selection Framework

A comprehensive judgment system for image editing quality assessment based on the Q-H-E-P (Quality-High-priority-Elimination-Precision) layered selection framework.

## Overview

V9 implements a sophisticated multi-layered approach to evaluate image editing quality:

- **Q Layer (Quality)**: Baseline quality checks across all atomic dimensions
- **H Layer (High-priority)**: Critical quality gates that must pass
- **E Layer (Elimination)**: Edit quality assessment for modified regions
- **P Layer (Precision)**: Preservation quality for unchanged regions

## Quick Start

### As a Library

```python
from rubric_learning_v9 import judge_one

result = judge_one(
    uid="case_001",
    op="edit",
    instruction="Make the person smile",
    src_path="/path/to/source.jpg",
    tgt_path="/path/to/target.jpg",
    Q_threshold=6.0,
    H_threshold=7.0
)

# Access results
print(f"Verdict: {result['aggregated']['verdict']}")
print(f"Q Layer: {result['aggregated']['Q']}")
print(f"H Layer: {result['aggregated']['H']}")
print(f"E Score: {result['aggregated']['E']['score']}")
print(f"P Score: {result['aggregated']['P']['score']}")
```

### Command Line Scripts

```bash
# Validate on test set
python scripts/validate_on_test_set.py --limit 10

# Generate HTML report for a specific case
python scripts/generate_report.py --case_index 0 --output report.html
```

## Directory Structure

```
rubric_learning_v9/
├── README.md                   # This file
├── ARCHITECTURE.md            # Detailed architecture documentation
├── src/                       # Core library code
│   ├── __init__.py           # Main API export (judge_one)
│   ├── orchestrator/         # Judgment orchestration
│   │   ├── judge_one.py      # Main entry point
│   │   ├── phases/           # Judgment phases
│   │   └── hep_aggregator.py # Q-H-E-P aggregation logic
│   ├── atomic_checks/        # Individual quality checks
│   ├── tools/                # Visualization and detection tools
│   │   ├── visualization/    # 9 visualization tools
│   │   ├── roi_detection/    # ROI detection
│   │   └── llm_client/       # LLM integration
│   ├── data/                 # Data loading utilities
│   │   └── loaders.py        # Test case loaders
│   ├── utils/                # Common utilities
│   │   └── image_utils.py    # Image processing
│   └── validators/           # Validation logic
├── scripts/                  # Executable scripts
│   ├── README.md            # Scripts documentation
│   ├── validate_on_test_set.py  # Batch validation
│   └── generate_report.py   # HTML report generator
├── tests/                    # Test files
│   ├── unit/                # Unit tests
│   ├── integration/         # Integration tests
│   └── fixtures/            # Test fixtures
├── docs/                     # Documentation
│   ├── INDEX.md             # Documentation index
│   └── ...                  # Detailed design docs
└── data/                     # Test data (optional)
```

## Key Features

### 1. Atomic Quality Checks
- Over 20 granular quality dimensions
- Each check returns 0-10 score + confidence
- Categorized by requirement mode (modify/keep/flexible)
- Tagged with HEP usage (hard_gate/edit_quality/preserve_quality)

### 2. Nine Visualization Tools
- Overlay alignment
- Diff heatmap
- Edge comparison
- Color distribution
- Structural similarity
- Attention heatmap
- Semantic segmentation
- ROI focus
- Temporal consistency (for videos)

### 3. Intelligent ROI Detection
- Face detection with landmarks
- Salient object detection
- Text region detection
- Background/foreground separation

### 4. Multi-Run Averaging
- Run judgment multiple times per case
- Average quality scores for stability
- Reduce LLM variance

## Core API

### judge_one()

The main entry point for judging a single editing case.

**Parameters:**
- `uid` (str): Unique identifier for this case
- `op` (str): Operation type ('edit', 'generate', etc.)
- `instruction` (str): Editing instruction/prompt
- `src_path` (str): Path to source image
- `tgt_path` (str): Path to target/edited image
- `Q_threshold` (float): Quality threshold for Q layer (default: 6.0)
- `H_threshold` (float): Quality threshold for H layer (default: 7.0)
- `detector_engine` (str): LLM for detection (default: 'gpt-5.6-luna')
- `classifier_engine` (str): LLM for classification (default: 'gpt-5.6-luna')
- `judge_engine` (str): LLM for judging (default: 'gpt-5.6-luna')
- `use_enhanced_tools` (bool): Enable all 9 visualization tools (default: True)
- `use_roi_refinement` (bool): Enable ROI detection (default: True)
- `verbose` (bool): Print detailed logs (default: False)

**Returns:**
Dictionary with:
- `atomic_checks`: List of all checks performed
- `atomic_check_results`: Results for each check
- `aggregated`: Q-H-E-P layer results
  - `Q`: Quality layer (qualified: bool, failed_checks: list)
  - `H`: High-priority layer (qualified: bool, failed_checks: list)
  - `E`: Edit quality (score: float, reasoning: str)
  - `P`: Preserve quality (score: float, reasoning: str)
  - `verdict`: Overall pass/fail decision

## Documentation

- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** - System architecture and Q-H-E-P design
- **[docs/INDEX.md](docs/INDEX.md)** - Complete documentation index
- **[docs/QHEP_LAYERED_SELECTION_*.md](docs/theoretical/)** - Q-H-E-P algorithm details
- **[docs/VISUALIZATION_TOOLS_USAGE_GUIDE.md](docs/guides/)** - Visualization tool guide
- **[docs/REFACTORING_SUMMARY.md](docs/REFACTORING_SUMMARY.md)** - V9 refactoring details

## Requirements

- Python 3.8+
- See `requirements.txt` for dependencies
- LLM API access (set environment variable for API key)

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Set up LLM API key
export YOUR_LLM_API_KEY="your-key-here"
```

## Testing

```bash
# Run all tests
pytest tests/

# Run specific test suite
pytest tests/unit/
pytest tests/integration/

# Run with coverage
pytest --cov=src tests/
```

## Examples

### Example 1: Basic Judgment

```python
from rubric_learning_v9 import judge_one

result = judge_one(
    uid="example_001",
    op="edit",
    instruction="Add sunglasses to the person",
    src_path="images/person.jpg",
    tgt_path="images/person_with_sunglasses.jpg"
)

if result['aggregated']['verdict'] == 'pass':
    print("✅ Edit passed quality checks")
else:
    print("❌ Edit failed quality checks")
    print(f"Failed Q checks: {result['aggregated']['Q']['failed_checks']}")
    print(f"Failed H checks: {result['aggregated']['H']['failed_checks']}")
```

### Example 2: Batch Validation

```python
from rubric_learning_v9.data.loaders import load_test_cases
from rubric_learning_v9 import judge_one

cases = load_test_cases()
results = []

for case in cases[:10]:  # First 10 cases
    result = judge_one(
        uid=case['uid'],
        op=case['op'],
        instruction=case['instruction'],
        src_path=case['src_path'],
        tgt_path=case['tgt_path']
    )
    results.append(result)

# Analyze
pass_rate = sum(1 for r in results if r['aggregated']['verdict'] == 'pass') / len(results)
print(f"Pass rate: {pass_rate:.1%}")
```

### Example 3: Generate HTML Report

```python
from rubric_learning_v9.reporting.html_generator import generate_report
from rubric_learning_v9.data.loaders import load_single_case
from rubric_learning_v9 import judge_one

# Load case
case = load_single_case(case_index=0)

# Run judgment
result = judge_one(
    uid=case['uid'],
    op=case['op'],
    instruction=case['instruction'],
    src_path=case['src_path'],
    tgt_path=case['tgt_path']
)

# Generate report
html = generate_report(case, result)
with open('report.html', 'w') as f:
    f.write(html)
```

## Version History

- **V9** (Current): Q-H-E-P layered selection framework
- **V8**: Enhanced atomic checks with confidence scores
- **V7**: ROI-aware judgment with visualization tools
- **V6**: Multi-modal LLM integration
- **V5**: Initial atomic check framework

## Contributing

When adding new atomic checks:

1. Add check definition to `src/atomic_checks/registry.py`
2. Implement check logic in `src/atomic_checks/implementations/`
3. Add tests in `tests/unit/test_atomic_checks.py`
4. Update documentation in `docs/`

## License

[Your license here]

## Contact

[Your contact information here]
