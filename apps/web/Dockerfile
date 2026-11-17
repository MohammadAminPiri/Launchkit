FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# --- dev: source is bind-mounted by compose.yaml ---
FROM deps AS dev
COPY . .
CMD ["npm", "run", "dev"]

# --- build: produces the standalone server ---
FROM deps AS build
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL NEXT_TELEMETRY_DISABLED=1
COPY . .
RUN npm run build

# --- prod: only the traced runtime files, non-root ---
FROM node:24-alpine AS prod
WORKDIR /app
# KEEP_ALIVE_TIMEOUT (ms): keep idle connections open longer than Caddy does (30 s,
# infra/Caddyfile). Node's default of 5 s is shorter, and Caddy would then now and
# again send a request on a connection this server has just closed.
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000 NEXT_TELEMETRY_DISABLED=1 KEEP_ALIVE_TIMEOUT=65000
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
