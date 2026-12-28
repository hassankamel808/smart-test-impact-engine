# Manual compatibility check: pyproject.toml differs from the pin

Run: real-full-old
Revision: 4799e3405c070545855722647cbc965eb527b41e
Pinned commit: 0aa7ce6926f097d06e348edf89937d3f770b37f1

The image holds the packages locked for the pin (docker/requirements.lock) and Python 3.12, and pytest runs with
the settings of the revision's own pyproject.toml. Do not trust the results of this run until this check is done.
The change is in pyproject.diff (its sha256 is in acquisition.json).

- [x] dependency and requires-python lines compared with docker/requirements.lock and the image's Python
- [x] [tool.pytest.ini_options], filterwarnings and markers compared
- [x] build system and test dependency groups compared
- [x] conclusion: compatible / not compatible / unclear

Checked by:Mohamed Gamal
Date:12/27/2026
Notes:The only change is one myst-parser pin in the docs dependency group (pyproject.diff, one hunk). The image installs no myst or sphinx package (docker/requirements.lock). requires-python, the pytest settings and the build system are unchanged by that diff. Compatible with this imag