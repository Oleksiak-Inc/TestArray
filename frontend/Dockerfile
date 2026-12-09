FROM node:20-alpine AS build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
ARG REACT_APP_API_BASE_URL=/api/v1
ENV REACT_APP_API_BASE_URL=${REACT_APP_API_BASE_URL}
RUN npm run build

FROM nginx:1.27-alpine

COPY frontend/nginx.conf /etc/nginx/default.conf.template
COPY frontend/docker-entrypoint.d/40-render-nginx-config.sh /docker-entrypoint.d/40-render-nginx-config.sh
COPY --from=build /frontend/build /usr/share/nginx/html
RUN chmod -R a+rX /usr/share/nginx/html \
    && chmod 755 /docker-entrypoint.d/40-render-nginx-config.sh

EXPOSE 80
