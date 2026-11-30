# ── Desenvolvimento (usado pelo docker-compose) ─────────────────────────────
FROM node:22-slim AS dev

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev"]


# ── Build de produção ────────────────────────────────────────────────────────
FROM node:22-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Variáveis VITE_* entram no bundle no momento do build.
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build


# ── Produção: servidor Node com SSR ──────────────────────────────────────────
#   docker build --target prod --build-arg VITE_API_BASE_URL=https://api.exemplo.com -t ibintern-front .
#   docker run -p 3000:3000 ibintern-front
FROM node:22-slim AS prod

WORKDIR /app
ENV NODE_ENV=production \
    PORT=3000 \
    HOST=0.0.0.0

COPY --from=build /app/.output ./.output

USER node
EXPOSE 3000

CMD ["node", ".output/server/index.mjs"]
