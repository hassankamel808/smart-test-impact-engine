#!/usr/bin/env bash
# Host-only tests for harness/run_selected.sh (revision handling). No container is ever started: docker is a shim.
# Usage, from m2-execution/ in WSL or Linux:  bash harness/test_run_selected_host.sh
# Creates and removes only runs/hostt-* and a temporary directory. Never touches the real cache or a real clone.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"; RS="$ROOT/harness/run_selected.sh"; IC="$ROOT/harness/in_container_select.sh"
[ -f "$RS" ] && [ -f docker/IMAGE_DIGEST.txt ] || { echo "run from m2-execution/ with docker/IMAGE_DIGEST.txt present" >&2; exit 2; }
rm -rf runs/hostt-*
T=$(mktemp -d "${TMPDIR:-/tmp}/rshost.XXXXXX")
cleanup() { rm -rf "$T" runs/hostt-*; }
trap cleanup EXIT
mkdir -p "$T/gh/psf" "$T/bin"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

W="$T/w"; git init -q "$W"
G() { git -C "$W" "$@"; }
put() { mkdir -p "$(dirname "$W/$1")"; printf '%s\n' "$2" > "$W/$1"; }
commit() { G add -A; G commit -q -m "$1"; G rev-parse HEAD; }
G checkout -q -b main
put pyproject.toml "version = 1"; put src/black/__init__.py "a"; put tests/test_x.py "def test_a(): pass"; Q0=$(commit q0)
put src/black/__init__.py "b"; P=$(commit pin)
put src/black/__init__.py "c"; C1=$(commit c1)
G checkout -q -b pyp "$P";  put pyproject.toml "version = 2"; CP=$(commit pyproject)
G checkout -q -b xign "$P"; put .gitattributes "tests/test_x.py export-ignore"; CX=$(commit exportignore)
G checkout -q -b dvg "$Q0"; put src/black/__init__.py "d"; CD=$(commit diverged)
G checkout -q --orphan unrel; G rm -rfq .; put src/black/__init__.py "u"; put pyproject.toml "u"; put tests/test_x.py "u"; CU=$(commit unrelated)
git init -q --bare -b main "$T/gh/psf/black.git"
G push -q "$T/gh/psf/black.git" main pyp xign dvg unrel
git clone -q "$T/gh/psf/black.git" "$T/ref"

cat > "$T/bin/docker" <<'SHIM'
#!/usr/bin/env bash
case "${1:-}" in
  image) printf '%s\n' "${SHIM_ID:-$(tr -d '\r\n ' < "$SHIM_DIGEST")}" ;;
  version|info) echo shim ;;
  *) echo "docker $*" >> "$SHIM_LOG"; exit 99 ;;
esac
SHIM
chmod +x "$T/bin/docker"
export SHIM_DIGEST="$ROOT/docker/IMAGE_DIGEST.txt" SHIM_LOG="$T/shim.log"
export PATH="$T/bin:$PATH"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.file://$T/gh/.insteadOf" GIT_CONFIG_VALUE_0="https://github.com/"
export ACQUIRE_ALLOW_PROTOCOLS=https:file ACQUIRE_TEST_PIN="$P" REVISION_CACHE="$T/cache" BLACK_SRC="$T/ref"
printf 'tests/test_x.py::test_a\n' > "$T/list.txt"
printf -- '--collect-only\n' > "$T/badlist.txt"

PASS=0; FAIL=0; N=0
ok()  { PASS=$((PASS+1)); echo "PASS  $1"; }
bad() { FAIL=$((FAIL+1)); echo "FAIL  $1${2:+: $2}"; }
run() { N=$((N+1)); ID="hostt-$N"; : > "$SHIM_LOG"; OUT=$(bash "$RS" "$ID" "$@" 2>"$T/err"); RC=$?; ERRT=$(cat "$T/err"); }
runid() { ID="$1"; shift; : > "$SHIM_LOG"; OUT=$(bash "$RS" "$ID" "$@" 2>"$T/err"); RC=$?; ERRT=$(cat "$T/err"); }
rc_is()   { if [ "$RC" = "$2" ]; then ok "$1 (exit $RC)"; else bad "$1" "exit $RC, expected $2: $(printf '%s' "$ERRT" | tail -n 1)"; fi; }
err_has() { case "$ERRT" in *"$2"*) ok "$1" ;; *) bad "$1" "stderr lacks '$2'" ;; esac; }
no_docker(){ if [ ! -s "$SHIM_LOG" ]; then ok "$1: no container was started"; else bad "$1: docker was called" "$(head -n 1 "$SHIM_LOG")"; fi; }
no_folder(){ if [ ! -e "runs/$ID" ]; then ok "$1: no run folder created"; else bad "$1: run folder exists"; fi; }
reached_collection() { if grep -q 'staged collect' "$SHIM_LOG"; then ok "$1: reached the collection container"; else bad "$1: collection container not reached"; fi; }
snap() { (cd "$T/ref" && find .git -type f -printf '%p %s %T@\n' | LC_ALL=C sort); }
SNAP0=$(snap); HEAD0=$(git -C "$T/ref" rev-parse HEAD)

