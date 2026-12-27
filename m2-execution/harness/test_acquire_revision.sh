#!/usr/bin/env bash
# Tests for harness/acquire_revision.sh. Local repositories only (no network): an "official" repository and a
# "fork" are bare repositories in a temporary directory, and git rewrites https://github.com/ to them.
# Usage, from m2-execution/ in WSL or Linux:  bash harness/test_acquire_revision.sh
set -uo pipefail
cd "$(dirname "$0")/.."
ACQ="$PWD/harness/acquire_revision.sh"
[ -f "$ACQ" ] || { echo "missing $ACQ" >&2; exit 2; }
T=$(mktemp -d "${TMPDIR:-/tmp}/acqtest.XXXXXX")
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/r" "$T/gh/psf" "$T/gh/forkowner"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

# ---------- synthetic history ----------
W="$T/w"; git init -q "$W"
G() { git -C "$W" "$@"; }
put() { printf '%s\n' "$2" > "$W/$1"; }
commit() { G add -A; G commit -q -m "$1"; G rev-parse HEAD; }
G checkout -q -b main
mkdir -p "$W/src/black"
put pyproject.toml "version = 1"; put src/black/__init__.py "a";  C1=$(commit c1)
put src/black/__init__.py "b";  PIN=$(commit pin)
put src/black/__init__.py "c";  C3=$(commit c3)
G checkout -q -b pyproject "$PIN"; put pyproject.toml "version = 2"; C4=$(commit c4)
G checkout -q -b diverged "$C1";   put src/black/__init__.py "d";   D1=$(commit d1)
G checkout -q --orphan unrelated;  G rm -rfq . ; put other.txt "x"; U1=$(commit u1)
git init -q --bare "$T/gh/psf/black.git"
git --git-dir="$T/gh/psf/black.git" symbolic-ref HEAD refs/heads/main
G push -q "$T/gh/psf/black.git" main pyproject diverged unrelated
git clone -q --bare "$T/gh/psf/black.git" "$T/gh/forkowner/black.git"
G checkout -q main; put src/black/__init__.py "fork"; F1=$(commit fork-only)
G push -q "$T/gh/forkowner/black.git" main:forkbranch
git clone -q "$T/gh/psf/black.git" "$T/ref"          # stands in for the reference clone

export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.file://$T/gh/.insteadOf" GIT_CONFIG_VALUE_0="https://github.com/"
export ACQUIRE_ALLOW_PROTOCOLS=https:file ACQUIRE_TEST_PIN="$PIN" REVISION_CACHE="$T/cache" BLACK_SRC="$T/ref"

# ---------- helpers ----------
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); echo "PASS  $1"; }
bad() { FAIL=$((FAIL+1)); echo "FAIL  $1${2:+: $2}"; }
XENV=()
run() { OUT=$(env ${XENV[@]+"${XENV[@]}"} bash "$ACQ" "$@" 2>"$T/err"); RC=$?; ERRTXT=$(cat "$T/err"); }
rc_is()  { if [ "$RC" = "$2" ]; then ok "$1 (exit $RC)"; else bad "$1" "exit $RC, expected $2: $(printf '%s' "$ERRTXT" | tail -n 1)"; fi; }
err_has(){ case "$ERRTXT" in *"$2"*) ok "$1" ;; *) bad "$1" "stderr lacks '$2'" ;; esac; }
rep_has(){ if grep -qF -- "$3" "$T/r/$2.json" 2>/dev/null; then ok "$1"; else bad "$1" "report $2 lacks $3"; fi; }
cache_has(){ if git --git-dir="$1/.git" rev-parse -q --verify "refs/revisions/$2^{commit}" >/dev/null 2>&1; then ok "$3"; else bad "$3"; fi; }
snap() { (cd "$T/ref" && find .git -type f -printf '%p %s %T@\n' | LC_ALL=C sort); }
SNAP_BEFORE=$(snap); HEAD_BEFORE=$(git -C "$T/ref" rev-parse HEAD)

