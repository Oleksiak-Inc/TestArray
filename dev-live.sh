#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname -- "${BASH_SOURCE[0]}")"

# Bind-mounted source files reload in place; image builds are only needed for dependencies.
sudo docker compose -f compose.yaml -f compose.dev.yaml stop frontend
sudo docker compose -f compose.yaml -f compose.dev.yaml up backend logger frontend-dev
