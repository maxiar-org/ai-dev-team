# Oficina del Control Center: Pixel Agents (fork maxiar-org/pixel-agents) en modo standalone,
# sin terminal. La alimenta el bridge dispatcher.oficina con las conversaciones de Canvas.
# Se fija por SHA del fork: actualizar PIXEL_SHA es un PR de este repo (docs/fork-patches.md del fork).
ARG PIXEL_SHA=6195dd59d5b4da8c34f361650b856ea5a27cac02

FROM node:24-bookworm-slim AS build
ARG PIXEL_SHA
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git init -q . \
 && git fetch -q --depth 1 https://github.com/maxiar-org/pixel-agents.git "${PIXEL_SHA}" \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "${PIXEL_SHA}"
# --ignore-scripts: sin husky ni node-pty (la oficina corre con --no-terminal).
RUN npm ci --ignore-scripts && npm run build

FROM node:24-bookworm-slim
ARG PIXEL_SHA
LABEL org.opencontainers.image.source="https://github.com/maxiar-org/pixel-agents" \
      org.opencontainers.image.revision="${PIXEL_SHA}"
WORKDIR /app
COPY --from=build /src/package.json /src/package-lock.json ./
RUN npm ci --omit=dev --omit=optional --ignore-scripts && npm cache clean --force
COPY --from=build /src/dist ./dist
COPY --from=build /src/LICENSE ./LICENSE
COPY --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh
# Layout y áreas por repo que se siembran en el primer arranque (ver entrypoint.sh).
COPY layout.json area-mappings.json /app/oficina/
USER node
EXPOSE 3100
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
