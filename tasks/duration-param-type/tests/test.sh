#!/bin/bash
# Grades a ClickForge task.
#
# 1. Restores the upstream test suite to the base commit, so edits made to
#    existing tests cannot influence grading.
# 2. Installs the hidden feature tests next to the upstream tests.
# 3. Runs the whole suite once and records a per-test outcome.
# 4. Computes the reward from tests/fail_to_pass.json and tests/pass_to_pass.json.
set -uo pipefail

LOG_DIR=/logs/verifier
mkdir -p "$LOG_DIR"
cd /app

git checkout -q base -- tests 2>/dev/null || true
cp /tests/feature/test_*.py /app/tests/

export PYTHONPATH="/tests${PYTHONPATH:+:$PYTHONPATH}"
export CLICKFORGE_RESULTS="$LOG_DIR/test_results.json"

python -m pytest tests \
    -p clickforge_grader \
    -p no:cacheprovider \
    --continue-on-collection-errors \
    -q -rfE 2>&1 | tee "$LOG_DIR/pytest.log" | tail -n 40

python /tests/compute_reward.py \
    --results "$CLICKFORGE_RESULTS" \
    --fail-to-pass /tests/fail_to_pass.json \
    --pass-to-pass /tests/pass_to_pass.json \
    --reward "$LOG_DIR/reward.txt" \
    --report "$LOG_DIR/grading_report.json"
