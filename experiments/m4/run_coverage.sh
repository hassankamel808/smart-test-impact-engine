#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

IMAGE_TAG="black-ref:0aa7ce6"
DIGEST_FILE="../../m2-execution/docker/IMAGE_DIGEST.txt"
OUT="${1:?Usage: run_coverage.sh runs/<name>}"
shift || true

# Validate output directory name
if ! [[ "$OUT" =~ ^runs/[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || [[ "$OUT" == *..* ]]; then
    echo "Output must be runs/<name>" >&2
    exit 75
fi

mkdir -p runs
[ ! -L runs ] || { echo "runs/ cannot be a symlink" >&2; exit 75; }

mkdir "$OUT"
[ ! -L "$OUT" ] || { echo "Output directory cannot be a symlink" >&2; exit 75; }

ROOT=$(cd runs && pwd -P)
REAL=$(cd "$OUT" && pwd -P)
[ "$(dirname "$REAL")" = "$ROOT" ] || {
    echo "Output directory escapes runs/" >&2
    exit 75
}

# Verify Member 2's exact image
[ -s "$DIGEST_FILE" ] || { echo "Missing image digest" >&2; exit 71; }

EXPECTED_ID=$(tr -d '\r\n ' < "$DIGEST_FILE")
ACTUAL_ID=$(docker image inspect --format='{{.Id}}' "$IMAGE_TAG" 2>/dev/null || true)

if [ "$ACTUAL_ID" != "$EXPECTED_ID" ]; then
    echo "IMAGE MISMATCH. Refusing to run." >&2
    exit 72
fi

echo "Verified image: $ACTUAL_ID"
echo "Starting serial M4 coverage collection..."

docker run --rm --pull=never \
    --user 10001:10001 \
    --cap-drop ALL \
    --security-opt no-new-privileges \
    --network none \
    --memory 2g --memory-swap 2g \
    --cpus 2 \
    --pids-limit 512 \
    --read-only \
    --tmpfs /tmp:rw,size=256m \
    -v "$PWD:/m4:ro" \
    -v "$PWD/$OUT:/out" \
    "$IMAGE_TAG" \
    python -c 'import sys, pytest; sys.path.insert(0, "/m4"); from coverage_plugin import PerTestCoverage; raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider"], plugins=[PerTestCoverage()]))'
