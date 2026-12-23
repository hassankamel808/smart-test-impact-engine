# Independent Teammate Verification of M2 Pinned Docker Image (`black-ref:0aa7ce6`)

- Verified by: Member 5 (Omar), independent host (Windows 11 Pro + Docker Desktop `29.10.2`, `overlayfs`, WSL2 Ubuntu 20.04)
- Date (UTC): `2026-12-23`
- Archive source: M2 Google Drive link (`black-ref-0aa7ce6.tar.gz`)
- Rebuild performed: **No** (loaded strictly via `docker load -i black-ref-0aa7ce6.tar.gz`)

## Verification checks (all EXACT MATCH)

| Check | Expected (`m2-execution/docker/`) | Observed | Status |
|---|---|---|---|
| Archive SHA-256 (`black-ref-0aa7ce6.tar.gz`) | `c4616f494c46054a75b7e1b24fb58c17691b05107e0159db048e409a8714eab4` | `c4616f494c46054a75b7e1b24fb58c17691b05107e0159db048e409a8714eab4` | **MATCH** |
| `docker image inspect black-ref:0aa7ce6 --format '{{.Id}}'` | `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` | `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` | **MATCH** |
| `docker image inspect black-ref:0aa7ce6 --format '{{json .RootFS.Layers}}' \| sha256sum` | `5a6f9e3a00446ab914c6b8c331406f387bdd668f8d3454dd394b68dad02998db` | `5a6f9e3a00446ab914c6b8c331406f387bdd668f8d3454dd394b68dad02998db` | **MATCH** |
| Container runtime (`--network none`) | `Python 3.12.16`, `pytest 9.2.0` | `Python 3.12.16`, `pytest 9.2.0` | **MATCH** |

## Exact commands & output
```bash
$ docker image inspect black-ref:0aa7ce6 --format '{{.Id}}'
sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef

$ docker image inspect black-ref:0aa7ce6 --format '{{json .RootFS.Layers}}' | sha256sum
5a6f9e3a00446ab914c6b8c331406f387bdd668f8d3454dd394b68dad02998db  -
```

## Notes
- Satisfies the independent teammate archive load-test noted in `m2-execution/README.md`.
- M2's 9 canonical reference runs (`run-001..009`) were **not** duplicated, per leader instructions.
- Canonical oracle replay (Step 6, 30 runs across M4's 5 fixes) remains owned by M2 pending Hassan's L-8 approval.
