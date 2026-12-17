#!/usr/bin/env bash
# Usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <40-hex-sha>]
# Runs only the listed pytest node IDs through security/run_restricted.sh.
# Default: Black as baked into the image (pinned commit). With --rev: that revision, staged from
# $BLACK_SRC (default upstream/black) with git archive.
# Exit: pytest's code (after metadata is saved) | 64 usage | 71 no digest file | 72 image mismatch
#       73 run folder exists | 74 bad run_id | 75 runs/ is a symlink | 78 invalid test list
#       79 revision staging or collection problem | 80 validator crashed (not a list problem)
#       81 wrong Black source imported
set -euo pipefail
cd "$(dirname "$0")/.."
PIN=0aa7ce6926f097d06e348edf89937d3f770b37f1
IMAGE_TAG="black-ref:0aa7ce6"
USAGE="usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <40-hex-sha>]"
RUN_ID="${1:?$USAGE}"; LIST="${2:?$USAGE}"; shift 2
REV=""
if [ "${1:-}" = "--rev" ]; then REV="${2:?$USAGE}"; shift 2; fi
[ $# -eq 0 ] || { echo "$USAGE" >&2; exit 64; }

PY=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import sys" >/dev/null 2>&1; then PY=$(command -v "$p"); break; fi
done
[ -n "$PY" ] || { echo "python not found" >&2; exit 64; }
ROOT=$(pwd -P)
py() { ( cd "$ROOT" && "$PY" "$@" ); }
cwdcheck() { "$PY" -c 'import os; os.getcwd()' 2>/dev/null || echo "CWD BROKEN after: $1 (pwd=$(pwd -P))" >&2; }
validate() {
  local rc=0
  py harness/validate_test_list.py "$@" || rc=$?
  if [ "$rc" -eq 0 ]; then return 0; fi
  if [ "$rc" -eq 78 ]; then exit 78; fi
  echo "validator failed to run (exit $rc); this is not a list problem. See the error above." >&2
  exit 80
}

if ! [[ "$RUN_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || [[ "$RUN_ID" == *..* ]]; then
  echo "run_id must use only letters, digits, '.', '_' or '-' and start with a letter or digit" >&2; exit 74
fi
[ ! -L runs ] || { echo "runs/ must not be a symlink" >&2; exit 75; }
[ -s docker/IMAGE_DIGEST.txt ] || { echo "missing docker/IMAGE_DIGEST.txt" >&2; exit 71; }
EXPECTED_ID=$(tr -d '\r\n ' < docker/IMAGE_DIGEST.txt)
ACTUAL_ID=$(docker image inspect --format='{{.Id}}' "$IMAGE_TAG" 2>/dev/null || true)
if [ "$ACTUAL_ID" != "$EXPECTED_ID" ]; then
  echo "IMAGE MISMATCH: expected '$EXPECTED_ID' but $IMAGE_TAG is '$ACTUAL_ID'. Not running." >&2; exit 72
fi
[ -f "$LIST" ] || { echo "test list not found: $LIST" >&2; exit 78; }
if [ -n "$REV" ] && ! [[ "$REV" =~ ^[0-9a-f]{40}$ ]]; then
  echo "--rev must be a full 40-character lowercase hex SHA" >&2; exit 79
fi
validate "$LIST"
OUT="runs/${RUN_ID}"
if [ -e "$OUT" ] || [ -L "$OUT" ]; then
  echo "Run folder $OUT already exists. Refusing to overwrite; use a new run id." >&2; exit 73
fi
mkdir -p runs
mkdir "$OUT" || { echo "cannot create $OUT" >&2; exit 73; }
cwdcheck "run folder created"
cp "$LIST" "$OUT/selected_tests.txt"
cp harness/in_container_select.sh "$OUT/in_container_select.sh"
LIST_SHA=$(sha256sum "$OUT/selected_tests.txt" | cut -d' ' -f1)
SCRIPT_SHA=$(sha256sum harness/in_container_select.sh | cut -d' ' -f1)
COUNT=$(grep -c "" "$OUT/selected_tests.txt")

TREE_STAGED=""; TREE_AFTER=""; MODIFIED=false
if [ -n "$REV" ]; then
  MODE=staged; COMMIT="$REV"
  TREE_STAGED=$(bash harness/stage_revision.sh "$REV" "$OUT/stage")
  cwdcheck "staging"
  set +e
  cwdcheck "collection"
  bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh staged collect \
    > "$OUT/collected_raw.txt" 2> "$OUT/collect_stderr.log"
  CC=$?
  set -e
  [ "$CC" -eq 0 ] || { echo "collection failed (exit $CC), see $OUT/collect_stderr.log" >&2; exit 79; }
  tr -d '\r' < "$OUT/collected_raw.txt" | { grep "::" || true; } > "$OUT/inventory.txt"
  [ -s "$OUT/inventory.txt" ] || { echo "no tests collected from $REV" >&2; exit 79; }
  INV="$OUT/inventory.txt"
else
  MODE=image; COMMIT="$PIN"
  INV=artifacts/inventory/expected_tests.txt
fi
validate "$OUT/selected_tests.txt" --inventory "$INV"
cwdcheck "before validation"
INV_SHA=$(sha256sum "$INV" | cut -d' ' -f1)

DOCKER_CLIENT=$(docker version --format '{{.Client.Version}}' 2>/dev/null || echo unknown)
DOCKER_SERVER=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo unknown)
DOCKER_PLATFORM=$(docker info --format '{{.OperatingSystem}} {{.OSType}}/{{.Architecture}}' 2>/dev/null || echo unknown)
HOST_PLATFORM="$(uname -srm) | OS=${OS:-n/a}"
RESTRICTIONS="uid 10001, cap-drop ALL, no-new-privileges, network none, memory 2g, cpus 2, pids 512, read-only root, tmpfs /tmp 256m, pull never"

START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
set +e
bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh "$MODE" run > "$OUT/pytest_stdout.log" 2>&1
EXIT=$?
set -e
END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

if [ "$MODE" = staged ]; then
  TREE_AFTER=$(cd "$OUT/stage" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
  [ "$TREE_AFTER" = "$TREE_STAGED" ] || MODIFIED=true
fi

export RUN_ID COMMIT PIN IMAGE_TAG ACTUAL_ID EXPECTED_ID START END EXIT MODE COUNT LIST_SHA SCRIPT_SHA INV_SHA \
       TREE_STAGED TREE_AFTER MODIFIED DOCKER_CLIENT DOCKER_SERVER DOCKER_PLATFORM HOST_PLATFORM RESTRICTIONS
py - <<'PYEOF' > "$OUT/meta.json"
import json, os
e = os.environ
print(json.dumps({
    "meta_version": 4,
    "run_kind": "selected",
    "run_id": e["RUN_ID"],
    "commit_sha": e["COMMIT"],
    "pinned_commit": e["PIN"],
    "revision_source": e["MODE"],
    "image_tag": e["IMAGE_TAG"],
    "image_id": e["ACTUAL_ID"],
    "expected_image_id": e["EXPECTED_ID"],
    "started_at": e["START"],
    "finished_at": e["END"],
    "pytest_exit_code": int(e["EXIT"]),
    "pytest_command": "pytest -p no:cacheprovider --junitxml=/out/junit.xml -q <selected node ids>",
    "selected_tests_count": int(e["COUNT"]),
    "selected_tests_sha256": e["LIST_SHA"],
    "inventory_sha256": e["INV_SHA"],
    "in_container_script_sha256": e["SCRIPT_SHA"],
    "staged_tree_sha256": e["TREE_STAGED"] or None,
    "staged_tree_sha256_after_run": e["TREE_AFTER"] or None,
    "staged_tree_modified": e["MODIFIED"] == "true",
    "execution_mode": "restricted",
    "runner": "security/run_restricted.sh",
    "restrictions": e["RESTRICTIONS"],
    "docker_client_version": e["DOCKER_CLIENT"],
    "docker_server_version": e["DOCKER_SERVER"],
    "docker_server_platform": e["DOCKER_PLATFORM"],
    "host_platform": e["HOST_PLATFORM"],
}, indent=1))
PYEOF

echo "${RUN_ID}: exit=${EXIT} (${COUNT} selected tests, source: ${MODE}, log: $OUT/pytest_stdout.log)"
exit "$EXIT"