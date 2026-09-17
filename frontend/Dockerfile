# Multi-stage build: compile the SPA, then serve it (and proxy the API)
# from a lightweight nginx image — no Node.js runtime in the final image.

# Node 24 = current LTS (Node 20 reached end-of-life in April 2026); keep in
# sync with "engines" in package.json and node-version in CI.
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Unprivileged nginx runs as uid 101 ("nginx"); a non-root process can't bind
# :80, so it listens on 8080 (see nginx.conf and docker-compose.yml).
FROM nginxinc/nginx-unprivileged:1.30-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
USER nginx
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
