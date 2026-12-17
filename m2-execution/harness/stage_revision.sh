#!/usr/bin/env bash
# Usage: bash harness/stage_revision.sh <40-hex-sha> <dest_dir>
# Stages one historical Black revision with `git archive` (no checkout, no hooks, no .git).
# Reads the reference clone $BLACK_SRC (default upstream/black) and never modifies it.
# Writes <dest_dir>.manifest.txt and prints the tree hash. Exit 79 on any problem.
set -euo pipefail
PIN=0aa7ce6926f097d06e348edf89937d3f770b37f1
SHA="${1:?usage: stage_revision.sh <40-hex-sha> <dest_dir>}"
DEST="${2:?usage: stage_revision.sh <40-hex-sha> <dest_dir>}"
BLACK_SRC="${BLACK_SRC:-upstream/black}"
fail() { echo "stage_revision: $*" >&2; exit 79; }

[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || fail "revision must be a full 40-character lowercase hex SHA (no branch or tag names)"
TOP=$(git -C "$BLACK_SRC" rev-parse --show-toplevel 2>/dev/null || true)
{ [ -n "$TOP" ] && [ "$(cd "$BLACK_SRC" && pwd -P)" = "$(cd "$TOP" && pwd -P)" ]; } \
  || fail "reference clone not found, or not the root of its own git repository: $BLACK_SRC (set BLACK_SRC)"
git -C "$BLACK_SRC" cat-file -e "${SHA}^{commit}" 2>/dev/null || fail "commit $SHA is not in $BLACK_SRC (fetch it there first)"
{ [ ! -e "$DEST" ] && [ ! -L "$DEST" ]; } || fail "$DEST already exists"
mkdir -p "$DEST"
if ! git -C "$BLACK_SRC" archive --format=tar "$SHA" | tar -x -f - -C "$DEST" --no-same-owner --no-same-permissions; then
  fail "git archive or tar failed"
fi

LINKS=$(find "$DEST" -type l | head -n 3)
[ -z "$LINKS" ] || fail "revision contains symlinks, refusing: $LINKS"
for f in pyproject.toml src/black/__init__.py; do
  [ -f "$DEST/$f" ] || fail "missing $f: unsupported layout"
done
[ -d "$DEST/tests" ] || fail "missing tests/ directory"
printf 'version = "0.0.0+staged.%s"\n' "${SHA:0:7}" > "$DEST/src/_black_version.py"

TREE=$(cd "$DEST" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
FILES=$(find "$DEST" -type f | wc -l | tr -d ' ')
PYDIFF=""
if git -C "$BLACK_SRC" cat-file -e "${PIN}^{commit}" 2>/dev/null; then
  PYDIFF=$(git -C "$BLACK_SRC" diff --stat "$PIN" "$SHA" -- pyproject.toml 2>/dev/null || true)
  if [ -z "$PYDIFF" ]; then DEPS="pyproject.toml identical to the pinned revision"
  else DEPS="pyproject.toml DIFFERS from the pinned revision: the locked dependencies may not fit"; fi
else
  DEPS="unknown (pinned commit not in the reference clone)"
fi
{
  echo "revision: $SHA"
  echo "pinned_revision: $PIN"
  echo "source: git archive from $BLACK_SRC"
  echo "files: $FILES"
  echo "tree_sha256: $TREE"
  echo "generated: src/_black_version.py (version 0.0.0+staged.${SHA:0:7})"
  echo "dependencies: $DEPS"
  if [ -n "$PYDIFF" ]; then echo "$PYDIFF"; fi
} > "$DEST.manifest.txt"
echo "$TREE"