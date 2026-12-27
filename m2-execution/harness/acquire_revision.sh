#!/usr/bin/env bash
# Usage: bash harness/acquire_revision.sh <40-hex-sha> [--repo-url https://github.com/<owner>/<repo>[.git]] [--allow-older] [--report <file>]
# Obtains one commit into a PRIVATE cache repository (default work/revisions, override: REVISION_CACHE).
# The reference clone ($BLACK_SRC, default upstream/black) is never written to, and is only compared by path.
# Order: the cache itself, then the official repository, then --repo-url (a fork). Public repositories only.
# stdout: the cache path (one line). Everything else goes to stderr.
# Test-only environment variables: ACQUIRE_TEST_PIN (another pinned commit; recorded in the report),
#   ACQUIRE_ALLOW_PROTOCOLS (default "https").
# Exit: 0 ok | 64 usage | 79 bad SHA | 90 commit could not be obtained
#       91 not a descendant of the pinned commit | 92 invalid repository URL | 93 cache problem
set -euo pipefail
cd "$(dirname "$0")/.."

PIN="${ACQUIRE_TEST_PIN:-0aa7ce6926f097d06e348edf89937d3f770b37f1}"
OFFICIAL_URL="https://github.com/psf/black.git"
CACHE="${REVISION_CACHE:-work/revisions}"
REFERENCE="${BLACK_SRC:-upstream/black}"
USAGE="usage: bash harness/acquire_revision.sh <40-hex-sha> [--repo-url https://github.com/<owner>/<repo>.git] [--allow-older] [--report <file>]"
die()  { local code="$1"; shift; echo "acquire_revision: $*" >&2; exit "$code"; }
warn() { echo "acquire_revision: WARNING: $*" >&2; }
info() { echo "acquire_revision: $*" >&2; }

[ $# -ge 1 ] || die 64 "$USAGE"
SHA="$1"; shift
REPO_URL=""; REPO_URL_SET=false; ALLOW_OLDER=false; REPORT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --repo-url)    [ $# -ge 2 ] || die 64 "--repo-url needs a value"; REPO_URL="$2"; REPO_URL_SET=true; shift 2 ;;
    --allow-older) ALLOW_OLDER=true; shift ;;
    --report)      [ $# -ge 2 ] || die 64 "--report needs a value"; REPORT="$2"; shift 2 ;;
    *) die 64 "unknown argument: $1. $USAGE" ;;
  esac
done

