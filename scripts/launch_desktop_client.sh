#!/usr/bin/env bash
# Cross-platform launcher for Muse Native Desktop Client (Linux / macOS)
# Automatically uses compiled Tauri native binary when GUI display is available,
# or falls back to local browser + LAN QR/pairing dashboard when headless.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="/home/zll/.local/node/bin:$PATH"
export MUSE_PROJECT_ROOT="${ROOT_DIR}"

REL_BIN="${ROOT_DIR}/desktop/src-tauri/target/release/muse-desktop"
DBG_BIN="${ROOT_DIR}/desktop/src-tauri/target/debug/muse-desktop"

if [[ "$(uname -s)" == "Darwin" || -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" ]]; then
  if [[ -x "${REL_BIN}" ]]; then
    echo "[Muse Desktop] Launching optimized native client: ${REL_BIN}"
    exec "${REL_BIN}" "$@"
  elif [[ -x "${DBG_BIN}" ]]; then
    echo "[Muse Desktop] Launching native client: ${DBG_BIN}"
    exec "${DBG_BIN}" "$@"
  fi
fi

echo "[Muse Desktop] Native GUI binary or display not detected; starting adaptive Web/PWA dashboard..."
exec bash "${ROOT_DIR}/scripts/start_local_test_server.sh" "$@"
