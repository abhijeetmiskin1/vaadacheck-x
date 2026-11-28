FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json tsconfig.json vite.config.ts index.html ./
COPY src ./src
RUN npm ci && npm run build
FROM nginx:1.30.8-alpine3.24-slim
RUN apk upgrade --no-cache \
    && sed -i -e '/^user[[:space:]]/d' \
        -e 's@/run/nginx\.pid@/tmp/nginx.pid@' /etc/nginx/nginx.conf \
    && chown nginx:nginx /var/cache/nginx
ARG VAADACHECK_APP_VERSION=1.0.0-rc.3-voiceguide-2.1
ARG VAADACHECK_SOURCE_COMMIT=unknown
LABEL org.opencontainers.image.version=${VAADACHECK_APP_VERSION} org.opencontainers.image.revision=${VAADACHECK_SOURCE_COMMIT}
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 3000
USER nginx
