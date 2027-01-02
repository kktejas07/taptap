# Optional: serves the Expo web export from nginx (for Dokploy).
# The native iOS/Android app is built with EAS, not this Dockerfile.

FROM node:22-alpine AS build
WORKDIR /app
ENV CI=1

COPY web/package.json web/package-lock.json web/.npmrc ./
RUN npm ci

COPY web .

# Inlined into the web bundle at build time. Set it as a build arg in Dokploy.
ARG EXPO_PUBLIC_API_URL=""
ENV EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL
ARG EXPO_PUBLIC_APP_URL=""
ENV EXPO_PUBLIC_APP_URL=$EXPO_PUBLIC_APP_URL

RUN npx expo export -p web

FROM nginx:alpine AS runtime

COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -qO- http://127.0.0.1/health || exit 1