# ---- usage errors and early refusals (nothing is created) ----
run; rc_is "no list and no --all" 64
run --all; rc_is "--all without --rev" 64
run --all "$T/list.txt" --rev "$C1"; rc_is "--all together with a list" 64
run "$T/list.txt" --repo-url https://github.com/a/b.git; rc_is "--repo-url without --rev" 64
run "$T/list.txt" --rev ""; rc_is "empty --rev" 64
run "$T/list.txt" --bogus; rc_is "unknown option" 64
run "$T/list.txt" --rev main; rc_is "branch name instead of a SHA" 79
run "$T/list.txt" --rev "${C1:0:7}"; rc_is "abbreviated SHA" 79
runid "../x" "$T/list.txt" --rev "$C1"; rc_is "bad run id" 74
export REVISION_CACHE="$T/c_list"
run "$T/badlist.txt" --rev "$C1"; rc_is "invalid list" 78
if [ ! -e "$T/c_list" ]; then ok "invalid list: stopped before any cache was created"; else bad "invalid list: a cache was created"; fi
run "$T/list.txt" --rev "$C1" --repo-url http://github.com/a/b.git; rc_is "invalid repository URL" 92
no_docker "invalid URL"
export REVISION_CACHE="$T/cache"

# ---- ancestry and availability: stop BEFORE the image check, the run folder, staging and Docker ----
export SHIM_ID=sha256:wrong
run "$T/list.txt" --rev "$CU"; rc_is "unrelated history" 91; err_has "unrelated: message" "unrelated"; no_folder "unrelated"; no_docker "unrelated"
run --all --rev "$CU"; rc_is "unrelated history in --all mode" 91; no_folder "unrelated --all"; no_docker "unrelated --all"
run "$T/list.txt" --rev "$CD"; rc_is "diverged history" 91; err_has "diverged: message" "diverges"; no_folder "diverged"
run "$T/list.txt" --rev 1111111111111111111111111111111111111111; rc_is "commit that exists nowhere" 90; no_folder "unknown commit"; no_docker "unknown commit"
run "$T/list.txt" --rev "$C1"; rc_is "image mismatch is reported after acquisition" 72; no_docker "image mismatch"; no_folder "image mismatch"
unset SHIM_ID

# ---- accepted revisions reach the collection container (the shim then blocks it, so the run stops with 79) ----
run "$T/list.txt" --rev "$C1"
rc_is "descendant, selected mode" 79; err_has "descendant: collection reported" "collection failed"; reached_collection "descendant selected"
for f in acquisition.json acquire_stderr.log tree_files.txt stage_files.txt stage.manifest.txt; do
  if [ -e "runs/$ID/$f" ] || [ -e "runs/$ID.manifest.txt" ]; then ok "descendant: $f present"; else bad "descendant: $f missing"; fi
done
if cmp -s "runs/$ID/tree_files.txt" "runs/$ID/stage_files.txt"; then ok "descendant: staged files equal the commit's tree"; else bad "descendant: file lists differ"; fi
DUP="$ID"
runid "$DUP" "$T/list.txt" --rev "$C1"; rc_is "the same run id again" 73
run --all --rev "$C1"; rc_is "descendant, --all mode (no list file)" 79; reached_collection "descendant --all"
run "$T/list.txt" --rev "$Q0"; rc_is "older commit accepted by default" 79; err_has "older: warning" "OLDER"; reached_collection "older"
run "$T/list.txt" --rev "$CP"
rc_is "pyproject.toml changed: accepted" 79; err_has "pyproject: warning printed" "pyproject.toml DIFFERS"; reached_collection "pyproject change"
for f in pyproject.diff compatibility_check.md; do
  if [ -s "runs/$ID/$f" ]; then ok "pyproject: $f written"; else bad "pyproject: $f missing"; fi
done
run "$T/list.txt" --rev "$CX"
rc_is "export-ignore hides a file from the staged tree" 79; err_has "export-ignore: message" "staged file list differs"; no_docker "export-ignore"

# ---- the in-container script ----
bash "$IC" staged colect 2>"$T/err"; RC=$?; ERRT=$(cat "$T/err")
rc_is "in-container script: unknown action" 81; err_has "unknown action: message" "unknown action"

# ---- the reference clone ----
if [ "$SNAP0" = "$(snap)" ]; then ok "reference clone: no file in .git added, removed or modified"; else bad "reference clone: .git changed"; fi
if [ "$HEAD0" = "$(git -C "$T/ref" rev-parse HEAD)" ]; then ok "reference clone: HEAD unchanged"; else bad "reference clone: HEAD changed"; fi
if [ -z "$(GIT_OPTIONAL_LOCKS=0 git -C "$T/ref" status --porcelain)" ]; then ok "reference clone: working tree clean"; else bad "reference clone: working tree not clean"; fi

echo; echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]