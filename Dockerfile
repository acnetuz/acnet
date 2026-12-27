# syntax=docker/dockerfile:1
# The whole app in one image: API, Telegram bot, inbound SMTP, public site, mini app and admin website.
#   docker build -t acnet .

FROM oven/bun:1 AS bun

FROM bun AS site
WORKDIR /repo/site
COPY site/package.json site/bun.lock ./
RUN bun install --frozen-lockfile
COPY config /repo/config
COPY legal /repo/legal
COPY site ./
RUN bun run build:only

FROM bun AS webapp
WORKDIR /repo/webapp
COPY webapp/package.json webapp/bun.lock ./
RUN bun install --frozen-lockfile
COPY config /repo/config
COPY webapp ./
RUN bun run build

FROM bun AS admin
WORKDIR /repo/admin
COPY admin/package.json admin/bun.lock ./
RUN bun install --frozen-lockfile
COPY config /repo/config
COPY admin ./
RUN bun run build

FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    CONFIG_PATH=/app/config/botconfig.json \
    LEGAL_DIR=/app/legal \
    SQLITE_PATH=/data/acnet.db \
    STATIC_DIR=/app/static

COPY --from=uv /uv /usr/local/bin/uv

RUN groupadd --system acnet \
 && useradd --system --gid acnet --home-dir /app --shell /usr/sbin/nologin acnet \
 && install -d -o acnet -g acnet /data

WORKDIR /app/backend

# Dependencies first for layer caching.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY backend/ ./
RUN uv sync --locked --no-dev

COPY config/ /app/config/
COPY legal/ /app/legal/
COPY --from=site /repo/site/dist /app/static/site
COPY --from=webapp /repo/webapp/dist /app/static/webapp
COPY --from=admin /repo/admin/dist /app/static/admin

ENV PATH="/app/backend/.venv/bin:$PATH"

USER acnet
VOLUME /data

# 8000: HTTP. 25: inbound SMTP (published by compose).
EXPOSE 8000
CMD ["uvicorn", "acnet.interfaces.http.app:app", "--host", "0.0.0.0", "--port", "8000"]
