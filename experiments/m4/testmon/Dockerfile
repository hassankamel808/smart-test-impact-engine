# testmon layer on top of an M2 image (the pinned black-ref:0aa7ce6 or a revision image).
# pytest-testmon is pinned to 2.4.2 and hash-locked; its requirements (pytest, coverage) are
# already in the M2 image, so --no-deps keeps the M2 dependency set unchanged.
ARG BASE_IMAGE=black-ref:0aa7ce6
FROM ${BASE_IMAGE}
USER root
COPY testmon-requirements.txt /tmp/testmon-requirements.txt
RUN python -m pip install --no-cache-dir --no-deps --require-hashes -r /tmp/testmon-requirements.txt \
 && python -c "import importlib.metadata as m; v = m.version('pytest-testmon'); assert v == '2.4.2', v; print('pytest-testmon', v)"
USER 10001
