#!/usr/bin/env bash
# Usage: bash harness/run_experiment.sh <experiment_dir> <run_id> [--all]
# Imports the experiment (idempotent; needs BLACK_SRC unless upstream/black exists), then runs it through
# run_selected.sh --source: its test list, or with --all the whole suite on the modified source.
set -euo pipefail
cd "$(dirname "$0")/.."
USAGE="usage: bash harness/run_experiment.sh <experiment_dir> <run_id> [--all]"
EXP="${1:?$USAGE}"; RUN_ID="${2:?$USAGE}"; SCOPE_ARG="${3:-}"
[ $# -le 3 ] || { echo "$USAGE" >&2; exit 64; }
case "$SCOPE_ARG" in ""|--all) ;; *) echo "$USAGE" >&2; exit 64 ;; esac
PY=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import sys" >/dev/null 2>&1; then PY=$(command -v "$p"); break; fi
done
[ -n "$PY" ] || { echo "python not found" >&2; exit 64; }
[ -f "$EXP/metadata.json" ] || { echo "no metadata.json in $EXP" >&2; exit 83; }
LISTNAME=$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1]))["test_list"])' "$EXP/metadata.json") \
  || { echo "cannot read test_list from metadata.json" >&2; exit 83; }
bash harness/import_experiment.sh "$EXP"
if [ "$SCOPE_ARG" = "--all" ]; then
  exec bash harness/run_selected.sh "$RUN_ID" --all --source "$EXP"
fi
exec bash harness/run_selected.sh "$RUN_ID" "$EXP/$LISTNAME" --source "$EXP"