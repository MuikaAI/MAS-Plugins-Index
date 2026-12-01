FROM python:3.12

ARG MAS_TAG
RUN git clone --depth 1 --branch "$MAS_TAG" https://github.com/Moemu/Muika-After-Story.git /opt/mas \
    && python -m pip install /opt/mas \
    && python -m pip install packaging
COPY --from=tooling muika/plugin/market /opt/market
RUN python -c 'import shutil, site; from pathlib import Path; shutil.copytree("/opt/market", Path(site.getsitepackages()[0]) / "muika/plugin/market", dirs_exist_ok=True)'

COPY scripts/check.py /opt/check.py
ENV HOME=/tmp PYTHONUNBUFFERED=1
WORKDIR /tmp
USER 65534:65534
