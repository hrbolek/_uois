# syntax=docker/dockerfile:1
#
# uois_bridge — prevodnik Entra identity na interni JWT.
#
# Multi-stage build:
#   builder  — instaluje zavislosti do venv (vcetne build toolchainu)
#   runtime  — jen Python + venv + aplikacni kod
#
# Runtime stage neobsahuje build-essential, takze je vyrazne mensi.

ARG PYTHON_IMAGE=python:3.13-slim-bookworm

###############################################################
# Builder
###############################################################
FROM ${PYTHON_IMAGE} AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libffi-dev \
        libssl-dev \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

WORKDIR /build
COPY requirements.txt ./
RUN pip install -r requirements.txt

###############################################################
# Runtime
###############################################################
FROM ${PYTHON_IMAGE} AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    INDEX_HTML_PATH=/app/index.html \
    APOLLO_GQL_URL=http://apollo:3000/api/gql/ \
    AUTH_COOKIE_NAME=authorization \
    INTERNAL_JWT_ISSUER=frontend-bridge-internal-oauth \
    INTERNAL_JWT_TTL_SECONDS=3600 \
    HTTP_TIMEOUT_SECONDS=30

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

COPY main.py /app/main.py
COPY index.html /app/index.html

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=8)"]

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
