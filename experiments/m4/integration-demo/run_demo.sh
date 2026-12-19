#!/usr/bin/env bash
# M3/M4 Hybrid integration demonstration for one fix (leader review 2, point 8).
#
# Runs M3's unmodified src/hybrid_selector.py (from a pinned M3 commit) on M4's agreed JSON and
# M3's own static output for the SAME base/head pair, inside the pinned revision image for the head
# commit, then checks the results with verify_hybrid.py and executes the final selection with pytest.
#
# Usage: bash experiments/m4/integration-demo/run_demo.sh [FIX_ID] [M3_REF]
#   FIX_ID  default fix-5666
#   M3_REF  default origin/member_3 (resolved to a full SHA and recorded)
# Needs: Docker, the revision images from revision-pipeline/run_revisions.sh, a Black clone.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
M4=$(cd "$HERE/.." && pwd)
REPO=$(cd "$M4/../.." && pwd)
FIX=${1:-fix-5666}
M3_REF=${2:-origin/member_3}
WORK=${M4_WORK:-$HOME/m4-revision-work}
BLACK=${BLACK_CLONE:-$WORK/black}
OUT=$HERE/results/$FIX
mkdir -p "$OUT"
exec > >(tee "$OUT/demo.log") 2>&1
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

M3_SHA=$(git -C "$REPO" rev-parse "$M3_REF^{commit}")
read -r BASE HEAD < <(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['base_commit'], d['head_commit'])" "$M4/dynamic-selection/$FIX.json")
IMAGE="black-rev:${HEAD:0:12}"
docker image inspect "$IMAGE" >/dev/null
log "fix $FIX  base $BASE  head $HEAD"
log "M3 commit $M3_SHA ($M3_REF), image $IMAGE $(docker image inspect --format '{{.Id}}' "$IMAGE")"

# ---------------------------------------------------------------- unmodified M3 checkout
M3=$WORK/m3-$M3_SHA
rm -rf "$M3"; mkdir -p "$M3"
git -C "$REPO" archive "$M3_SHA" src experiments/m3 | tar -x -C "$M3"
rm -rf "$M3/src/__pycache__"
# M3 collects fallback tests from <M3>/black; give it the head revision's source.
mkdir -p "$M3/black"; git -C "$BLACK" archive "$HEAD" | tar -x -C "$M3/black"
sha256sum "$M3/src/hybrid_selector.py" | tee "$OUT/m3-hybrid_selector.sha256"
git -C "$REPO" show "$M3_SHA:src/hybrid_selector.py" | sha256sum | cut -d' ' -f1 > "$OUT/m3-hybrid_selector.committed.sha256"

# ---------------------------------------------------------------- inputs
python3 "$M4/export_for_hybrid.py" "$FIX" "$M3" --force | tee "$OUT/export.json"
cp "$M3/experiments/m3/evaluation/$FIX/selected_tests.json" "$M3/src/output/selected_tests.json"
mkdir -p "$OUT/inputs"
cp "$M3/src/output/m4_results.json" "$OUT/inputs/m4_results.json"
cp "$M3/src/output/m4_provenance.json" "$OUT/inputs/m4_provenance.json"
cp "$M3/src/output/selected_tests.json" "$OUT/inputs/static_selected_tests.json"
# A static output for a different pair, to show the commit check.
OTHER=$(ls "$M3/experiments/m3/evaluation" | grep -v "^$FIX$" | head -1)
cp "$M3/experiments/m3/evaluation/$OTHER/selected_tests.json" "$OUT/inputs/static_other_pair.json"
echo "$OTHER" > "$OUT/inputs/static_other_pair.fix"
# The same pair's earlier pilot output (canonical 0aa7ce69 snapshot, selection_status: partial), as committed
# at 3aeed22, to show what M3 does with a partial M4 input when its static input is missing.
git -C "$REPO" show "3aeed222eda00b755982fad37decf11226e7a301:experiments/m4/dynamic-selection/$FIX.json" > "$OUT/inputs/m4_results_partial_pilot.json"

