# syntax=docker/dockerfile:1
#
# spa_catalog — katalog SPA aplikaci.
#
# Zavislosti se instaluji primo do systemoveho Pythonu (zadny venv),
# protoze aplikace nema zadny build toolchain. Image je tak nejmensi.

ARG PYTHON_IMAGE=python:3.13-slim-bookworm
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY spa_catalog/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY spa_catalog /app/spa_catalog

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/index', timeout=8)"]

CMD ["uvicorn", "spa_catalog.main:app", "--host", "0.0.0.0", "--port", "8000"]
