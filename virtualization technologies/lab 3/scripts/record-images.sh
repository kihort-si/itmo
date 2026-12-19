#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for lab_image in nginx:stable-alpine mariadb:11.4 nextcloud:33-apache portainer/portainer-ce:lts cnrock/2048:1.30.4 joweisberg/phpvirtualbox:latest; do
  docker image inspect --format '{{.RepoTags}} {{.Architecture}} {{.RepoDigests}}' "$lab_image"
done
