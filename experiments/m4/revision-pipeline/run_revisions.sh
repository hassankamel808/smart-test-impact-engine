#!/usr/bin/env bash
# Parent-revision coverage snapshots, per-revision inventories and testmon runs for the
# Stage D fixes, inside images derived from the pinned M2 image. Needs Docker (see README.md).
#
# Usage (from anywhere in the repository):
#   bash experiments/m4/revision-pipeline/run_revisions.sh [--only fix-5666] [--skip-testmon]
#
# Re-running resumes: finished steps (image, inventory, snapshot, testmon run) are skipped.
# Outputs go to experiments/m4/revision-data/ (override with M4_REVISION_DATA).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
M4=$(cd "$HERE/.." && pwd)
REPO=$(cd "$M4/../.." && pwd)
DATA=${M4_REVISION_DATA:-$M4/revision-data}
WORK=${M4_WORK:-$HOME/m4-revision-work}
BLACK=${BLACK_CLONE:-$WORK/black}
M2=$REPO/m2-execution/docker
BASE_TAG=black-ref:0aa7ce6
CANONICAL_COMMIT=0aa7ce6926f097d06e348edf89937d3f770b37f1
ONLY=""
SKIP_TESTMON=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --only) ONLY=$2; shift 2 ;;
    --skip-testmon) SKIP_TESTMON=1; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 64 ;;
  esac
done

mkdir -p "$DATA"/{inventories,snapshots,testmon,logs} "$WORK"
exec > >(tee -a "$DATA/logs/pipeline.log") 2>&1
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

for tool in docker git python3 sha256sum; do
  command -v "$tool" >/dev/null || { echo "$tool is required" >&2; exit 69; }
done
python3 -c "import jsonschema" 2>/dev/null || { echo "Install jsonschema[format]==4.23.0 first" >&2; exit 69; }

log "host: $(uname -srm), cpus: $(nproc), docker: $(docker version --format '{{.Server.Version}}')"
log "repository commit: $(git -C "$REPO" rev-parse HEAD)"

# Clean-environment evidence for the contract and selector tests (exit codes are logged).
for suite in snapshot-contract-tests dynamic-selection-tests; do
  set +e
  (cd "$M4" && python3 -m unittest discover -s "$suite" -v) > "$DATA/logs/$suite.log" 2>&1
  status=$?
  set -e
  log "$suite: exit $status ($(tail -1 "$DATA/logs/$suite.log"))"
  [[ $status == 0 ]] || { echo "$suite failed; see $DATA/logs/$suite.log" >&2; exit 73; }
done

# ------------------------------------------------------------------ pinned base image
DIGEST=$(tr -d '\r\n ' < "$M2/IMAGE_DIGEST.txt")
if ! docker image inspect "$BASE_TAG" >/dev/null 2>&1; then
  log "loading $BASE_TAG from the committed archive"
  (cd "$REPO" && sha256sum -c "$M2/black-ref-0aa7ce6.tar.gz.sha256")
  docker load -i "$REPO/black-ref-0aa7ce6.tar.gz"
fi
ACTUAL=$(docker image inspect --format '{{.Id}}' "$BASE_TAG")
if [[ "$ACTUAL" != "$DIGEST" ]]; then
  echo "M2 image ID mismatch: $ACTUAL (expected $DIGEST). See m2-execution/docker/IMAGE_ARCHIVE.md" >&2
  exit 72
fi
log "base image verified: $ACTUAL"

# ------------------------------------------------------------------ Black clone
if [[ ! -d "$BLACK/.git" ]]; then
  log "cloning psf/black into $BLACK"
  git clone --quiet https://github.com/psf/black.git "$BLACK"
fi

