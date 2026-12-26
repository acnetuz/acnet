# syntax=docker/dockerfile:1
# Build context: repository root (needs config/botconfig.json).
FROM oven/bun:1 AS build
WORKDIR /repo/admin
COPY admin/package.json admin/bun.lock ./
RUN bun install --frozen-lockfile
COPY config /repo/config
COPY admin ./
RUN bun run build

FROM nginx:1-alpine
COPY admin/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/admin/dist /usr/share/nginx/html
EXPOSE 8080
