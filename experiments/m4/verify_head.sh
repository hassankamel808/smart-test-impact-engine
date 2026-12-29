#!/usr/bin/env bash
# Evidence run for one exact commit: selector tests, snapshot contract tests, selection
# validator, checksums and regeneration. Writes one log per check plus summary.csv.
#
# Usage: bash verify_head.sh CLEAN_REPOSITORY_CLONE BLACK_CLONE NEW_OUTPUT_DIRECTORY
# Exits 0 only if every check exits 0. The clone must be clean; regeneration rewrites
# dynamic-selection/ in it and then requires that git diff is empty.
set -uo pipefail
repo=$(cd "${1:?repository clone}" && pwd); black=$(cd "${2:?Black clone}" && pwd)
mkdir "${3:?new output directory}" || exit 73
out=$(cd "$3" && pwd); m4=$repo/experiments/m4
[[ -z "$(git -C "$repo" status --porcelain)" ]] || { echo "clone is not clean" >&2; exit 76; }

{ echo "commit: $(git -C "$repo" rev-parse HEAD)"
  echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host: $(uname -srm)"
  echo "python: $(python3 -V 2>&1), jsonschema $(python3 -c 'import importlib.metadata as m; print(m.version("jsonschema"))')"
  echo "git: $(git --version)"
} | tee "$out/environment.txt"
echo "check,command,exit_code" > "$out/summary.csv"

failed=0
check() {  # check NAME DIRECTORY COMMAND
  (cd "$2" && bash -c "$3") > "$out/$1.log" 2>&1
  local status=$?
  echo "exit code: $status" >> "$out/$1.log"
  echo "$1,\"$3\",$status" >> "$out/summary.csv"
  echo "$1: exit $status"
  [[ $status == 0 ]] || failed=1
}
check selector-tests "$m4" "python3 -m unittest discover -s dynamic-selection-tests -v"
check pair-pipeline-tests "$m4" "BLACK_CLONE='$black' python3 -m unittest discover -s revision-pipeline/tests -v"
check snapshot-contract-tests "$m4" "python3 -m unittest discover -s snapshot-contract-tests -v"
check selection-validator "$m4" "python3 validate_dynamic_selection.py"
check revision-data-checksums "$m4/revision-data" "sha256sum -c SHA256SUMS"
check testmon-repeat-checksums "$m4/testmon-repeats" "sha256sum -c SHA256SUMS"
check regenerate-selections "$m4" "python3 dynamic_selection.py '$black' --revision-data revision-data && git diff --exit-code --stat ."
check validator-after-regeneration "$m4" "python3 validate_dynamic_selection.py"
exit $failed
