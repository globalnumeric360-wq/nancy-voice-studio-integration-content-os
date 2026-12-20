"""Appel direct du moteur qwentts.cpp (pas de serveur, pas de MCP)."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .paths import BIN_DIR, MODELS, SR_ENGINE, threads


class EngineError(RuntimeError):
    pass


@dataclass
class GenResult:
    wav: Path
    seconds: float
    wall: float
    rtf: float


def _check():
    for k, p in MODELS.items():
        if not p.exists():
            raise EngineError(f"Modèle manquant : {p}. Lance setup/install.sh")
    if not (BIN_DIR / "qwen-tts").exists():
        raise EngineError(f"Moteur non compilé : {BIN_DIR}/qwen-tts. Lance setup/install.sh")


def synthesize(text: str, out: Path, *, mode: str = "base", instruct: str | None = None,
               ref: dict | None = None, seed: int = 7, temp: float | None = None,
               top_k: int | None = None, rep_pen: float | None = None,
               lang: str = "French", max_new: int | None = None) -> GenResult:
    """mode='voicedesign' : instruct obligatoire.  mode='base' : ref = {spk, rvq, txt} (clonage ICL)."""
    _check()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(BIN_DIR / "qwen-tts"), "--model", str(MODELS[mode]), "--codec", str(MODELS["codec"]),
           "--lang", lang, "--seed", str(seed), "-o", str(out)]
    if mode == "voicedesign":
        if not instruct:
            raise EngineError("VoiceDesign exige une description (instruct)")
        cmd += ["--instruct", instruct]
    elif ref:
        cmd += ["--ref-spk", str(ref["spk"]), "--ref-rvq", str(ref["rvq"]), "--ref-text", str(ref["txt"])]
    if temp is not None:
        cmd += ["--temp", str(temp)]
    if top_k is not None:
        cmd += ["--top-k", str(top_k)]
    if rep_pen is not None:
        cmd += ["--rep-pen", str(rep_pen)]
    if max_new:
        cmd += ["--max-new", str(max_new)]
    env = dict(os.environ, QT_N_THREADS=str(threads()))
    t0 = time.time()
    p = subprocess.run(cmd, input=text.encode("utf-8"), capture_output=True, env=env)
    wall = time.time() - t0
    if p.returncode != 0 or not out.exists():
        raise EngineError(p.stderr.decode(errors="replace")[-2000:])
    log = p.stderr.decode(errors="replace")
    m = re.search(r"audio ([\d.]+) s, RTF ([\d.]+)", log)
    secs = float(m.group(1)) if m else duration(out)
    return GenResult(out, secs, wall, float(m.group(2)) if m else wall / max(secs, 1e-6))


def encode_reference(wav: Path) -> dict:
    """Pré-encode une référence (.spk = empreinte du locuteur, .rvq = codes ICL)."""
    _check()
    wav = Path(wav)
    env = dict(os.environ, QT_N_THREADS=str(threads()))
    p = subprocess.run([str(BIN_DIR / "qwen-codec"), "--model", str(MODELS["codec"]),
                        "--talker", str(MODELS["base"]), "-i", str(wav)], capture_output=True, env=env)
    spk, rvq = wav.with_suffix(".spk"), wav.with_suffix(".rvq")
    if p.returncode != 0 or not spk.exists():
        raise EngineError(p.stderr.decode(errors="replace")[-2000:])
    return {"spk": spk, "rvq": rvq}


def speaker_embedding(wav: Path) -> np.ndarray:
    """Empreinte de timbre d'un extrait (encodeur du modèle Base) : sert au contrôle de timbre."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "x.wav"
        to_wav(wav, tmp, sr=SR_ENGINE)
        env = dict(os.environ, QT_N_THREADS=str(threads()))
        p = subprocess.run([str(BIN_DIR / "qwen-codec"), "--model", str(MODELS["codec"]),
                            "--talker", str(MODELS["base"]), "-i", str(tmp)], capture_output=True, env=env)
        if p.returncode != 0:
            raise EngineError(p.stderr.decode(errors="replace")[-1000:])
        return np.fromfile(tmp.with_suffix(".spk"), dtype=np.float32)


# --------------------------------------------------------------------------- audio utils
def load(path: Path, sr: int = SR_ENGINE) -> np.ndarray:
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, check=True).stdout
    return np.frombuffer(b, np.float32).copy()


def save(x: np.ndarray, path: Path, sr: int = SR_ENGINE):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                    "-c:a", "pcm_s16le", str(path)], input=np.asarray(x, np.float32).tobytes(), check=True)


def to_wav(src: Path, dst: Path, sr: int = SR_ENGINE):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(sr),
                    "-c:a", "pcm_s16le", str(dst)], check=True)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)
