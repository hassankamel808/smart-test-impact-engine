#!/usr/bin/env bash
# Usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <40-hex-sha> [--repo-url <https://github.com/owner/repo.git>]]
#        bash harness/run_selected.sh <run_id> --all --rev <40-hex-sha> [--repo-url <https://github.com/owner/repo.git>]
# Two modes, both through security/run_restricted.sh in the pinned image:
#   selected (default): only the node IDs in <tests_file>.
#   full (--all):       the whole suite of the revision. Needs --rev (the pinned image's own full suite is run_suite.sh).
# Source under test: without --rev, Black as baked into the image (the pinned commit). With --rev, that exact commit:
#   harness/acquire_revision.sh obtains it into a private cache (the reference clone is never read for writing or fetched
#   into), checks the ancestry (unrelated history is refused before anything else happens), and warns if pyproject.toml
#   differs; stage_revision.sh then stages it from the cache (git archive).
# Exit: pytest's code (after metadata is saved) | 64 usage | 71 no digest file | 72 image mismatch
#       73 run folder exists | 74 bad run_id | 75 runs/ is a symlink | 78 invalid test list
#       79 bad SHA, staging, staged file list or collection problem | 80 helper crashed
#       81 wrong Black source imported | 90 commit not obtainable | 91 not related to the pin (refused)
#       92 invalid repository URL | 93 revision cache problem
set -euo pipefail
cd "$(dirname "$0")/.."
PIN=0aa7ce6926f097d06e348edf89937d3f770b37f1
IMAGE_TAG="black-ref:0aa7ce6"
USAGE="usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <sha> [--repo-url <url>]]
   or: bash harness/run_selected.sh <run_id> --all --rev <sha> [--repo-url <url>]"
usage() { echo "$USAGE" >&2; exit 64; }

[ $# -ge 2 ] || usage
RUN_ID="$1"; shift
ALL=false; LIST=""
if [ "$1" = "--all" ]; then ALL=true; shift
elif [[ "$1" != -* ]]; then LIST="$1"; shift
else usage
fi
REV=""; REPO_URL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --rev)         [ -z "$REV" ] || usage; [ $# -ge 2 ] && [ -n "$2" ] || usage; REV="$2"; shift 2 ;;
    --repo-url)    [ -z "$REPO_URL" ] || usage; [ $# -ge 2 ] && [ -n "$2" ] || usage; REPO_URL="$2"; shift 2 ;;
    --allow-older) shift ;;
    *) usage ;;
  esac
done
[ "$ALL" = false ] || [ -n "$REV" ] || { echo "--all needs --rev (the pinned image's own full suite is run by harness/run_suite.sh)" >&2; exit 64; }
[ -z "$REPO_URL" ] || [ -n "$REV" ] || { echo "--repo-url only makes sense together with --rev" >&2; exit 64; }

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
check_image() {
  [ -s docker/IMAGE_DIGEST.txt ] || { echo "missing docker/IMAGE_DIGEST.txt" >&2; exit 71; }
  EXPECTED_ID=$(tr -d '\r\n ' < docker/IMAGE_DIGEST.txt)
  ACTUAL_ID=$(docker image inspect --format='{{.Id}}' "$IMAGE_TAG" 2>/dev/null || true)
  if [ "$ACTUAL_ID" != "$EXPECTED_ID" ]; then
    echo "IMAGE MISMATCH: expected '$EXPECTED_ID' but $IMAGE_TAG is '$ACTUAL_ID'. Not running." >&2; exit 72
  fi
}
ACQ_TMP=""
cleanup() { if [ -n "$ACQ_TMP" ]; then rm -rf "$ACQ_TMP"; fi; }
trap cleanup EXIT

