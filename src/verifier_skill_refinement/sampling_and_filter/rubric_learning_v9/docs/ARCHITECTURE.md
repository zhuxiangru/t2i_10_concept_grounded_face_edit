# Rubric Learning V9 - Architecture

This document describes the architecture of the V9 Q-H-E-P (Quality-High-priority-Elimination-Precision) judgment system.

## Overview

V9 is a layered image editing quality assessment system that evaluates edits through multiple independent quality dimensions (atomic checks) and aggregates them into four hierarchical layers for final judgment.

## Core Concepts

### 1. Atomic Checks

**Atomic checks** are independent, granular quality assessments. Each check:
- Evaluates a specific quality dimension (e.g., "face identity preserved", "lighting consistent")
- Returns a score 0-10 and confidence 0-1
- Is tagged with metadata:
  - `requirement_mode`: modify/keep/flexible (what the check expects)
  - `hep_usage`: hard_gate/edit_quality/preserve_quality (how it's used in Q-H-E-P)
  - `check_domain`: face/object/background/lighting/style/etc.

**Example atomic check:**
```python
{
    'check_id': 'face_identity_preserved',
    'requirement_mode': 'keep',
    'hep_usage': ['hard_gate', 'preserve_quality'],
    'check_domain': 'face',
    'quality_score': 8.5,
    'confidence': 0.9,
    'reasoning': 'Face features match well, slight pose difference'
}
```

### 2. Q-H-E-P Layers

The four layers form a hierarchical decision framework:

#### Q Layer (Quality Baseline)
- **Purpose**: Establish baseline quality across all dimensions
- **Logic**: All atomic checks with `quality_score >= Q_threshold` pass
- **Usage**: Broad quality filter, eliminates obviously bad edits
- **Threshold**: Default 6.0/10

#### H Layer (Hard Gates)
- **Purpose**: Critical must-pass requirements
- **Logic**: All checks tagged with `hard_gate` must score >= H_threshold
- **Usage**: One-strike elimination for critical failures (e.g., face identity loss, object disappearance)
- **Threshold**: Default 7.0/10

#### E Layer (Edit Quality)
- **Purpose**: Assess quality of modified regions
- **Logic**: Weighted average of checks tagged with `edit_quality`
- **Usage**: Measures how well the edit was executed (ROI modifications)
- **Score**: 0-10 continuous

#### P Layer (Preserve Quality)
- **Purpose**: Assess quality of unchanged regions
- **Logic**: Weighted average of checks tagged with `preserve_quality`
- **Usage**: Measures how well non-edited areas were preserved
- **Score**: 0-10 continuous

### 3. Final Verdict

```
verdict = 'pass' if (Q.qualified AND H.qualified) else 'fail'
```

E and P scores provide additional diagnostic information but don't directly determine pass/fail.

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        judge_one()                          │
│                  (Main Entry Point)                         │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                  Phase 1: Setup                             │
│  - Load images (src, tgt)                                   │
│  - Parse instruction                                        │
│  - Initialize tool registry                                 │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│            Phase 2: ROI Detection (Optional)                │
│  - Detect faces, objects, text regions                      │
│  - Classify regions (should_modify / should_preserve)       │
│  - Generate ROI masks                                       │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│         Phase 3: Visualization Tools (Optional)             │
│  - Generate 9 visualization tools:                          │
│    1. Overlay alignment                                     │
│    2. Diff heatmap                                          │
│    3. Edge comparison                                       │
│    4. Color distribution                                    │
│    5. SSIM map                                              │
│    6. Attention heatmap                                     │
│    7. Semantic segmentation                                 │
│    8. ROI focus view                                        │
│    9. Temporal consistency (if video)                       │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│          Phase 4: Atomic Check Selection                    │
│  - Based on instruction, select relevant atomic checks      │
│  - Filter by op type (edit vs generate)                    │
│  - Filter by detected ROIs                                  │
│  - Return list of 15-30 applicable checks                   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│          Phase 5: Atomic Check Execution                    │
│  - Run each check in parallel (or sequentially)             │
│  - Each check:                                              │
│    a. Reads relevant images/visualizations                  │
│    b. Calls LLM with check-specific prompt                  │
│    c. Returns quality_score (0-10) + confidence (0-1)       │
│  - Collect all results                                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│            Phase 6: Q-H-E-P Aggregation                     │
│  - Q Layer: Count checks >= Q_threshold                     │
│  - H Layer: Check hard_gate checks >= H_threshold           │
│  - E Layer: Weighted avg of edit_quality checks             │
│  - P Layer: Weighted avg of preserve_quality checks         │
│  - Compute final verdict                                    │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                  Return Result Dict                         │
│  {                                                          │
│    'atomic_checks': [...],                                  │
│    'atomic_check_results': [...],                           │
│    'aggregated': {                                          │
│      'Q': {qualified: bool, failed_checks: [...]},          │
│      'H': {qualified: bool, failed_checks: [...]},          │
│      'E': {score: float, reasoning: str},                   │
│      'P': {score: float, reasoning: str},                   │
│      'verdict': 'pass' or 'fail'                            │
│    }                                                        │
│  }                                                          │
└─────────────────────────────────────────────────────────────┘
```

## Key Components

### 1. orchestrator/judge_one.py

Main entry point that orchestrates the entire judgment flow.

**Responsibilities:**
- Input validation
- Phase coordination
- Error handling
- Result aggregation

**Key functions:**
- `judge_one()` - Main API
- `_run_phase_*()` - Individual phase runners

### 2. atomic_checks/

Registry and implementations of atomic quality checks.

**Structure:**
```
atomic_checks/
├── registry.py              # Check definitions
├── implementations/         # Check implementations
│   ├── face_checks.py
│   ├── object_checks.py
│   ├── lighting_checks.py
│   └── ...
└── selector.py              # Check selection logic
```

**Key functions:**
- `get_applicable_checks()` - Select checks for a case
- `execute_check()` - Run a single check
- `batch_execute_checks()` - Run multiple checks in parallel

### 3. tools/

Visualization and detection tools.

**Visualization tools** (`tools/visualization/`):
- Generate diagnostic images for LLM analysis
- Each tool produces one or more output images
- Tools are conditionally enabled based on `use_enhanced_tools` flag

**ROI detection** (`tools/roi_detection/`):
- Detect regions of interest (faces, objects, text)
- Classify regions as should_modify or should_preserve
- Generate segmentation masks

**LLM client** (`tools/llm_client/`):
- Unified interface for calling various LLM engines
- Handles retries, rate limiting, error handling
- Supports multiple engines (GPT, Claude, etc.)

### 4. orchestrator/hep_aggregator.py

Aggregation logic for Q-H-E-P layers.

**Key functions:**
- `aggregate_hep()` - Main aggregation function
- `_compute_Q_layer()` - Q layer logic
- `_compute_H_layer()` - H layer logic
- `_compute_E_layer()` - E layer logic
- `_compute_P_layer()` - P layer logic

**Aggregation algorithm:**
```python
def aggregate_hep(atomic_check_results, Q_threshold, H_threshold):
    # Q Layer: baseline quality
    Q_failed = [c for c in atomic_check_results 
                if c['quality_score'] < Q_threshold]
    Q_qualified = len(Q_failed) == 0
    
    # H Layer: hard gates
    H_checks = [c for c in atomic_check_results 
                if 'hard_gate' in c.get('hep_usage', [])]
    H_failed = [c for c in H_checks 
                if c['quality_score'] < H_threshold]
    H_qualified = len(H_failed) == 0
    
    # E Layer: edit quality
    E_checks = [c for c in atomic_check_results 
                if 'edit_quality' in c.get('hep_usage', [])]
    E_score = weighted_average([c['quality_score'] for c in E_checks],
                               weights=[c['confidence'] for c in E_checks])
    
    # P Layer: preserve quality
    P_checks = [c for c in atomic_check_results 
                if 'preserve_quality' in c.get('hep_usage', [])]
    P_score = weighted_average([c['quality_score'] for c in P_checks],
                               weights=[c['confidence'] for c in P_checks])
    
    # Verdict
    verdict = 'pass' if (Q_qualified and H_qualified) else 'fail'
    
    return {'Q': {...}, 'H': {...}, 'E': {...}, 'P': {...}, 'verdict': verdict}
```

## Data Flow

### Input
```python
{
    'uid': 'case_001',
    'op': 'edit',
    'instruction': 'Make the person smile',
    'src_path': '/path/to/source.jpg',
    'tgt_path': '/path/to/target.jpg',
    'Q_threshold': 6.0,
    'H_threshold': 7.0
}
```

### Internal State (after Phase 4)
```python
{
    'src_image': np.ndarray,
    'tgt_image': np.ndarray,
    'rois': [
        {'type': 'face', 'bbox': [...], 'should_modify': True},
        {'type': 'background', 'bbox': [...], 'should_preserve': True}
    ],
    'visualizations': {
        'overlay': '/tmp/overlay.png',
        'diff_heatmap': '/tmp/diff.png',
        ...
    },
    'selected_checks': [
        {'check_id': 'face_expression_match', ...},
        {'check_id': 'face_identity_preserved', ...},
        ...
    ]
}
```

### Output
```python
{
    'atomic_checks': [...],  # 20-30 check definitions
    'atomic_check_results': [
        {
            'check_id': 'face_identity_preserved',
            'quality_score': 8.5,
            'confidence': 0.9,
            'reasoning': '...',
            'requirement_mode': 'keep',
            'hep_usage': ['hard_gate', 'preserve_quality']
        },
        ...
    ],
    'aggregated': {
        'Q': {'qualified': True, 'failed_checks': []},
        'H': {'qualified': True, 'failed_checks': []},
        'E': {'score': 8.2, 'reasoning': '...'},
        'P': {'score': 9.1, 'reasoning': '...'},
        'verdict': 'pass'
    }
}
```

## Extension Points

### Adding a New Atomic Check

1. Define check in `src/atomic_checks/registry.py`:
```python
ATOMIC_CHECKS = [
    ...,
    {
        'check_id': 'my_new_check',
        'check_name': 'My New Quality Check',
        'requirement_mode': 'modify',
        'hep_usage': ['edit_quality'],
        'check_domain': 'custom',
        'applicable_ops': ['edit'],
        'requires_roi': False
    }
]
```

2. Implement in `src/atomic_checks/implementations/my_checks.py`:
```python
def execute_my_new_check(src_path, tgt_path, instruction, llm_client):
    # Your check logic
    quality_score = ...
    confidence = ...
    reasoning = ...
    
    return {
        'quality_score': quality_score,
        'confidence': confidence,
        'reasoning': reasoning
    }
```

3. Register in `src/atomic_checks/selector.py`

### Adding a New Visualization Tool

1. Implement in `src/tools/visualization/my_tool.py`:
```python
def generate_my_visualization(src_image, tgt_image, output_path):
    # Generate visualization
    result_image = ...
    cv2.imwrite(output_path, result_image)
    return output_path
```

2. Register in `src/tools/visualization/registry.py`

3. Update `src/orchestrator/phases/visualization_phase.py` to call it

### Adding a New LLM Engine

1. Implement client in `src/tools/llm_client/engines/my_engine.py`:
```python
class MyEngineLLMClient:
    def call(self, messages, **kwargs):
        # Call your LLM API
        response = ...
        return response
```

2. Register in `src/tools/llm_client/factory.py`

## Design Principles

1. **Modularity**: Each atomic check is independent
2. **Extensibility**: Easy to add new checks, tools, or engines
3. **Transparency**: Every decision is traceable through reasoning chains
4. **Robustness**: Graceful degradation when tools fail
5. **Performance**: Parallel execution where possible
6. **Consistency**: Multi-run averaging reduces variance

## Performance Considerations

- **Parallel execution**: Atomic checks run concurrently
- **Caching**: Visualization tools cache results
- **Lazy loading**: ROI detection only when needed
- **Batch processing**: Multiple cases processed together
- **Resource limits**: Configurable concurrency limits

## Testing Strategy

- **Unit tests**: Test individual atomic checks
- **Integration tests**: Test judge_one end-to-end
- **Fixture-based**: Use golden test cases
- **Regression tests**: Ensure consistency across versions
- **Performance tests**: Monitor latency and throughput

## Future Enhancements

- [ ] Video editing support (temporal consistency)
- [ ] Multi-image batch judgment
- [ ] Active learning for check selection
- [ ] Automatic threshold tuning
- [ ] Explainable AI visualizations
- [ ] Real-time judgment streaming
