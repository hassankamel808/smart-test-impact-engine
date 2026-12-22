#!/usr/bin/env bash
# Usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <40-hex-sha> | --source <experiment_dir>]
#        bash harness/run_selected.sh <run_id> --all (--rev <40-hex-sha> | --source <experiment_dir>)
# Runs through security/run_restricted.sh.
#   no option: only the listed node IDs, on Black as baked into the image (the pinned commit).
#   --rev:     that revision, staged from $BLACK_SRC (default upstream/black) with git archive.
#   --source:  an experiment imported by harness/import_experiment.sh (a ZIP or a bundle of modified Black);
#              its manifest, patch, list and prepared tree are re-verified first.
#   --all:     the WHOLE suite (same command as run_suite.sh) instead of a list; needs --rev or --source.
#              selected_tests.txt then holds the inventory collected from the staged tree.
# Exit: pytest's code (after metadata is saved) | 64 usage | 71 no digest file | 72 image mismatch
#       73 run folder exists | 74 bad run_id | 75 runs/ is a symlink | 78 invalid test list
#       79 revision staging or collection problem | 80 validator or verifier crashed
#       81 wrong Black source imported | 83 experiment not imported, or changed since the import
#       88 the container could not write its results (permissions on the run folder)
set -euo pipefail
cd "$(dirname "$0")/.."
PIN=0aa7ce6926f097d06e348edf89937d3f770b37f1
IMAGE_TAG="black-ref:0aa7ce6"
USAGE="usage: bash harness/run_selected.sh <run_id> <tests_file> [--rev <sha> | --source <experiment_dir>]  or  <run_id> --all (--rev <sha> | --source <experiment_dir>)"
RUN_ID="${1:?$USAGE}"; shift
ALL=false; LIST=""
if [ "${1:-}" = "--all" ]; then
  ALL=true; shift
elif [ $# -gt 0 ] && [[ "$1" != --* ]]; then
  LIST="$1"; shift
else
  echo "$USAGE" >&2; exit 64
fi
REV=""; SOURCE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --rev)    [ -z "$REV" ] || { echo "$USAGE" >&2; exit 64; }; REV="${2:?$USAGE}"; shift 2 ;;
    --source) [ -z "$SOURCE" ] || { echo "$USAGE" >&2; exit 64; }; SOURCE="${2:?$USAGE}"; shift 2 ;;
    *) echo "$USAGE" >&2; exit 64 ;;
  esac
done
if [ -n "$REV" ] && [ -n "$SOURCE" ]; then echo "--rev and --source cannot be combined" >&2; exit 64; fi
if [ "$ALL" = true ] && [ -z "$REV" ] && [ -z "$SOURCE" ]; then
  echo "--all needs --rev or --source (the pinned image's full suite is run by harness/run_suite.sh)" >&2; exit 64
fi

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
if [ -n "$REV" ] && ! [[ "$REV" =~ ^[0-9a-f]{40}$ ]]; then
  echo "--rev must be a full 40-character lowercase hex SHA" >&2; exit 79
fi
if [ "$ALL" = false ]; then
  [ -f "$LIST" ] || { echo "test list not found: $LIST" >&2; exit 78; }
  validate "$LIST"
fi

