# Smart Test Impact Engine - CLI (Week 1 prototype)

The CLI accepts a repository, base/head revisions and changed files, asks a
selection engine for decisions, and displays/saves the results.

**Week 1 uses a MOCK engine.** It reads `fixtures/selection_mock.json` and does
not analyse changed files. All mock output is labelled `MOCK` / `is_simulated: true`.
`--source real` fails clearly until M3's engine is integrated.

## Install
```bash
pip install -e ".[dev]"
```

## Usage
```bash
# Terminal output
ste run --repo ./my-project --base abc123 --head def456 \
  --changed-file src/payment.py --changed-file src/user.py \
  --source mock --format terminal

# JSON summary saved to a file
ste run --repo ./my-project --base abc123 --head def456 \
  --changed-files-file changed_files.txt \
  --source mock --format json --output reports/summary.json
```
`python -m smart_test_engine run ...` works too.

| Option | Notes |
|---|---|
| `--repo`, `--base`, `--head` | Required. Mock mode accepts fake SHAs; real mode validates them with git |
| `--changed-file` | Repeatable |
| `--changed-files-file` | One path per line; combined with `--changed-file`, de-duplicated |
| `--source` | `mock` (default) or `real` (not implemented) |
| `--format` | `terminal` (default) or `json` (stdout, or file via `--output`) |
| `--output` | Save JSON summary (requires `--format json`) |
| `--mode` | Selection strategy passed to the engine (placeholder) |
| `--fixture` | Alternative mock fixture |

## Tests
```bash
pytest
```

See `docs/engine_interface.md` for the proposed interface with M3.
