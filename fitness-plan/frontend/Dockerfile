FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY trail.svg index.html app.js style.css /usr/share/nginx/html/
COPY --chmod=755 40-wait-services.sh /docker-entrypoint.d/40-wait-services.sh
EXPOSE 8080