mapfile -t FIX_ROWS < <(python3 - "$M4/stage-d-handoff/fix_shas.csv" "$ONLY" <<'PY'
import csv, sys
for row in csv.DictReader(open(sys.argv[1], encoding="utf-8")):
    if not sys.argv[2] or row["fix_id"] == sys.argv[2]:
        print(row["fix_id"], row["parent_sha"], row["fix_sha"])
PY
)
[[ ${#FIX_ROWS[@]} -gt 0 ]] || { echo "No fix matches '$ONLY'" >&2; exit 64; }
for row in "${FIX_ROWS[@]}" "control $CANONICAL_COMMIT $CANONICAL_COMMIT"; do
  read -r _ parent head <<<"$row"
  git -C "$BLACK" cat-file -e "$parent^{commit}" && git -C "$BLACK" cat-file -e "$head^{commit}"
done

RUN_LIMITS=(--rm --pull=never --platform linux/amd64 --user 10001:10001 --cap-drop ALL
            --security-opt no-new-privileges --network none --memory 2g --memory-swap 2g
            --cpus 2 --pids-limit 512 --read-only --tmpfs /tmp:rw,size=256m)

new_output_dir() {  # writable by the container user (uid 10001)
  mkdir -p "$1"; chmod 1777 "$1"
}

image_tag() { echo "black-rev:${1:0:12}"; }

build_revision_image() {
  local sha=$1 tag; tag=$(image_tag "$sha")
  if ! docker image inspect "$tag" >/dev/null 2>&1; then
    log "building $tag"
    local context="$WORK/context-$sha"
    rm -rf "$context"; mkdir -p "$context/source"
    git -C "$BLACK" archive "$sha" | tar -x -C "$context/source"
    docker build --quiet -f "$HERE/Dockerfile.revision" --build-arg "BASE_IMAGE=$BASE_TAG" \
      --build-arg "REVISION=$sha" -t "$tag" "$context" >/dev/null
    rm -rf "$context"
  fi
  local id; id=$(docker image inspect --format '{{.Id}}' "$tag")
  # A cached image is verified too: its tag alone does not prove what it was built from.
  local lineage; lineage=$(bash "$HERE/verify_lineage.sh" "$BLACK" "$sha" "$tag" "$BASE_TAG")
  [[ -f "$DATA/image-lineage.csv" ]] || \
    echo "revision,image_id,base_image_id,base_layers,added_layers,source_files,result" > "$DATA/image-lineage.csv"
  grep -qxF "$lineage" "$DATA/image-lineage.csv" || echo "$lineage" >> "$DATA/image-lineage.csv"
  [[ -f "$DATA/images.csv" ]] || echo "revision,tag,image_id,base_image_id,recorded_at" > "$DATA/images.csv"
  grep -q "^$sha,$tag,$id," "$DATA/images.csv" || \
    echo "$sha,$tag,$id,$DIGEST,$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$DATA/images.csv"
}

collect_inventory() {
  local sha=$1 tag; tag=$(image_tag "$sha")
  [[ -s "$DATA/inventories/$sha.txt" ]] && return
  log "collect-only inventory for ${sha:0:12}"
  local out="$WORK/inventory-$sha"; rm -rf "$out"; new_output_dir "$out"
  docker run "${RUN_LIMITS[@]}" -v "$M4:/m4:ro" -v "$out:/out" "$tag" \
    python /m4/collect_snapshot.py collection -p no:cacheprovider -q --collect-only \
    > "$DATA/logs/inventory-$sha.log" 2>&1
  cp "$out/collection-only-ids.txt" "$DATA/inventories/$sha.txt"
  log "  $(wc -l < "$DATA/inventories/$sha.txt") tests"
}

collect_snapshot() {
  local sha=$1 tag id; tag=$(image_tag "$sha"); id=$(docker image inspect --format '{{.Id}}' "$tag")
  local out="$DATA/snapshots/$sha"
  [[ -f "$out/manifest.json" && -f "$out/mapping-status.csv" ]] && return
  log "coverage snapshot for ${sha:0:12} (one full suite under coverage)"
  rm -rf "$out"; new_output_dir "$out"
  local start=$SECONDS
  docker run "${RUN_LIMITS[@]}" --env COVERAGE_CORE=ctrace \
    --env M4_EXPECTED_INVENTORY=/expected/inventory.txt \
    --env "M4_TEST_PHASE=full (revision inventory)" \
    -v "$M4:/m4:ro" -v "$DATA/inventories/$sha.txt:/expected/inventory.txt:ro" -v "$out:/out" \
    "$id" python /m4/collect_snapshot.py run psf/black "$sha" "$tag" "$id"
  log "  collected in $((SECONDS - start)) s"
  python3 "$M4/validate_snapshot.py" "$out" --expected-commit "$sha"
  python3 "$HERE/write_mapping.py" "$out"
}

build_testmon_image() {
  local sha=$1 tag; tag=$(image_tag "$sha")
  local testmon_tag="black-rev-testmon:${sha:0:12}"
  if ! docker image inspect "$testmon_tag" >/dev/null 2>&1; then
    docker build --quiet -f "$M4/testmon/Dockerfile" --build-arg "BASE_IMAGE=$tag" \
      -t "$testmon_tag" "$M4/testmon" >/dev/null
  fi
  echo "$testmon_tag"
}

testmon_run() {  # testmon_run IMAGE OUTPUT_DIR
  local image=$1 out=$2 start status
  start=$(date +%s.%N)
  set +e
  docker run "${RUN_LIMITS[@]}" --tmpfs /app/.tmontmp:rw,size=256m,mode=1777 \
    --env TESTMON_DATAFILE=/out/.testmondata --env M4_ITEMS_FILE=/out/selected-ids.txt \
    --env PYTHONPATH=/m4/revision-pipeline \
    -v "$M4:/m4:ro" -v "$out:/out" "$image" \
    pytest -p no:cacheprovider -p record_items --testmon -q --junitxml=/out/junit.xml \
    > "$out/pytest.log" 2>&1
  status=$?
  set -e
  python3 - "$out" "$status" "$start" "$(date +%s.%N)" "$image" <<'PY'
import json, sys
out, status, start, end, image = sys.argv[1:]
json.dump({"exit_status": int(status), "wall_seconds": float(end) - float(start), "image": image},
          open(f"{out}/run.json", "w"), indent=2)
PY
  # 0 = passed, 1 = some tests failed (recorded, not fatal), 5 = nothing selected
  [[ $status == 0 || $status == 1 || $status == 5 ]] || { echo "testmon run failed ($status): $out" >&2; exit 70; }
}

run_testmon_pair() {
  local fix=$1 parent=$2 head=$3 dir="$DATA/testmon/$1"
  [[ -f "$dir/head/run.json" ]] && return
  log "testmon $fix: fresh full run at parent, then head with a copy of that state"
  local base_image head_image
  base_image=$(build_testmon_image "$parent"); head_image=$(build_testmon_image "$head")
  rm -rf "$dir"; new_output_dir "$dir/base"; new_output_dir "$dir/head"
  testmon_run "$base_image" "$dir/base"
  cp "$dir/base/.testmondata" "$dir/head/.testmondata"; chmod 666 "$dir/head/.testmondata"
  sha256sum "$dir/base/.testmondata" | cut -d' ' -f1 > "$dir/base-state.sha256"
  testmon_run "$head_image" "$dir/head"
  docker run --rm --pull=never "$head_image" python -c \
    "import importlib.metadata as m; print(m.version('pytest-testmon'))" > "$dir/testmon-version.txt"
  log "  base ran $(wc -l < "$dir/base/selected-ids.txt"), head selected $(wc -l < "$dir/head/selected-ids.txt")"
}

# ------------------------------------------------------------------ recipe control
# Rebuild the pinned commit with the revision recipe; its inventory must equal the 796-node one.
build_revision_image "$CANONICAL_COMMIT"
collect_inventory "$CANONICAL_COMMIT"
if diff -q <(sort "$DATA/inventories/$CANONICAL_COMMIT.txt") <(sort "$M4/canonical-collected-tests.txt") >/dev/null; then
  log "control: revision recipe at $CANONICAL_COMMIT reproduces the 796-node inventory"
else
  echo "control FAILED: revision recipe does not reproduce the canonical inventory" >&2; exit 71
fi

# ------------------------------------------------------------------ per fix
for row in "${FIX_ROWS[@]}"; do
  read -r fix parent head <<<"$row"
  log "== $fix  parent ${parent:0:12}  head ${head:0:12}"
  build_revision_image "$parent"; build_revision_image "$head"
  collect_inventory "$parent";    collect_inventory "$head"
  collect_snapshot "$parent"
  [[ $SKIP_TESTMON == 1 ]] || run_testmon_pair "$fix" "$parent" "$head"
done

# ------------------------------------------------------------------ selections
log "regenerating selections from revision data"
(cd "$M4" && python3 dynamic_selection.py "$BLACK" --revision-data "$DATA")
(cd "$M4" && python3 build_stage_d_handoff.py "$BLACK" --revision-data "$DATA")
(cd "$M4" && python3 validate_dynamic_selection.py)
log "done. Review with: git status experiments/m4"
