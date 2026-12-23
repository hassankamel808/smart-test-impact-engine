# BugsInPy pilot: the `_black_version.py` workaround and its effect on validity

## Statement
All ten reproductions in the BugsInPy pilot depend on a harness workaround. They are **successful reproductions with a documented workaround, not unmodified BugsInPy installations.**

## Symptom and evidence
- Compilation log of bug 1 (`compile_v0.log`, lines 69 and 754):
  `ERROR: For --editable= git+https://github.com/psf/black.git@26c9465a22c732ab1e17b0dec578fa3432e9b558#egg=black only bzr+URL, git+URL, hg+URL, svn+URL is currently supported`
  The option and the URL are joined with a stray space (`--editable= git+...`), which pip 19.2.3 rejects.
- First attempt on bug 1 (setup 884.234 s): the trigger test failed on both versions at import time:
  `File ".../black/black.py", line 61 ... from _black_version import version as __version__` -> `ModuleNotFoundError: No module named '_black_version'`.
  That attempt was not a reproduction: the buggy version failed 3/3 and the fixed version passed 0/3, for the same import error.
- Limitation: the per-attempt log folder is cleared when a bug is rerun, so the first-attempt logs no longer exist. The excerpts above were taken from the terminal output captured at the time.

## Cause (likely)
`bugsinpy-compile` passes each requirements line to `pip install` through `xargs`. The editable line (`-e git+...#egg=black`) therefore arrives as one argument with an embedded space, and pip refuses it. Black itself is never installed in the environment. Black's `setup.py` is what normally writes `_black_version.py`, and the old `black.py` imports it. This is my reading of the compile script and the pip message; it was not isolated by an experiment.

## Workaround
After a successful compile and before the trigger tests run, `bugsinpy_pilot.py` writes a one-line file into the project root of both checkouts (buggy and fixed) if it is missing:
```
version = "0+bugsinpy"
```
It is recorded in each attempt JSON under `fixups` (`written: true`) and in the pilot report. It was applied to 10 of 10 attempts.
Manual check before the full run (bug 1): on the buggy checkout `import black` worked and the trigger test failed with a genuine `AssertionError: 1 != 0` (exit 1); on the fixed checkout it printed `OK` (exit 0).

## Effect on validity
- **Changed:** only the version string Black reports. No Black source file and no test file was modified.
- **Not changed:** the checked-out commits, the pinned dependencies, the trigger tests, and the pass/fail logic.
- **Residual risk:** a test that reads the version number would behave differently. None of the ten trigger tests is known to do so; this was not checked exhaustively.
- **Consequence for reporting:** describe the ten bugs as "reproduced with a documented harness workaround". Keep them as a separate supplementary benchmark (older Black versions, Python 3.8.3, trigger-specific tests). Do not combine their labels with Stage D's full-suite reverse-fix labels.
- Disable the workaround with `--no-fixups` to reproduce the original failure.
