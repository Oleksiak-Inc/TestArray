#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname -- "${BASH_SOURCE[0]}")"

# Reuse Docker's layer cache; Compose starts dependencies only when needed.
sudo docker compose -f compose.yaml -f compose.dev.yaml stop frontend-dev
sudo docker compose up --build backend frontend
