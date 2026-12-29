#!/usr/bin/env bash
# Full-suite reference at each fix's head (no coverage, no testmon) for M5's miss analysis.
# Parent outcomes are already in revision-data/snapshots/<parent>/test-results.json.
#
# Usage: bash experiments/m4/revision-pipeline/run_head_full_suite.sh [--only fix-5666]
#        bash experiments/m4/revision-pipeline/run_head_full_suite.sh --pair FIX_ID HEAD_SHA
# Writes revision-data/full-suite/<head sha>/{junit.xml,pytest.log,run.json,outcomes.csv}.
# Needs the revision images built by run_revisions.sh. Re-running skips finished heads.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
M4=$(cd "$HERE/.." && pwd)
DATA=${M4_REVISION_DATA:-$M4/revision-data}
ONLY=${2:-}
[[ ${1:-} == --only ]] || ONLY=""
read -ra PYTEST_ARGS <<<"${M4_PYTEST_ARGS:-}"  # set by run_revision.py for projects other than Black
log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

RUN_LIMITS=(--rm --pull=never --platform linux/amd64 --user 10001:10001 --cap-drop ALL
            --security-opt no-new-privileges --network none --memory 2g --memory-swap 2g
            --cpus 2 --pids-limit 512 --read-only --tmpfs /tmp:rw,size=256m)

rows() {
  if [[ ${1:-} == --pair ]]; then echo "${2:?fix id},,,,${3:?head sha},"
  else tail -n +2 "$M4/stage-d-handoff/fix_shas.csv"; fi
}
rows "$@" | while IFS=, read -r fix _ _ _ head _; do
  [[ -z $ONLY || $fix == "$ONLY" ]] || continue
  out=$DATA/full-suite/$head
  [[ -f $out/run.json ]] && { log "$fix head ${head:0:12}: already done"; continue; }
  mkdir -p "$out"; chmod 1777 "$out"
  image="${M4_IMAGE_REPO:-black-rev}:${head:0:12}"
  log "$fix head ${head:0:12}: full suite in $image"
  start=$(date +%s.%N)
  set +e
  docker run "${RUN_LIMITS[@]}" -v "$out:/out" "$image" \
    pytest -p no:cacheprovider --junitxml=/out/junit.xml -q "${PYTEST_ARGS[@]}" > "$out/pytest.log" 2>&1
  status=$?
  set -e
  end=$(date +%s.%N)
  python3 - "$out" "$status" "$start" "$end" "$image" "$(docker image inspect --format '{{.Id}}' "$image")" "$fix" "$head" "${PYTEST_ARGS[@]}" <<'PY'
import csv, json, sys, xml.etree.ElementTree as ET
out, status, start, end, image, image_id, fix, head, *extra = sys.argv[1:]
rows = []
for case in ET.parse(f"{out}/junit.xml").iter("testcase"):
    cls, name = case.get("classname", ""), case.get("name", "")
    outcome = "passed"
    for child in case:
        if child.tag in ("failure", "error"):
            outcome = "failed"
        elif child.tag == "skipped" and outcome == "passed":
            outcome = "skipped"
    rows.append((cls, name, outcome, case.get("time", "")))
with open(f"{out}/outcomes.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["junit_classname", "junit_name", "outcome", "seconds"]); w.writerows(rows)
counts = {k: sum(r[2] == k for r in rows) for k in ("passed", "failed", "skipped")}
json.dump({"fix_id": fix, "head_commit": head, "image": image, "image_id": image_id,
           "command": " ".join(["pytest -p no:cacheprovider --junitxml=/out/junit.xml -q", *extra]),
           "exit_status": int(status), "wall_seconds": round(float(end) - float(start), 3),
           "testcases": len(rows), "outcomes": counts}, open(f"{out}/run.json", "w"), indent=2)
print(json.dumps(counts))
PY
  [[ $status == 0 || $status == 1 ]] || { echo "pytest error ($status) at $head" >&2; exit 70; }
done