EXP_JSON=""; EXP_ID=""; PREPARED=""; PTREE=""; MODIFIED_COMMIT=""
if [ -n "$SOURCE" ]; then
  if [ "$ALL" = true ]; then
    LISTNAME=$(py -c 'import json, sys; print(json.load(open(sys.argv[1]))["test_list"])' "$SOURCE/manifest.json" 2>/dev/null) \
      || { echo "cannot read test_list from $SOURCE/manifest.json (run harness/import_experiment.sh first)" >&2; exit 83; }
    [[ "$LISTNAME" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || { echo "unsafe test_list name in the manifest" >&2; exit 83; }
    LIST="$SOURCE/$LISTNAME"
  fi
  rc=0
  EXP_JSON=$(py harness/experiment_verify.py "$SOURCE" "$LIST") || rc=$?
  if [ "$rc" -ne 0 ]; then
    if [ "$rc" -eq 83 ]; then exit 83; fi
    echo "experiment verifier failed to run (exit $rc); this is not an experiment problem. See the error above." >&2
    exit 80
  fi
  jget() { printf '%s' "$EXP_JSON" | py -c 'import sys, json; v = json.load(sys.stdin).get(sys.argv[1]); print("" if v is None else v)' "$1"; }
  EXP_ID=$(jget experiment_id); PREPARED=$(jget prepared_dir); PTREE=$(jget prepared_tree_sha256)
  MODIFIED_COMMIT=$(jget modified_commit)
fi

OUT="runs/${RUN_ID}"
if [ -e "$OUT" ] || [ -L "$OUT" ]; then
  echo "Run folder $OUT already exists. Refusing to overwrite; use a new run id." >&2; exit 73
fi
mkdir -p runs
mkdir "$OUT" || { echo "cannot create $OUT" >&2; exit 73; }
cwdcheck "run folder created"

if [ "$ALL" = false ]; then cp "$LIST" "$OUT/selected_tests.txt"; fi
cp harness/in_container_select.sh "$OUT/in_container_select.sh"
SCRIPT_SHA=$(sha256sum harness/in_container_select.sh | cut -d' ' -f1)
REQ_SHA=$(sha256sum docker/requirements.lock | cut -d' ' -f1)

TREE_STAGED=""; TREE_AFTER=""; MODIFIED=false; COMMIT_KIND="pinned_image"
if [ -n "$REV" ] || [ -n "$SOURCE" ]; then
  MODE=staged
  if [ -n "$REV" ]; then
    COMMIT="$REV"; COMMIT_KIND="revision"
    TREE_STAGED=$(bash harness/stage_revision.sh "$REV" "$OUT/stage")
  else
    if [ -n "$MODIFIED_COMMIT" ]; then COMMIT="$MODIFIED_COMMIT"; COMMIT_KIND="modified_commit"
    else COMMIT="$PIN"; COMMIT_KIND="base_commit_only (a ZIP has no commit)"; fi
    mkdir "$OUT/stage"
    cp -a "$PREPARED/." "$OUT/stage/" || { echo "cannot copy the prepared source" >&2; exit 79; }
    printf 'version = "0.0.0+experiment.%s"\n' "${PTREE:0:7}" > "$OUT/stage/src/_black_version.py"
    TREE_STAGED=$(cd "$OUT/stage" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
    cp "$SOURCE/manifest.json" "$OUT/experiment_manifest.json"
    cp "$SOURCE/changes.patch" "$OUT/changes.patch"
  fi
  cwdcheck "staging"
  set +e
  bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh staged collect \
    > "$OUT/collected_raw.txt" 2> "$OUT/collect_stderr.log"
  CC=$?
  set -e
  cwdcheck "collection"
  [ "$CC" -eq 0 ] || { echo "collection failed (exit $CC), see $OUT/collect_stderr.log" >&2; exit 79; }
  tr -d '\r' < "$OUT/collected_raw.txt" | { grep "::" || true; } > "$OUT/inventory.txt"
  [ -s "$OUT/inventory.txt" ] || { echo "no tests collected" >&2; exit 79; }
  INV="$OUT/inventory.txt"
  if [ "$ALL" = true ]; then cp "$INV" "$OUT/selected_tests.txt"; fi
else
  MODE=image; COMMIT="$PIN"
  INV=artifacts/inventory/expected_tests.txt
fi
cwdcheck "before validation"
if [ "$ALL" = false ]; then validate "$OUT/selected_tests.txt" --inventory "$INV"; fi
INV_SHA=$(sha256sum "$INV" | cut -d' ' -f1)
LIST_SHA=$(sha256sum "$OUT/selected_tests.txt" | cut -d' ' -f1)
COUNT=$(grep -c "" "$OUT/selected_tests.txt")
if [ "$ALL" = true ]; then
  SCOPE=full; RUN_ACTION=all; PCMD="pytest -p no:cacheprovider --junitxml=/out/junit.xml -q"
else
  SCOPE=selected; RUN_ACTION=run; PCMD="pytest -p no:cacheprovider --junitxml=/out/junit.xml -q <selected node ids>"
fi

PYV=""; PTV=""
set +e
VERS=$(bash security/run_restricted.sh "$OUT" bash /out/in_container_select.sh "$MODE" versions 2> "$OUT/versions_stderr.log")
VC=$?
set -e
cwdcheck "after versions container run"
if [ "$VC" -eq 0 ]; then
  PYV=$(printf '%s\n' "$VERS" | sed -n 1p | tr -d '\r'); PTV=$(printf '%s\n' "$VERS" | sed -n 2p | tr -d '\r')
else
  echo "warning: could not read the Python and pytest versions (exit $VC), see $OUT/versions_stderr.log" >&2
fi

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
cwdcheck "after pytest container run"
END=$(date -u +%Y-%m-%dT%H:%M:%SZ)

OUTPUT_UNWRITABLE=false
if [ ! -s "$OUT/junit.xml" ] && grep -q "Permission denied: '/out" "$OUT/pytest_stdout.log" 2>/dev/null; then
  OUTPUT_UNWRITABLE=true
fi
if [ "$MODE" = staged ]; then
  TREE_AFTER=$(cd "$OUT/stage" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
  [ "$TREE_AFTER" = "$TREE_STAGED" ] || MODIFIED=true
fi

export RUN_ID COMMIT COMMIT_KIND PIN IMAGE_TAG ACTUAL_ID EXPECTED_ID START END EXIT MODE COUNT LIST_SHA SCRIPT_SHA INV_SHA REQ_SHA \
       TREE_STAGED TREE_AFTER MODIFIED PYV PTV EXP_JSON SOURCE REV SCOPE PCMD OUTPUT_UNWRITABLE \
       DOCKER_CLIENT DOCKER_SERVER DOCKER_PLATFORM HOST_PLATFORM RESTRICTIONS
py - <<'PYEOF' > "$OUT/meta.json"
import json, os
e = os.environ
exp = json.loads(e["EXP_JSON"]) if e["EXP_JSON"] else None
flags = []
if exp:
    exp.pop("prepared_dir", None)
    flags = ["experiment:" + exp["experiment_id"], "source:%s:%s" % (exp["source_kind"], exp["source_sha256"][:12])]
if e["SCOPE"] == "full":
    flags.append("scope:full")
    if e["REV"]:
        flags.append("revision:" + e["REV"][:12])
print(json.dumps({
    "meta_version": 5,
    "run_kind": "experiment" if exp else "selected",
    "run_scope": e["SCOPE"],
    "run_id": e["RUN_ID"],
    "commit_sha": e["COMMIT"],
    "commit_sha_kind": e["COMMIT_KIND"],
    "pinned_commit": e["PIN"],
    "revision_source": "experiment" if exp else e["MODE"],
    "image_tag": e["IMAGE_TAG"],
    "image_id": e["ACTUAL_ID"],
    "expected_image_id": e["EXPECTED_ID"],
    "started_at": e["START"],
    "finished_at": e["END"],
    "pytest_exit_code": int(e["EXIT"]),
    "output_unwritable": e["OUTPUT_UNWRITABLE"] == "true",
    "pytest_command": e["PCMD"],
    "python_version": e["PYV"] or None,
    "pytest_version": e["PTV"] or None,
    "requirements_lock_sha256": e["REQ_SHA"],
    "selected_tests_count": int(e["COUNT"]),
    "selected_tests_sha256": e["LIST_SHA"],
    "inventory_sha256": e["INV_SHA"],
    "in_container_script_sha256": e["SCRIPT_SHA"],
    "staged_tree_sha256": e["TREE_STAGED"] or None,
    "staged_tree_sha256_after_run": e["TREE_AFTER"] or None,
    "staged_tree_modified": e["MODIFIED"] == "true",
    "experiment": exp,
    "record_extra_flags": flags,
    "execution_mode": "restricted",
    "runner": "security/run_restricted.sh",
    "restrictions": e["RESTRICTIONS"],
    "docker_client_version": e["DOCKER_CLIENT"],
    "docker_server_version": e["DOCKER_SERVER"],
    "docker_server_platform": e["DOCKER_PLATFORM"],
    "host_platform": e["HOST_PLATFORM"],
}, indent=1))
PYEOF

echo "${RUN_ID}: exit=${EXIT} (${COUNT} tests, scope: ${SCOPE}, source: ${MODE}${EXP_ID:+, experiment: $EXP_ID}, log: $OUT/pytest_stdout.log)"
if [ "$OUTPUT_UNWRITABLE" = true ]; then
  echo "the container could not write its results to $OUT (PermissionError on /out). This is not a test failure; the run folder is kept." >&2
  exit 88
fi
exit "$EXIT"