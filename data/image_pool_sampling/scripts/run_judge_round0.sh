#!/usr/bin/env bash
# encoding=utf-8
#
# Run judger over all 12 ops, round-aware.
#   reads:  outputs/<op>/attempts/generator/gpt-image-2/round0/png/<uid>.png
#   reads:  data/b2_<op>.jsonl  or  data/b3_<op>.jsonl  (for src_path/instruction)
#   writes: outputs/<op>/attempts/judger/gpt-5.4/round0/judge.jsonl
#
# For each op we:
#   1. assemble a temp input jsonl from data/<bx>_<op>.jsonl + b1 random_0_10.jsonl
#      with src_path made absolute
#   2. call judge_targets.py with --tgt_dir pointing to round0/png

set -euo pipefail
cd "$(dirname "$0")/.."
MODULE_ROOT="$(pwd)"

# 本目录是 <项目根>/data/image_pool_sampling/，上跳两级到项目根
PROJECT_ROOT="$(cd ../.. && pwd)"
BASE_URL="https://api.vectorengine.cn/v1"
# key 不写进文件：从环境变量取
API_KEY="${GPT_54_API_KEY:-${OPENAI_API_KEY:-}}"
MODEL="gpt-5.4"
ROUND="round0"
CONCURRENCY=3

if [[ -z "$API_KEY" ]]; then
    echo "没有 API key：设 GPT_54_API_KEY 或 OPENAI_API_KEY" >&2
    exit 1
fi

OPS=(
    age_gender body_edit face_edit
    accessory_edit clothing_edit hair_edit identity_swap
    multi_person_edit other_human pose_action
    stylize_preserve_id stylize_symbolic
)

is_b2() {
    case "$1" in
        age_gender|body_edit|face_edit) return 0 ;;
        *) return 1 ;;
    esac
}

TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT

for op in "${OPS[@]}"; do
    if is_b2 "$op"; then
        bx="data/b2_${op}.jsonl"
    else
        bx="data/b3_${op}.jsonl"
    fi

    smoke="outputs/${op}/random_0_10.jsonl"
    tgt_dir="outputs/${op}/attempts/generator/gpt-image-2/${ROUND}/png"
    out_dir="outputs/${op}/attempts/judger/${MODEL}/${ROUND}"
    out_path="${out_dir}/judge.jsonl"
    mkdir -p "$out_dir"

    abs_input="${TMPDIR}/${op}_input.jsonl"

    # Merge b1 smoke + b2/b3, dedup by uid, rewrite src_path to absolute
    python3 - "$bx" "$smoke" "$PROJECT_ROOT" "$abs_input" <<'EOF'
import json, sys, os
bx, smoke, root, dst = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
seen = set()
with open(dst, 'w', encoding='utf-8') as fout:
    for src in (smoke, bx):
        if not os.path.isfile(src):
            continue
        with open(src, encoding='utf-8') as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                uid = r.get('uid')
                if not uid or uid in seen:
                    continue
                seen.add(uid)
                sp = r.get('src_path')
                if sp and not sp.startswith('/'):
                    r['src_path'] = os.path.join(root, sp)
                fout.write(json.dumps(r, ensure_ascii=False) + '\n')
EOF

    n_input=$(wc -l < "$abs_input")
    n_png=$(ls "$tgt_dir"/*.png 2>/dev/null | wc -l)
    echo "=== $op === input=$n_input png=$n_png -> $out_path"

    cd "$MODULE_ROOT"
    python3 -m src.judge_targets \
        --input    "$abs_input" \
        --tgt_dir  "$tgt_dir" \
        --output   "$out_path" \
        --base_url "$BASE_URL" \
        --api_key  "$API_KEY" \
        --model    "$MODEL" \
        --concurrency "$CONCURRENCY"
done
