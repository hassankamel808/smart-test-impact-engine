#!/usr/bin/env bash
# Verify that a revision image really derives from the pinned M2 image and holds the right source.
#
# Usage: bash verify_lineage.sh BLACK_CLONE FULL_REVISION_SHA IMAGE [BASE_IMAGE [BASE_IMAGE_ID]]
# BASE_IMAGE_ID is the ID the base must have; by default the M2 pin.
# Prints one CSV row: revision,image_id,base_image_id,base_layers,added_layers,source_files,result
# Exits 78 when a check fails: base image ID, layer prefix, revision label, or source content.
set -euo pipefail
black=${1:?Black clone}; sha=${2:?revision}; image=${3:?image}; base=${4:-black-ref:0aa7ce6}
here=$(cd "$(dirname "$0")" && pwd)
pin=${5:-$(tr -d '\r\n ' < "$here/../../../m2-execution/docker/IMAGE_DIGEST.txt")}
fail() { echo "lineage check failed for $image: $1" >&2; exit 78; }

[[ "$(docker image inspect --format '{{.Id}}' "$base")" == "$pin" ]] || fail "$base is not the pinned base $pin"
layers() { docker image inspect --format '{{range .RootFS.Layers}}{{println .}}{{end}}' "$1" | sed '/^$/d'; }
base_layers=$(layers "$base"); image_layers=$(layers "$image")
base_count=$(wc -l <<<"$base_layers"); image_count=$(wc -l <<<"$image_layers")
[[ $image_count -gt $base_count && "$(head -n "$base_count" <<<"$image_layers")" == "$base_layers" ]] \
  || fail "its first layers are not the base image's layers"
[[ "$(docker image inspect --format '{{index .Config.Labels "org.smart-test-impact.black-revision"}}' "$image")" == "$sha" ]] \
  || fail "revision label is not $sha"

# Every file committed at the revision must be in /app with the same content.
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/source"; git -C "$black" archive "$sha" | tar -x -C "$work/source"
(cd "$work/source" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$work/expected"
docker run --rm -i --pull=never --network none --read-only "$image" \
  sh -c 'cd /app && sha256sum -c --quiet -' < "$work/expected" >&2 || fail "/app differs from git archive $sha"
echo "$sha,$(docker image inspect --format '{{.Id}}' "$image"),$pin,$base_count,$((image_count - base_count)),$(wc -l < "$work/expected"),verified"
