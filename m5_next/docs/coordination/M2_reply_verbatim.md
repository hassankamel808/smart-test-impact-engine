# M2's reply to the six contract questions (verbatim)

Hi, answers to the six points (from junit_to_records.py and the run folders; I checked the counts
below against all nine runs):

1. Canonical format: Yes, with two corrections. Each record also carries schema_version "1.0.0"
   (7164 of 7164), and skip_reason exists only on skipped records (27 = 3 per run), not on the others.
2. started_at / finished_at: Yes, suite-level and identical for every record in a run.
   started_at = the JUnit testsuite timestamp (it carries an explicit +00:00 offset), truncated to
   whole seconds; finished_at = that plus the suite time. meta.json holds separate host-side start
   and end times, taken around docker run, so they differ by a few seconds (run-007: 20:29:24Z in
   meta.json vs 20:29:28Z in the records).
3. error: the converter maps a JUnit <error> element to "error". In pytest that is a setup,
   teardown or collection error, as opposed to a failure inside the test body (<failure> = "failed").
   None occurred in the nine runs, so this mapping is untested on real data.
   If a testcase has both, the converter keeps the worst outcome (error > failed > passed > skipped).
   xfail appears as skipped with a skip_reason; black uses xfail_strict, so an unexpected pass is "failed".
4. Python/pytest versions: Not in the records today, and not in meta.json either. They are implied
   by image_id (Python 3.12.16, pytest 9.2.0). I would keep them out of 1.0.0, because a new field
   needs a new schema version. They can go into 2.0.0 or be looked up from image_id.
5. Uniqueness key: Yes, run_id + test_id is unique within the nine runs (0 duplicate record IDs in
   the reconciliation reports). The run_id values are rep-1..3 (folders run-001..003), v2-1..3
   (run-004..006) and v3-1..3 (run-007..009). Folder names differ from run_id. Nothing enforces
   run_id to be unique across machines, because runs/ is git-ignored, and repeat_index restarts at 1
   in each set.
6. Keeping 1.0.0 and calling your richer draft 2.0.0, with an adapter that writes new files and
   never touches my originals: no objection from my side. My converter keeps emitting 1.0.0 until
   the team decides otherwise. I suggest recording the SHA-256 of the original files. The schema is
   yours, so the final decision is yours and the leader's.

Canonical environment: all nine runs use the same image (sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef)
and commit (0aa7ce6926f097d06e348edf89937d3f770b37f1), with identical outcomes (793 passed, 3 skipped).
The reference runs are 007..009.
- run-001..003: first runs, unrestricted docker run, basic metadata, never edited.
- run-004..006: unrestricted, meta_version 2 (image check, Docker and host metadata).
- run-007..009: run through security/run_restricted.sh (meta_version 3). The reason: a review found
  that the harness bypassed the restricted runner that the threat model describes. It is documented
  in the README (Runs table) and in threat_model.md (Limitations).
The records' config field is identical in all nine runs and does not say whether a run was
restricted. That is recorded only in meta.json (execution_mode "restricted", meta_version 3); runs
001..006 have no execution_mode key. If your adapter needs it, read it from meta.json.
