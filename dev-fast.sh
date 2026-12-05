#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname -- "${BASH_SOURCE[0]}")"

# Reuse Docker's layer cache; Compose starts dependencies only when needed.
sudo docker compose up --build backend frontend
