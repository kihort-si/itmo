FROM postgres:16.4-alpine
# Image-local files avoid executable permission differences on macOS bind mounts.
# The official entrypoint sources this non-executable .sh file with bash.
COPY --chmod=0644 00-init.sh /docker-entrypoint-initdb.d/00-init.sh
COPY --chmod=0644 init.sql /sql/init.sql
COPY --chmod=0644 10-score-cache.sql /sql/10-score-cache.sql