# ---------- success paths (shared cache) ----------
run "$C3" --report "$T/r/c3.json"
rc_is "descendant commit on the official repository" 0
if [ "$OUT" = "$(cd "$T/cache" && pwd -P)" ]; then ok "stdout is exactly the cache path"; else bad "stdout is exactly the cache path" "got '$OUT'"; fi
rep_has "report: source official" c3 '"source": "official"'
rep_has "report: relation descendant" c3 '"relation": "descendant"'
rep_has "report: one commit on top of the pin" c3 '"commits_between": 1'
rep_has "report: pyproject unchanged" c3 '"pyproject_changed": false'
rep_has "report: pin override is recorded" c3 '"pin_overridden": true'
cache_has "$T/cache" "$C3" "cache: the commit has its protecting ref"
cache_has "$T/cache" "$PIN" "cache: the pinned commit was acquired too"

XENV=("GIT_CONFIG_VALUE_0=file://$T/nowhere/")
run "$C3" --report "$T/r/c3b.json"
rc_is "the same commit again needs no network" 0
rep_has "report: source cache" c3b '"source": "cache"'
XENV=()

run "$PIN" --report "$T/r/pin.json"
rc_is "the pinned commit itself" 0
rep_has "pin: relation descendant (equal)" pin '"relation": "descendant"'
rep_has "pin: zero commits between" pin '"commits_between": 0'

run "$C4" --report "$T/r/c4.json"
rc_is "pyproject.toml changed: accepted, not refused" 0
err_has "pyproject change prints a warning" "WARNING"
err_has "the warning names the file" "pyproject.toml"
rep_has "report: pyproject changed" c4 '"pyproject_changed": true'
rep_has "report: diff hash recorded" c4 '"pyproject_diff_sha256": "'
if [ -s "$T/r/c4.json.pyproject.diff" ]; then ok "the diff is saved next to the report"; else bad "the diff is saved next to the report"; fi

# ---------- ancestry ----------
run "$C1"; rc_is "older commit is refused by default" 91; err_has "message says older" "OLDER"
run "$C1" --allow-older --report "$T/r/c1.json"; rc_is "older commit accepted with --allow-older" 0
rep_has "report: relation older" c1 '"relation": "older"'
run "$D1" --allow-older; rc_is "diverged history is refused even with --allow-older" 91
err_has "message says not a descendant" "not a descendant"
run "$U1"; rc_is "unrelated history is refused" 91; err_has "message says unrelated" "unrelated"

# ---------- forks ----------
run "$F1"; rc_is "fork-only commit without a URL" 90; err_has "message asks for --repo-url" "--repo-url"
run "$F1" --repo-url https://github.com/forkowner/black.git --report "$T/r/f1.json"
rc_is "fork-only commit with the fork URL" 0
rep_has "report: source fork" f1 '"source": "fork"'
rep_has "report: fork URL recorded" f1 '"url": "https://github.com/forkowner/black.git"'
run "$F1" --repo-url https://github.com/nobody/black.git --report "$T/r/f1b.json"
rc_is "a cached commit is served from the cache even with a wrong URL (documented behaviour)" 0
rep_has "report: source cache" f1b '"source": "cache"'

# ---------- failures with fresh caches ----------
XENV=("REVISION_CACHE=$T/c_fail")
run "$F1" --repo-url https://github.com/nobody/black.git; rc_is "fork-only commit, wrong fork URL" 90
run 1111111111111111111111111111111111111111; rc_is "commit that exists nowhere" 90; err_has "message names the official repository" "official repository"
XENV=("REVISION_CACHE=$T/c_off")
run "$C3" --repo-url https://github.com/forkowner/black.git --report "$T/r/offpref.json"
rc_is "fork URL given but the commit is on the official repository" 0
rep_has "report: the official repository was used" offpref '"source": "official"'
XENV=("REVISION_CACHE=$T/c_nopin" "ACQUIRE_TEST_PIN=$(printf '2%.0s' {1..40})")
run "$C3"; rc_is "the pinned commit cannot be obtained" 93