[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || die 79 "the revision must be a full 40-character lowercase hex SHA (no branch, tag or abbreviation): $SHA"
[[ "$PIN" =~ ^[0-9a-f]{40}$ ]] || die 64 "invalid pinned commit"

valid_url() {
  local u="$1" o r
  [[ "$u" =~ ^https://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)$ ]] || return 1
  o="${BASH_REMATCH[1]}"; r="${BASH_REMATCH[2]%.git}"
  [ -n "$r" ] && [ "$o" != "." ] && [ "$o" != ".." ] && [ "$r" != "." ] && [ "$r" != ".." ]
}
if $REPO_URL_SET; then
  valid_url "$REPO_URL" || die 92 "invalid repository URL. Only https://github.com/<owner>/<repo>[.git] is accepted."
fi
if [ -n "$REPORT" ]; then
  { [ ! -e "$REPORT" ] && [ ! -L "$REPORT" ]; } || die 64 "report file already exists: $REPORT"
  [ -d "$(dirname "$REPORT")" ] || die 64 "report directory does not exist: $(dirname "$REPORT")"
fi

unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_COMMON_DIR GIT_NAMESPACE
export GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never GIT_ALLOW_PROTOCOL="${ACQUIRE_ALLOW_PROTOCOLS:-https}"

# ---- cache location: checked BEFORE anything is created ----
[ ! -L "$CACHE" ] || die 93 "the cache path is a symlink: $CACHE"
CACHE_ABS=$(realpath -m -- "$CACHE")
if [ -e "$REFERENCE" ]; then
  REF_ABS=$(realpath -- "$REFERENCE")
  case "$CACHE_ABS/" in "$REF_ABS/"*) die 93 "the cache must not be, or be inside, the reference clone ($REF_ABS)" ;; esac
  case "$REF_ABS/" in "$CACHE_ABS/"*) die 93 "the reference clone must not be inside the cache" ;; esac
fi
if [ -e "$CACHE" ]; then
  [ -d "$CACHE" ] || die 93 "the cache path is not a directory: $CACHE"
else
  mkdir -p "$(dirname "$CACHE")"
  git init -q --template= "$CACHE" || die 93 "cannot create the cache repository at $CACHE"
fi
CACHE_REAL=$(cd "$CACHE" && pwd -P)
TOP=$(git -C "$CACHE_REAL" rev-parse --show-toplevel 2>/dev/null || true)
{ [ -n "$TOP" ] && [ "$(cd "$TOP" && pwd -P)" = "$CACHE_REAL" ]; } || die 93 "$CACHE is not the root of a git repository"

cg() { git -C "$CACHE_REAL" -c gc.auto=0 -c core.hooksPath=/dev/null -c credential.helper= "$@"; }
ERR=$(mktemp "${TMPDIR:-/tmp}/acquire.XXXXXX"); trap 'rm -f "$ERR"' EXIT
have_obj() { cg cat-file -e "$1^{commit}" >/dev/null 2>&1; }
have_ref() { cg rev-parse -q --verify "refs/revisions/$1^{commit}" >/dev/null 2>&1; }
try_fetch() {   # <url> <sha>
  if cg -c fetch.fsckObjects=true -c transfer.fsckObjects=true -c protocol.version=2 \
        fetch --quiet --no-tags --no-recurse-submodules "$1" "$2" 2> "$ERR"; then
    have_obj "$2"
  else
    return 1
  fi
}

SRC_KIND=""; SRC_URL=""; OFF_ERR=""; FORK_ERR=""
ensure_commit() {   # <sha> [fork-url]
  local sha="$1" fork="${2:-}"
  SRC_KIND=""; SRC_URL=""; OFF_ERR=""; FORK_ERR=""
  if have_obj "$sha"; then
    have_ref "$sha" || cg update-ref "refs/revisions/$sha" "$sha" || return 1
    SRC_KIND=cache
    return 0
  fi
  if try_fetch "$OFFICIAL_URL" "$sha"; then
    SRC_KIND=official; SRC_URL="$OFFICIAL_URL"
  else
    OFF_ERR=$(tr '\n' ' ' < "$ERR" | cut -c1-300)
    if [ -n "$fork" ] && try_fetch "$fork" "$sha"; then
      SRC_KIND=fork; SRC_URL="$fork"
    else
      if [ -n "$fork" ]; then FORK_ERR=$(tr '\n' ' ' < "$ERR" | cut -c1-300); fi
      return 1
    fi
  fi
  cg update-ref "refs/revisions/$sha" "$sha" || return 1
}

ensure_commit "$PIN" "" || die 93 "the pinned commit could not be obtained (needed for the ancestry check): ${OFF_ERR:-no answer}"
if [ "$SHA" = "$PIN" ]; then
  TARGET_KIND="$SRC_KIND"; TARGET_URL="$SRC_URL"
else
  ensure_commit "$SHA" "$REPO_URL" || {
    msg="commit $SHA could not be obtained.
  official repository ($OFFICIAL_URL): ${OFF_ERR:-no answer}"
    if [ -n "$REPO_URL" ]; then msg="$msg
  fork ($REPO_URL): ${FORK_ERR:-no answer}"; fi
    msg="$msg
A commit hash does not identify a repository. If this commit lives in a fork, pass the fork's clone URL:
  --repo-url https://github.com/<owner>/<repo>.git   (public repositories only)
A misspelled, missing or private repository gives the same kind of error (GitHub asks for credentials, and prompts are disabled)."
    die 90 "$msg"
  }
  TARGET_KIND="$SRC_KIND"; TARGET_URL="$SRC_URL"
fi

# ---- relation to the pinned commit ----
rc=0; cg merge-base --is-ancestor "$PIN" "$SHA" || rc=$?
case "$rc" in
  0) REL=descendant ;;
  1) rc2=0; cg merge-base --is-ancestor "$SHA" "$PIN" || rc2=$?
     case "$rc2" in 0) REL=older ;; 1) REL=diverged ;; *) die 93 "cannot compare $SHA with the pinned commit" ;; esac ;;
  *) die 93 "cannot compare $SHA with the pinned commit" ;;
