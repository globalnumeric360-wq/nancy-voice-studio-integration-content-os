"""Emplacements partagés : dépôt (versionné) et cache local (modèles, moteur, latents)."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("NVS_HOME", Path.home() / ".cache" / "nvs"))
ENGINE_DIR = HOME / "engine" / "qwentts.cpp"
BIN_DIR = ENGINE_DIR / "build"
MODELS_DIR = HOME / "models"
VOICE_CACHE = HOME / "voices"
VOICES_DIR = REPO / "voices"
LEXIQUE = REPO / "lexique" / "fr.tsv"

MODELS = {
    "voicedesign": MODELS_DIR / "qwen-talker-1.7b-voicedesign-Q4_K_M.gguf",
    "base": MODELS_DIR / "qwen-talker-1.7b-base-Q4_K_M.gguf",
    "codec": MODELS_DIR / "qwen-tokenizer-12hz-Q8_0.gguf",
}

SR_ENGINE = 24000


def threads() -> int:
    return int(os.environ.get("QT_N_THREADS") or os.cpu_count() or 4)
