# --- build stage -------------------------------------------------------------
FROM node:22-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- runtime stage: standalone server, non-root, read-only friendly ----------
FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S jca && adduser -S -G jca jca
COPY --from=build --chown=jca:jca /app/.next/standalone ./
COPY --from=build --chown=jca:jca /app/.next/static ./.next/static
COPY --from=build --chown=jca:jca /app/public ./public
USER jca
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://127.0.0.1:3000/login >/dev/null || exit 1
CMD ["node", "server.js"]
