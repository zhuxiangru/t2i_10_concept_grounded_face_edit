#!/usr/bin/env bash
set -Eeuo pipefail

# Shared settings for all workers/locations. Keep these identical across shards.
WORKERS=8
GEN_MODEL="gpt-6.2-sol-tiantoken"
REVIEW_MODEL="gpt-6.2-sol-tiantoken"
MAX_ANSWER_REVISIONS=3

if [[ $# -ne 4 || ! "$3" =~ ^[0-9]+$ || ! "$4" =~ ^[0-9]+$ ]]; then
    echo "Usage: bash $0 MODE SUBSET SHARD_INDEX SHARD_COUNT" >&2
    exit 2
fi
MODE="$1"
SUBSET="$2"
SHARD_INDEX="$3"
SHARD_COUNT="$4"
if (( SHARD_COUNT < 1 || SHARD_INDEX < 0 || SHARD_INDEX >= SHARD_COUNT )); then
    echo "Require SHARD_COUNT >= 1 and 0 <= SHARD_INDEX < SHARD_COUNT" >&2
    exit 2
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
runner="${script_dir}/recheck_candidates.py"
log_dir="${script_dir}/../outputs/manual/gpt6sol_recheck_20261201/${MODE}/${SUBSET}/logs"
mkdir -p "${log_dir}"
shard_name="shard_$(printf '%04d' "${SHARD_INDEX}")_of_$(printf '%04d' "${SHARD_COUNT}")"
log_file="${log_dir}/${shard_name}.log"

echo "Scoring ${MODE}/${SUBSET}, ${shard_name}, workers=${WORKERS}"
echo "Models: gen=${GEN_MODEL}, review=${REVIEW_MODEL}, max_answer_revisions=${MAX_ANSWER_REVISIONS}"
echo "Log: ${log_file}"
python3 "${runner}" score "${MODE}" "${SUBSET}" "${SHARD_INDEX}" "${SHARD_COUNT}" \
    --workers "${WORKERS}" --max-answer-revisions "${MAX_ANSWER_REVISIONS}" \
    --gen-model "${GEN_MODEL}" --review-model "${REVIEW_MODEL}" --resume \
    2>&1 | tee "${log_file}"
echo "${shard_name} completed"
