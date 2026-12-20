#!/usr/bin/env bash
# Launch Muse Local Production Build (UI Bundle + Authenticated Loopback API)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="/home/zll/.local/node/bin:$PATH"
export PYTHONPATH="${ROOT_DIR}/src${PYTHONPATH:+:$PYTHONPATH}"

if [[ ! -f "${ROOT_DIR}/ui-prototype/dist/index.html" ]]; then
  echo "[Muse] Building production UI bundle..."
  (cd "${ROOT_DIR}/ui-prototype" && npm run build)
fi

mkdir -p \
  "${ROOT_DIR}/data/tasks" \
  "${ROOT_DIR}/data/capabilities" \
  "${ROOT_DIR}/data/agents" \
  "${ROOT_DIR}/data/improvements" \
  "${ROOT_DIR}/data/research/reports" \
  "${ROOT_DIR}/data/products"

PORT="${MUSE_PORT:-8787}"
echo "[Muse] Starting local unified server on http://127.0.0.1:${PORT}/ ..."
exec python3 -m muse.local_dashboard --root "${ROOT_DIR}" --port "${PORT}" "$@"