if ! [[ "$RUN_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || [[ "$RUN_ID" == *..* ]]; then
  echo "run_id must use only letters, digits, '.', '_' or '-' and start with a letter or digit" >&2; exit 74
fi
[ ! -L runs ] || { echo "runs/ must not be a symlink" >&2; exit 75; }
if [ -n "$REV" ] && ! [[ "$REV" =~ ^[0-9a-f]{40}$ ]]; then
  echo "--rev must be a full 40-character lowercase hex SHA" >&2; exit 79
fi
[ -n "$REV" ] || check_image          # image mode: same place as before
if [ "$ALL" = false ]; then
  [ -f "$LIST" ] || { echo "test list not found: $LIST" >&2; exit 78; }
  validate "$LIST"
fi

# ---- revision mode: obtain the commit and check its ancestry BEFORE the image check, the run folder, staging or Docker ----
CACHE_PATH=""; PYCH=false
if [ -n "$REV" ]; then
  ACQ_TMP=$(mktemp -d "${TMPDIR:-/tmp}/run_selected.XXXXXX")
  ACQ_ARGS=("$REV" --report "$ACQ_TMP/acquisition.json")
  if [ -n "$REPO_URL" ]; then ACQ_ARGS+=(--repo-url "$REPO_URL"); fi
  rc=0
  CACHE_PATH=$(bash harness/acquire_revision.sh "${ACQ_ARGS[@]}" 2> "$ACQ_TMP/acquire_stderr.log") || rc=$?
  cat "$ACQ_TMP/acquire_stderr.log" >&2
  [ "$rc" -eq 0 ] || exit "$rc"
  [ -n "$CACHE_PATH" ] && [ -s "$ACQ_TMP/acquisition.json" ] || { echo "acquisition produced no result" >&2; exit 80; }
  PYCH=$(py -c 'import json, sys; print(str(json.load(open(sys.argv[1]))["pyproject_changed"]).lower())' "$ACQ_TMP/acquisition.json") \
    || { echo "cannot read the acquisition report" >&2; exit 80; }
  check_image
fi

OUT="runs/${RUN_ID}"
if [ -e "$OUT" ] || [ -L "$OUT" ]; then
  echo "Run folder $OUT already exists. Refusing to overwrite; use a new run id." >&2; exit 73
fi
mkdir -p runs
mkdir "$OUT" || { echo "cannot create $OUT" >&2; exit 73; }
cwdcheck "run folder created"

if [ -n "$REV" ]; then
  cp "$ACQ_TMP/acquisition.json" "$OUT/acquisition.json"
  cp "$ACQ_TMP/acquire_stderr.log" "$OUT/acquire_stderr.log"
  if [ "$PYCH" = true ]; then
    cp "$ACQ_TMP/acquisition.json.pyproject.diff" "$OUT/pyproject.diff"
    cat > "$OUT/compatibility_check.md" <<EOF
# Manual compatibility check: pyproject.toml differs from the pin

Run: $RUN_ID
Revision: $REV
Pinned commit: $PIN

The image holds the packages locked for the pin (docker/requirements.lock) and Python 3.12, and pytest runs with
the settings of the revision's own pyproject.toml. Do not trust the results of this run until this check is done.
The change is in pyproject.diff (its sha256 is in acquisition.json).

- [ ] dependency and requires-python lines compared with docker/requirements.lock and the image's Python
- [ ] [tool.pytest.ini_options], filterwarnings and markers compared
- [ ] build system and test dependency groups compared
- [ ] conclusion: compatible / not compatible / unclear

Checked by:
Date:
Notes:
EOF
  fi
fi
if [ "$ALL" = false ]; then cp "$LIST" "$OUT/selected_tests.txt"; fi
cp harness/in_container_select.sh "$OUT/in_container_select.sh"
SCRIPT_SHA=$(sha256sum harness/in_container_select.sh | cut -d' ' -f1)

TREE_STAGED=""; TREE_AFTER=""; MODIFIED=false
if [ -n "$REV" ]; then
  MODE=staged; COMMIT="$REV"
  TREE_STAGED=$(BLACK_SRC="$CACHE_PATH" bash harness/stage_revision.sh "$REV" "$OUT/stage")
  cwdcheck "staging"
  # git archive applies the commit's own .gitattributes (export-ignore): the staged files must equal the commit's tree
  git -C "$CACHE_PATH" ls-tree -r -z --name-only "$REV" > "$OUT/tree_files.raw"
  tr '\0' '\n' < "$OUT/tree_files.raw" | { grep -vxF 'src/_black_version.py' || true; } | LC_ALL=C sort > "$OUT/tree_files.txt"
  rm -f "$OUT/tree_files.raw"
  (cd "$OUT/stage" && find . -type f -print) | sed 's#^\./##' | { grep -vxF 'src/_black_version.py' || true; } | LC_ALL=C sort > "$OUT/stage_files.txt"
  if ! cmp -s "$OUT/tree_files.txt" "$OUT/stage_files.txt"; then
    echo "the staged file list differs from the commit's tree (git archive applies the commit's .gitattributes, for example export-ignore):" >&2
    diff "$OUT/tree_files.txt" "$OUT/stage_files.txt" 2>&1 | head -n 20 >&2 || true
    exit 79
  fi
  set +e
  bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh staged collect \
    > "$OUT/collected_raw.txt" 2> "$OUT/collect_stderr.log"
  CC=$?
  set -e
  cwdcheck "collection"
  [ "$CC" -eq 0 ] || { echo "collection failed (exit $CC), see $OUT/collect_stderr.log" >&2; exit 79; }
  tr -d '\r' < "$OUT/collected_raw.txt" | { grep "::" || true; } > "$OUT/inventory.txt"
  [ -s "$OUT/inventory.txt" ] || { echo "no tests collected from $REV" >&2; exit 79; }
  INV="$OUT/inventory.txt"
else
  MODE=image; COMMIT="$PIN"
  INV=artifacts/inventory/expected_tests.txt
fi
cwdcheck "before validation"
if [ "$ALL" = true ]; then
  cp "$OUT/inventory.txt" "$OUT/selected_tests.txt"      # full mode: every discovered test is expected
  RUN_SCOPE=full; RUN_ACTION=all
  PCMD="pytest -p no:cacheprovider --junitxml=/out/junit.xml -q"
else
  validate "$OUT/selected_tests.txt" --inventory "$INV"
  RUN_SCOPE=selected; RUN_ACTION=run
  PCMD="pytest -p no:cacheprovider --junitxml=/out/junit.xml -q <selected node ids>"
fi
LIST_SHA=$(sha256sum "$OUT/selected_tests.txt" | cut -d' ' -f1)
COUNT=$(grep -c "" "$OUT/selected_tests.txt")
INV_SHA=$(sha256sum "$INV" | cut -d' ' -f1)

DOCKER_CLIENT=$(docker version --format '{{.Client.Version}}' 2>/dev/null || echo unknown)
DOCKER_SERVER=$(docker version --format '{{.Server.Version}}' 2>/dev/null || echo unknown)
DOCKER_PLATFORM=$(docker info --format '{{.OperatingSystem}} {{.OSType}}/{{.Architecture}}' 2>/dev/null || echo unknown)
HOST_PLATFORM="$(uname -srm) | OS=${OS:-n/a}"
RESTRICTIONS="uid 10001, cap-drop ALL, no-new-privileges, network none, memory 2g, cpus 2, pids 512, read-only root, tmpfs /tmp 256m, pull never"

START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
set +e
bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh "$MODE" "$RUN_ACTION" > "$OUT/pytest_stdout.log" 2>&1
EXIT=$?
set -e
END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

if [ "$MODE" = staged ]; then
  TREE_AFTER=$(cd "$OUT/stage" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
  [ "$TREE_AFTER" = "$TREE_STAGED" ] || MODIFIED=true
fi

export OUT RUN_ID COMMIT PIN IMAGE_TAG ACTUAL_ID EXPECTED_ID START END EXIT MODE RUN_SCOPE COUNT LIST_SHA SCRIPT_SHA INV_SHA PCMD \
       TREE_STAGED TREE_AFTER MODIFIED PYCH DOCKER_CLIENT DOCKER_SERVER DOCKER_PLATFORM HOST_PLATFORM RESTRICTIONS
py - <<'PYEOF' > "$OUT/meta.json"
import json, os
e = os.environ
acq = None
p = os.path.join(e["OUT"], "acquisition.json")
if os.path.exists(p):
    acq = json.load(open(p))
changed = e["PYCH"] == "true"
full = e["RUN_SCOPE"] == "full"
print(json.dumps({
    "meta_version": 5,
    "run_scope": e["RUN_SCOPE"],
    "run_id": e["RUN_ID"],
    "commit_sha": e["COMMIT"],
    "pinned_commit": e["PIN"],
    "revision_source": e["MODE"],
    "acquisition": acq,
    "pyproject_changed": changed,
    "pyproject_warning": ("pyproject.toml differs from the pinned commit (see pyproject.diff and acquisition.json). "
                          "A manual compatibility check is required before these results are trusted "
                          "(compatibility_check.md).") if changed else None,
    "manual_compatibility_check_required": changed,
    "compatibility_check_file": "compatibility_check.md" if changed else None,
    "image_tag": e["IMAGE_TAG"],
    "image_id": e["ACTUAL_ID"],
    "expected_image_id": e["EXPECTED_ID"],
    "started_at": e["START"],
    "finished_at": e["END"],
    "pytest_exit_code": int(e["EXIT"]),
    "pytest_command": e["PCMD"],
    "tests_in_run": int(e["COUNT"]),
    "tests_file_sha256": e["LIST_SHA"],
    "selected_tests_count": None if full else int(e["COUNT"]),
    "selected_tests_sha256": None if full else e["LIST_SHA"],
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

echo "${RUN_ID}: exit=${EXIT} (${COUNT} tests, scope: ${RUN_SCOPE}, source: ${MODE}, log: $OUT/pytest_stdout.log)"
if [ "$PYCH" = true ]; then
  echo "WARNING: pyproject.toml differs from the pin. Do the manual compatibility check in $OUT/compatibility_check.md before trusting this run." >&2
fi
exit "$EXIT"