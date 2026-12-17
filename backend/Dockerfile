# syntax=docker/dockerfile:1
# Build context: repository root (see deploy/compose.yaml and .github/workflows/build.yml).

FROM ghcr.io/astral-sh/uv:0.13.17 AS uv

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    CONFIG_PATH=/app/config/botconfig.json \
    LEGAL_DIR=/app/legal

COPY --from=uv /uv /usr/local/bin/uv

RUN groupadd --system acnet \
 && useradd --system --gid acnet --home-dir /app --shell /usr/sbin/nologin acnet

WORKDIR /app/backend

# Dependencies first for layer caching.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY backend/ ./
RUN uv sync --locked --no-dev

COPY config/ /app/config/
COPY legal/ /app/legal/

ENV PATH="/app/backend/.venv/bin:$PATH"

USER acnet

EXPOSE 8000

# Port 25 (SMTP inbound) is published by compose; the process listens on 8000 for HTTP.
# The HTTP app module is expected at acnet/interfaces/http/app.py (not yet present).
CMD ["uvicorn", "acnet.interfaces.http.app:app", "--host", "0.0.0.0", "--port", "8000"]
