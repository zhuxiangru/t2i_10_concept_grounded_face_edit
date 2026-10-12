# Scripts Directory

Executable command-line tools for Rubric Learning V9.

## 🎯 V9 Core Scripts (Root Level)

These are the main scripts for V9 workflow:

### validate_on_test_set.py
Validate V9 judgment system on test cases.

```bash
# Run on first 10 cases
python scripts/validate_on_test_set.py --limit 10

# Run on specific case indices
python scripts/validate_on_test_set.py --indices 0,5,10

# Save results to file
python scripts/validate_on_test_set.py --output results.json
```

### generate_report.py
Generate HTML visualization report for a single case.

```bash
# Generate report for case index 0
python scripts/generate_report.py --case_index 0 --output report.html

# Generate report with embedded images
python scripts/generate_report.py --case_index 0 --embed_images
```

## 📁 Subdirectories

### annotation/
Scripts for building annotation interfaces and processing annotation results.

- **analyze_pairwise_labels.py** - Convert pairwise annotations to preference labels
- **build_atomic_check_annotation.py** - Build annotation aid for atomic checks
- **build_pairwise_annotation.py** - Generate pairwise comparison HTML page
- **pairwise_annotation_server.py** - Serve annotation page with local images

```bash
# Example: Build pairwise annotation page
python scripts/annotation/build_pairwise_annotation.py --cases data.jsonl --output annotation.html

# Example: Serve annotation interface
python scripts/annotation/pairwise_annotation_server.py --port 8080
```

### validation/
Scripts for validating candidate groups and manifests before running expensive LLM judgments.

- **batch_validate_one_group.py** - Validate a single candidate group
- **build_candidate_manifest.py** - Build candidate-group manifests from labeled data
- **validate_candidate_groups.py** - Validate manifests before LLM processing

```bash
# Example: Validate candidate manifest
python scripts/validation/validate_candidate_groups.py --manifest candidates.jsonl

# Example: Build manifest from labeled data
python scripts/validation/build_candidate_manifest.py --input hc_labeled.jsonl --output manifest.jsonl
```

## 🔧 Usage Guidelines

1. **Run from project root**: Always execute scripts from `rubric_learning_v9/` directory
2. **Check help**: All scripts support `--help` flag
3. **Input paths**: Use absolute paths or paths relative to project root
4. **Output files**: Scripts create output files in current directory unless specified

## 📝 Adding New Scripts

When adding a new script:

1. Choose the right category:
   - Root level: Only for V9 core workflow scripts
   - `annotation/`: Annotation-related tools
   - `validation/`: Validation and manifest tools
   - `deprecated_legacy/`: Old/unused scripts

2. Follow the template:
```python
#!/usr/bin/env python3
"""
Brief description of what this script does.
"""
import argparse
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Script description")
    parser.add_argument("--input", required=True, help="Input file path")
    parser.add_argument("--output", default="output.json", help="Output file path")
    args = parser.parse_args()
    
    # Implementation here
    pass

if __name__ == "__main__":
    main()
```

3. Add documentation to this README
4. Add execute permission: `chmod +x scripts/your_script.py`
