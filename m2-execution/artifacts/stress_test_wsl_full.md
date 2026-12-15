# Resource-limit stress test

- Date (UTC): 20261209T215525Z
- Image: black-ref:0aa7ce6, ID sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef
- Docker server 29.9.3, VM memory 4919 MB, VM CPUs 8
- Flags (from security/run_restricted.sh): --memory 2g --memory-swap 2g --cpus 2 --pids-limit 512 --tmpfs /tmp:256m
- Each probe ran in its own container with a hard cap.

| Probe | Result | Detail |
|---|---|---|
| tmp | PASS | 256 MB written before the error (limit 256, cap 320); OSError: [Errno 28] No space left on device |
| pids | PASS | 511 processes spawned before fork failed (limit 512, cap 1200); BlockingIOError: [Errno 11] Resource temporarily unavailable |
| cpu | PASS | 4 busy workers used 2.02 CPUs on average (limit 2, tolerance 20%) |
| mem | PASS | exit 137, last completed allocation 2016 MB (limit 2048, cap 3072) |

Raw results:
```
tmp: exit 0, data {"probe": "tmp", "result": "limit_hit", "written_mb": 256, "error": "OSError: [Errno 28] No space left on device"}, last_mb None, dir runs/stress-tmp-20261209T215525Z
pids: exit 0, data {"probe": "pids", "result": "limit_hit", "spawned": 511, "error": "BlockingIOError: [Errno 11] Resource temporarily unavailable"}, last_mb None, dir runs/stress-pids-20261209T215525Z
cpu: exit 0, data {"probe": "cpu", "workers": 4, "wall_s": 6.02, "cpu_s": 12.15, "effective_cpus": 2.02, "visible_cpus": 8}, last_mb None, dir runs/stress-cpu-20261209T215525Z
mem: exit 137, data null, last_mb 2016, dir runs/stress-mem-20261209T215525Z
```

Not tested: filling the writable /out mount (it would fill the host disk; documented residual risk),
a wall-clock limit per run (the harness has none), and kernel-level exploits.
PASS means the limit was enforced here, with bounded probes. It is not a claim that all exhaustion is mitigated.
