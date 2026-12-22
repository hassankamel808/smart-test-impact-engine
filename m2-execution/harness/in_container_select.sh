#!/usr/bin/env bash
# Runs INSIDE the restricted container. Usage: in_container_select.sh image|staged run|all|collect|versions
#   run = the node IDs in /out/selected_tests.txt; all = the whole suite (same command as run_suite.sh).
# Exit 81 = Black was not imported from the expected place. Otherwise pytest's exit code.
set -uo pipefail
MODE="${1:?mode: image|staged}"; ACTION="${2:?action: run|all|collect|versions}"
if [ "$ACTION" = versions ]; then
  exec python -c 'import sys, pytest; print(sys.version.split()[0]); print(pytest.__version__)'
fi
case "$MODE" in
  staged) cd /out/stage || exit 81; export PYTHONPATH=/out/stage/src; WANT=/out/stage/src/black/__init__.py ;;
  image)  cd /app || exit 81; WANT=/app/src/black/__init__.py ;;
  *) echo "bad mode: $MODE" >&2; exit 81 ;;
esac
GOT=$(python -c 'import black; print(black.__file__)') || { echo "cannot import black" >&2; exit 81; }
echo "black imported from: $GOT" >&2
[ "$GOT" = "$WANT" ] || { echo "wrong Black source: wanted $WANT" >&2; exit 81; }
case "$ACTION" in
  collect) exec pytest -p no:cacheprovider --collect-only -q ;;
  all)     exec pytest -p no:cacheprovider --junitxml=/out/junit.xml -q ;;
  run)
    mapfile -t T < /out/selected_tests.txt
    echo "selected test ids: ${#T[@]}" >&2
    pytest -p no:cacheprovider --junitxml=/out/junit.xml -q "${T[@]}" ;;
  *) echo "bad action: $ACTION" >&2; exit 81 ;;
esac