#!/usr/bin/env bash
set -Eeuo pipefail

# Shared settings for all workers/locations. Keep these identical across shards.
WORKERS=8
GEN_MODEL="gpt-6.2-sol-tiantoken"
REVIEW_MODEL="gpt-6.2-sol-tiantoken"
MAX_ANSWER_REVISIONS=3

if [[ $# -lt 4 || $# -gt 5 || ! "$3" =~ ^[0-9]+$ || ! "$4" =~ ^[0-9]+$ ]]; then
    echo "Usage: bash $0 MODE SUBSET SHARD_INDEX SHARD_COUNT [03]" >&2
    exit 2
fi
MODE="$1"
SUBSET="$2"
SHARD_INDEX="$3"
SHARD_COUNT="$4"
STAGE="${5:-04}"
if [[ "${STAGE}" != "03" && "${STAGE}" != "04" ]]; then
    echo "Optional stage must be 03 or 04" >&2
    exit 2
fi
COMMAND="score"
result_subdir=""
if [[ "${STAGE}" == "03" ]]; then
    COMMAND="score03"
    result_subdir="03_only/"
fi
if (( SHARD_COUNT < 1 || SHARD_INDEX < 0 || SHARD_INDEX >= SHARD_COUNT )); then
    echo "Require SHARD_COUNT >= 1 and 0 <= SHARD_INDEX < SHARD_COUNT" >&2
    exit 2
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
runner="${script_dir}/../archived/recheck_candidates.py"
log_dir="${script_dir}/../outputs/manual/gpt6sol_recheck_20261201/${result_subdir}${MODE}/${SUBSET}/logs"
mkdir -p "${log_dir}"
shard_name="shard_$(printf '%04d' "${SHARD_INDEX}")_of_$(printf '%04d' "${SHARD_COUNT}")"
log_file="${log_dir}/${shard_name}.log"

echo "Scoring stage ${STAGE} ${MODE}/${SUBSET}, ${shard_name}, workers=${WORKERS}"
echo "Models: gen=${GEN_MODEL}, review=${REVIEW_MODEL}, max_answer_revisions=${MAX_ANSWER_REVISIONS}"
echo "Log: ${log_file}"
echo "---- $(date -u '+%Y-%m-%d %H:%M:%S UTC') start ${shard_name} ----" >>"${log_file}"
python3 "${runner}" "${COMMAND}" "${MODE}" "${SUBSET}" "${SHARD_INDEX}" "${SHARD_COUNT}" \
    --workers "${WORKERS}" --max-answer-revisions "${MAX_ANSWER_REVISIONS}" \
    --gen-model "${GEN_MODEL}" --review-model "${REVIEW_MODEL}" --resume \
    2>&1 | tee -a "${log_file}"
echo "${shard_name} completed"
