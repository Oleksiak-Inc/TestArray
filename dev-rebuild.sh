#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname -- "${BASH_SOURCE[0]}")"

# Build first so a build failure does not stop the currently running app.
sudo docker compose build --no-cache
sudo docker compose up --force-recreate --remove-orphans \
  migration logger backend frontend
