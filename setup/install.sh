#!/usr/bin/env bash
# Installation reproductible de Nancy Voice Studio (cloud) — idempotente.
# Usage : bash setup/install.sh [--quiet]     (≈ 5 min la première fois, ~1 s ensuite)
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NVS_HOME="${NVS_HOME:-$HOME/.cache/nvs}"
ENGINE="$NVS_HOME/engine/qwentts.cpp"
MODELS="$NVS_HOME/models"
QWENTTS_REPO="https://github.com/ServeurpersoCom/qwentts.cpp"
QWENTTS_COMMIT="f7e9ad57e01b2fb6a3f55785d683e09a19cc0153"
HF_REPO="Serveurperso/Qwen3-TTS-GGUF"
HF_REV="$(awk '/^revision/{print $2}' "$REPO/setup/models.lock")"
HYPERFRAMES_VERSION="0.10.56"
GSAP_VERSION="3.15.0"
log(){ echo "[nvs-install] $*" >&2; }
mkdir -p "$NVS_HOME" "$MODELS"

# 0. Outils système requis
for t in git cmake g++ ffmpeg ffprobe python3 curl; do
  command -v "$t" >/dev/null || { log "outil manquant : $t"; [ "$t" = ffmpeg ] && (apt-get update -qq && apt-get install -y -qq ffmpeg) || exit 1; }
done

# 1. Moteur qwentts.cpp (commit figé + patch threads)
PATCH="$REPO/setup/patches/qwentts-threads.patch"
STAMP="$QWENTTS_COMMIT-$(sha256sum "$PATCH" | cut -c1-12)"
if [ "$(cat "$ENGINE/.nvs-stamp" 2>/dev/null)" != "$STAMP" ] || [ ! -x "$ENGINE/build/qwen-tts" ]; then
  log "compilation du moteur qwentts.cpp @ ${QWENTTS_COMMIT:0:8} (≈ 3 min)"
  rm -rf "$ENGINE"; mkdir -p "$ENGINE"; cd "$ENGINE"
  git init -q && git remote add origin "$QWENTTS_REPO"
  git fetch -q --depth 1 origin "$QWENTTS_COMMIT" && git checkout -q FETCH_HEAD
  git submodule update -q --init --recursive --depth 1
  git apply "$PATCH"
  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON >/dev/null
  cmake --build build -j"$(nproc)" --target qwen-tts qwen-codec >/dev/null
  echo "$STAMP" > "$ENGINE/.nvs-stamp"
fi

# 2. Modèles GGUF (révision figée, SHA-256 vérifié)
grep -v '^#' "$REPO/setup/models.lock" | grep -v '^revision' | while read -r f sha size; do
  [ -n "$f" ] || continue
  if [ -f "$MODELS/$f" ] && [ "$(stat -c %s "$MODELS/$f")" = "$size" ] && [ -f "$MODELS/$f.ok" ]; then continue; fi
  log "téléchargement $f ($((size/1000000)) Mo)"
  curl -fsSL --retry 5 --retry-delay 3 -o "$MODELS/$f.part" "https://huggingface.co/$HF_REPO/resolve/$HF_REV/$f"
  echo "$sha  $MODELS/$f.part" | sha256sum -c --quiet - || { log "SHA-256 invalide pour $f"; rm -f "$MODELS/$f.part"; exit 1; }
  mv "$MODELS/$f.part" "$MODELS/$f"; touch "$MODELS/$f.ok"
done

# 3. Python : Whisper local (faster-whisper) + nombres en lettres
python3 -c "import faster_whisper, num2words" 2>/dev/null || {
  log "installation Python (faster-whisper, num2words)"
  pip install -q --root-user-action=ignore "faster-whisper==1.2.1" 2>/dev/null || pip install -q "faster-whisper==1.2.1"
  pip install -q --root-user-action=ignore --no-deps "num2words==0.5.14" 2>/dev/null || pip install -q --no-deps "num2words==0.5.14"
}

# 3b. Modèle Whisper « small » préchargé (Systran/faster-whisper-small sur Hugging Face, ~480 Mo)
python3 -c "from faster_whisper import WhisperModel; WhisperModel('${NVS_WHISPER:-small}', device='cpu', compute_type='int8')" >/dev/null 2>&1 \
  || { log "échec du préchargement Whisper"; exit 1; }

# 4. HyperFrames CLI + GSAP local (jsdelivr n'est pas nécessaire)
if [ ! -f "$NVS_HOME/node/node_modules/gsap/dist/gsap.min.js" ] || [ ! -f "$NVS_HOME/node/node_modules/hyperframes/package.json" ]; then
  log "installation HyperFrames $HYPERFRAMES_VERSION + GSAP $GSAP_VERSION"
  mkdir -p "$NVS_HOME/node" && cd "$NVS_HOME/node"
  [ -f package.json ] || npm init -y >/dev/null
  npm install -s "hyperframes@$HYPERFRAMES_VERSION" "gsap@$GSAP_VERSION" >/dev/null 2>&1
  "$NVS_HOME/node/node_modules/.bin/hyperframes" telemetry disable >/dev/null 2>&1 || true
fi

# 5. Commande nvs
mkdir -p "$HOME/.local/bin"
ln -sf "$REPO/bin/nvs" "$HOME/.local/bin/nvs"
log "prêt : moteur, modèles, Whisper, HyperFrames. Commande : $REPO/bin/nvs"
