#!/usr/bin/env bash
# Runs INSIDE the restricted container. Usage: in_container_select.sh image|staged run|collect
# Exit 81 = Black was not imported from the expected place. Otherwise pytest's exit code.
set -uo pipefail
MODE="${1:?mode: image|staged}"; ACTION="${2:?action: run|collect}"
case "$MODE" in
  staged) cd /out/stage || exit 81; export PYTHONPATH=/out/stage/src; WANT=/out/stage/src/black/__init__.py ;;
  image)  cd /app || exit 81; WANT=/app/src/black/__init__.py ;;
  *) echo "bad mode: $MODE" >&2; exit 81 ;;
esac
GOT=$(python -c 'import black; print(black.__file__)') || { echo "cannot import black" >&2; exit 81; }
echo "black imported from: $GOT" >&2
[ "$GOT" = "$WANT" ] || { echo "wrong Black source: wanted $WANT" >&2; exit 81; }
if [ "$ACTION" = collect ]; then
  exec pytest -p no:cacheprovider --collect-only -q
fi
mapfile -t T < /out/selected_tests.txt
echo "selected test ids: ${#T[@]}" >&2
pytest -p no:cacheprovider --junitxml=/out/junit.xml -q "${T[@]}"