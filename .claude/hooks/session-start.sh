#!/bin/bash
# Prépare Nancy Voice Studio dans chaque session Claude Code cloud.
# Idempotent : ~1 s si tout est déjà installé, ~4-5 min sur un conteneur neuf
# (compilation qwentts.cpp, 2,7 Go de modèles vérifiés SHA-256, Whisper, HyperFrames).
set -euo pipefail
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi
cd "${CLAUDE_PROJECT_DIR:-.}"
bash setup/install.sh
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  echo "export PATH=\"$HOME/.local/bin:\$PATH\"" >> "$CLAUDE_ENV_FILE"
  echo "export QT_N_THREADS=\"$(nproc)\"" >> "$CLAUDE_ENV_FILE"
fi