# ---------- input validation ----------
XENV=("REVISION_CACHE=$T/c_url")
for u in "http://github.com/forkowner/black.git" "file://$T/gh/forkowner/black.git" "https://user:pw@github.com/forkowner/black.git" \
         "https://example.com/forkowner/black.git" "https://github.com/../black.git" "https://github.com/forkowner/.." \
         "https://github.com/forkowner/black.git/extra" "https://github.com/forkowner" "ext::sh -c id" ""; do
  run "$C3" --repo-url "$u"; rc_is "invalid repository URL refused: '${u:0:45}'" 92
done
if [ ! -e "$T/c_url" ]; then ok "no cache is created for invalid input"; else bad "no cache is created for invalid input"; fi
XENV=("REVISION_CACHE=$T/c_sha")
for s in 0aa7ce6 "$(printf 'A%.0s' {1..40})" "${C3:0:39}" "${C3}0" "--help" "main"; do
  run "$s"; rc_is "invalid revision refused: '${s:0:20}'" 79
done
run; rc_is "no arguments" 64
run "$C3" --bogus; rc_is "unknown option" 64
run "$C3" --repo-url; rc_is "--repo-url without a value" 64
run "$C3" --report "$T/r/c3.json"; rc_is "--report with an existing file" 64

# ---------- cache safety ----------
mkdir -p "$T/elsewhere"; ln -s "$T/elsewhere" "$T/cache_link"
XENV=("REVISION_CACHE=$T/cache_link"); run "$C3"; rc_is "cache path is a symlink" 93
XENV=("REVISION_CACHE=$T/ref");        run "$C3"; rc_is "cache is the reference clone itself" 93
XENV=("REVISION_CACHE=$T/ref/work/revisions"); run "$C3"; rc_is "cache inside the reference clone" 93
if [ ! -e "$T/ref/work" ]; then ok "nothing was created inside the reference clone"; else bad "nothing was created inside the reference clone"; fi
mkdir "$T/plain"; XENV=("REVISION_CACHE=$T/plain"); run "$C3"; rc_is "cache path is a plain directory, not a repository" 93

# ---------- no hooks from templates ----------
mkdir -p "$T/tpl/hooks"
printf '#!/bin/sh\ntouch "%s"\n' "$T/hook_ran" > "$T/tpl/hooks/reference-transaction"; chmod +x "$T/tpl/hooks/reference-transaction"
XENV=("REVISION_CACHE=$T/c_hook" "GIT_CONFIG_COUNT=2" "GIT_CONFIG_KEY_1=init.templateDir" "GIT_CONFIG_VALUE_1=$T/tpl")
run "$C3"; rc_is "acquisition with a hostile init.templateDir configured" 0
if [ ! -e "$T/hook_ran" ]; then ok "no template hook ran"; else bad "no template hook ran"; fi
if [ ! -e "$T/c_hook/.git/hooks/reference-transaction" ]; then ok "no template was copied into the cache"; else bad "no template was copied into the cache"; fi
XENV=()

# ---------- the reference clone ----------
SNAP_AFTER=$(snap)
if [ "$SNAP_BEFORE" = "$SNAP_AFTER" ]; then ok "reference clone: no file in .git added, removed or modified"; else bad "reference clone: .git changed"; fi
if [ "$HEAD_BEFORE" = "$(git -C "$T/ref" rev-parse HEAD)" ]; then ok "reference clone: HEAD unchanged"; else bad "reference clone: HEAD changed"; fi
if [ -z "$(GIT_OPTIONAL_LOCKS=0 git -C "$T/ref" status --porcelain)" ]; then ok "reference clone: working tree clean"; else bad "reference clone: working tree not clean"; fi

echo; echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]