RUN=(docker run --rm --pull=never --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges
     --network none --memory 2g --cpus 2 --read-only --tmpfs /tmp:rw,size=256m
     -v "$M3:/m3:ro" -v "$OUT:/out")

scenario() {  # scenario NAME ARM STATIC_FILE [M4_FILE]
  local name=$1 arm=$2 static=$3 m4=${4:-/m3/src/output/m4_results.json}
  mkdir -p "$OUT/$name"; chmod 1777 "$OUT/$name"
  log "scenario $name: arm $arm, static=$static"
  set +e
  "${RUN[@]}" "$IMAGE" python /m3/src/hybrid_selector.py --arm "$arm" \
    --m4-file "$m4" --static-file "$static" \
    --path-map-file /m3/src/output/path_test_map.json --output-dir "/out/$name" \
    > "$OUT/$name/hybrid.log" 2>&1
  echo $? > "$OUT/$name/exit_code"
  set -e
  log "  exit $(cat "$OUT/$name/exit_code"), $(grep -m1 'Final selected tests' "$OUT/$name/hybrid.log" || echo 'no result')"
}

scenario both-arm-C           C /m3/src/output/selected_tests.json
scenario both-arm-D           D /m3/src/output/selected_tests.json
scenario static-missing-arm-C C /m3/src/output/does-not-exist.json
scenario static-missing-arm-D D /m3/src/output/does-not-exist.json
scenario commit-mismatch-arm-C C /out/inputs/static_other_pair.json
scenario commit-mismatch-arm-D D /out/inputs/static_other_pair.json
scenario partial-m4-static-missing-arm-C C /m3/src/output/does-not-exist.json /out/inputs/m4_results_partial_pilot.json
scenario partial-m4-static-missing-arm-D D /m3/src/output/does-not-exist.json /out/inputs/m4_results_partial_pilot.json

# ---------------------------------------------------------------- execution-layer check
INVENTORY=$M4/revision-data/inventories/$HEAD.txt
python3 "$HERE/hybrid_to_pytest_ids.py" "$OUT/both-arm-C/hybrid_results.json" "$INVENTORY" \
  --out "$OUT/execution/node-ids.txt" --report "$OUT/execution/id-resolution.json"
chmod 1777 "$OUT/execution"
log "raw Hybrid IDs given to pytest as they are (first 3):"
set +e
"${RUN[@]}" -w /m3/black "$IMAGE" python -m pytest -p no:cacheprovider --collect-only -q \
  $(python3 -c "import json,sys; print(' '.join(t['test_id'] for t in json.load(open(sys.argv[1]))['selected_tests'][:3]))" "$OUT/both-arm-C/hybrid_results.json") \
  > "$OUT/execution/raw-ids-collect.log" 2>&1
echo $? > "$OUT/execution/raw-ids-collect.exit_code"
log "  exit $(cat "$OUT/execution/raw-ids-collect.exit_code"): $(tail -1 "$OUT/execution/raw-ids-collect.log")"
log "resolved pytest node IDs, executed in $IMAGE:"
"${RUN[@]}" -w /app "$IMAGE" sh -c 'xargs -a /out/execution/node-ids.txt -d "\n" python -m pytest -p no:cacheprovider -q --junitxml=/out/execution/junit.xml' \
  > "$OUT/execution/pytest.log" 2>&1
echo $? > "$OUT/execution/pytest.exit_code"
set -e
log "  exit $(cat "$OUT/execution/pytest.exit_code"): $(tail -1 "$OUT/execution/pytest.log")"

set +e
python3 "$HERE/verify_hybrid.py" "$OUT" --inventory "$INVENTORY"
status=$?
set -e
rm -rf "$M3"
log "done: $OUT/verification.json (exit $status)"
exit $status