esac
MB=$(cg merge-base "$PIN" "$SHA" 2>/dev/null || true)
case "$REL" in
  descendant) BETWEEN=$(cg rev-list --count "$PIN..$SHA") ;;
  older)      BETWEEN=$(cg rev-list --count "$SHA..$PIN") ;;
  diverged)   BETWEEN=$(cg rev-list --count "$PIN..$SHA") ;;
esac
case "$REL" in
  descendant) ;;
  older)
    warn "commit is $BETWEEN commit(s) OLDER than the pinned commit (an ancestor of it). Accepted: historical commits are allowed by default. Their tests and dependencies may differ from the pin." ;;
  diverged)
    if [ -z "$MB" ]; then
      die 91 "commit $SHA is not a descendant of the pinned commit and shares no history with it (unrelated repository history). Refusing."
    else
      die 91 "commit $SHA is not a descendant of the pinned commit: its history diverges from the pin at $MB. Refusing."
    fi ;;
esac

# ---- pyproject.toml: warn, never refuse ----
rc=0; cg diff --quiet --no-ext-diff --no-textconv "$PIN" "$SHA" -- pyproject.toml || rc=$?
case "$rc" in 0) PYCH=false ;; 1) PYCH=true ;; *) die 93 "cannot compare pyproject.toml" ;; esac
DIFF_SHA_JSON=null
if $PYCH; then
  DIFF_TXT=$(cg diff --no-ext-diff --no-textconv "$PIN" "$SHA" -- pyproject.toml)
  if [ -n "$REPORT" ]; then
    printf '%s\n' "$DIFF_TXT" > "$REPORT.pyproject.diff"
    DIFF_SHA_JSON="\"$(sha256sum "$REPORT.pyproject.diff" | cut -d' ' -f1)\""
  fi
  warn "pyproject.toml DIFFERS from the pinned commit. Not a refusal, but results must not be trusted until a manual compatibility check is done."
  { echo "  The image holds the packages locked for the pin (docker/requirements.lock), and pytest runs with this file's settings."
    echo "  Check by hand: (1) dependency and requires-python lines against docker/requirements.lock and the image's Python 3.12;"
    echo "  (2) [tool.pytest.ini_options] and filterwarnings, which change how every test runs; (3) the build system."
    echo "  Changes:"
    printf '%s\n' "$DIFF_TXT" | sed -n '1,60p' | sed 's/^/    /'
  } >&2
fi

info "commit $SHA: source=$TARGET_KIND relation=$REL commits_between=$BETWEEN pyproject_changed=$PYCH"

jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
if [ -n "$REPORT" ]; then
  {
    printf '{\n'
    printf ' "report_version": 1,\n'
    printf ' "sha": "%s",\n' "$SHA"
    printf ' "pin": "%s",\n' "$PIN"
    printf ' "pin_overridden": %s,\n' "$([ -n "${ACQUIRE_TEST_PIN:-}" ] && echo true || echo false)"
    printf ' "source": "%s",\n' "$TARGET_KIND"
    printf ' "url": "%s",\n' "$(jesc "$TARGET_URL")"
    printf ' "relation": "%s",\n' "$REL"
    printf ' "commits_between": %s,\n' "$BETWEEN"
    printf ' "pyproject_changed": %s,\n' "$PYCH"
    printf ' "pyproject_diff_sha256": %s,\n' "$DIFF_SHA_JSON"
    printf ' "cache": "%s",\n' "$(jesc "$CACHE_REAL")"
    printf ' "acquired_at": "%s",\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf ' "git_version": "%s"\n' "$(git --version | sed 's/"//g')"
    printf '}\n'
  } > "$REPORT"
fi
printf '%s\n' "$CACHE_REAL"