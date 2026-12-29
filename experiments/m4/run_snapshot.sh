#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
output=${1:?Usage: bash run_snapshot.sh path-to-new-snapshot-directory}
m2=../../m2-execution/docker
image=black-ref:0aa7ce6
commit=0aa7ce6926f097d06e348edf89937d3f770b37f1
digest=$(cat "$m2/IMAGE_DIGEST.txt")
command -v docker >/dev/null || { echo "Docker is required" >&2; exit 69; }
actual=$(docker image inspect --format '{{.Id}}' "$image")
[[ "$actual" == "$digest" ]] || { echo "M2 image ID mismatch" >&2; exit 72; }
mkdir "$output"
chmod 1777 "$output"
destination=$(cd "$output" && pwd -P)

docker run --rm --pull=never --platform linux/amd64     --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges     --network none --memory 2g --memory-swap 2g --cpus 2 --pids-limit 512     --read-only --tmpfs /tmp:rw,size=256m     --env COVERAGE_CORE=ctrace     -v "$PWD:/m4:ro"     -v "$destination:/out"     "$actual" python /m4/collect_snapshot.py run psf/black "$commit" "$image" "$digest"
