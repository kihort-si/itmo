FROM nginx:stable-alpine
LABEL org.opencontainers.image.title="Docker Lab 3 — Vasilev Nikita Alekseevich"
WORKDIR /usr/share/nginx/html
COPY default.conf /etc/nginx/conf.d/default.conf
COPY index.html ./index.html
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
