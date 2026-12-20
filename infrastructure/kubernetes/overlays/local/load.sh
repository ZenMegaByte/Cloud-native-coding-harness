#!/usr/bin/env bash
set -euo pipefail
platform=$(docker version --format '{{.Server.Os}}/{{.Server.Arch}}')
for image in busybox:1.37.0 postgres:18.6; do
  docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
done
for image in busybox:1.37.0 postgres:18.6 prprdk-control:m8 prprdk-executor:m8; do
  docker image save --platform "$platform" "$image" |
    kind load image-archive --name prprdk-m78 /dev/stdin
done
