#!/usr/bin/env bash
# The one list of checks every workflow and the README run before data or a
# release leaves the repository. It used to be copied by hand into fetch.yml,
# publish.yml, validate.yml and the README, and the copies drifted: publish.yml
# had lost the `node --check` calls for three scripts.
#
#   scripts/ci_check.sh            unit tests, data validation, JS contracts
#   scripts/ci_check.sh --no-data  skip validate_data.py (publish re-validates
#                                  inside build_release.py)
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
if [[ "${GITHUB_ACTIONS:-}" == true ]]; then
  trap 'echo "::error::ci_check failed at line $LINENO (file ${test:-none})"' ERR
  exec 2> >(tee /dev/stderr | grep -E '^(FAIL:|ERROR:|AssertionError|ValueError|TypeError|RuntimeError|Error:|  File .*line [0-9]+|  at |    at |- )' | tail -18 | cut -c1-200 | sed 's/%/%25/g;s/\r//g;s/^/::error::/')
fi

"$PYTHON" -m unittest discover -s tests ${CI_VERBOSE:+-v}
if [ "${1:-}" != "--no-data" ]; then
  "$PYTHON" scripts/validate_data.py
fi
# Globs, so a new script or contract test is checked without editing this.
for script in assets/*.js private_app/*.js; do
  node --check "$script"
done
for test in tests/test_*_browser.mjs tests/test_metrics_dashboard.mjs; do
  node "$test"
done
