#!/usr/bin/env bash
# Usage: bash harness/import_experiment.sh <experiment_dir> [--work-dir DIR] [--black-src PATH]
# Paths are relative to m2-execution/. Exit codes: see harness/experiment_import.py.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import sys" >/dev/null 2>&1; then PY=$(command -v "$p"); break; fi
done
[ -n "$PY" ] || { echo "python not found" >&2; exit 64; }
exec "$PY" harness/experiment_import.py "$@"