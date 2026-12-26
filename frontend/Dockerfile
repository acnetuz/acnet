# syntax=docker/dockerfile:1
# One image for the public site (8080), mini app (8081) and admin website (8082).
# Build context: repository root:
#   docker build -f frontend/Dockerfile -t acnet-frontend .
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

FROM nginx:1-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=site /repo/site/dist /srv/site
COPY --from=webapp /repo/webapp/dist /srv/webapp
COPY --from=admin /repo/admin/dist /srv/admin
EXPOSE 8080 8081 8082
