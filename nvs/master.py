"""Mastering automatique FFmpeg pour voix off TikTok / Reels (sortie stéréo double mono).

Chaîne : nettoyage des basses -> légère atténuation des sifflantes -> compression
dynamique douce -> normalisation EBU R128 en deux passes (-14 LUFS intégrés, crête
vraie -1,5 dBTP) -> limiteur de crêtes de sécurité -> silences de tête/queue calibrés.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

TARGET = {"I": -14.0, "TP": -1.5, "LRA": 7.0}

# Double mono AVANT la mesure : une voix mono convertie en stéréo au montage gagne +3 LU (EBU R128).
# On livre donc directement un fichier stéréo calibré, identique dans le MP4 final.
PRE = ("aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0,highpass=f=70,"
       "deesser=i=0.3:m=0.5:f=0.5,"
       "acompressor=threshold=-21dB:ratio=2.5:attack=12:release=180:knee=6:makeup=1.5")


def _measure(src: Path, pre: str) -> dict:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(src), "-af",
                        f"{pre},loudnorm=I={TARGET['I']}:TP={TARGET['TP']}:LRA={TARGET['LRA']}:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    return json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S).group(0))


def master(src: Path, out_wav: Path, out_mp3: Path | None = None, head: float = 0.12, tail: float = 0.45) -> dict:
    src, out_wav = Path(src), Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    trim = ("silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,"
            "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse,"
            f"adelay={int(head * 1000)}:all=1,apad=pad_dur={tail}")
    pre = f"{trim},{PRE}"
    m = _measure(src, pre)
    ln = (f"loudnorm=I={TARGET['I']}:TP={TARGET['TP']}:LRA={TARGET['LRA']}:"
          f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
          f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    chain = f"{pre},{ln},alimiter=limit=0.84:attack=3:release=50:level=false,aresample=48000"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", chain, "-ar", "48000", "-ac", "2",
                    "-c:a", "pcm_s24le", str(out_wav)], check=True)
    if out_mp3:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out_wav), "-c:a", "libmp3lame", "-b:a", "192k",
                        str(out_mp3)], check=True)
    return {"input": m, "output": loudness(out_wav)}


def loudness(path: Path) -> dict:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    s = p.stderr[p.stderr.rfind("Summary:"):]
    g = lambda k: float(re.search(k + r":\s+(-?[\d.]+|-inf)", s).group(1).replace("-inf", "-120"))
    return {"integrated_lufs": g("I"), "lra_lu": g("LRA"), "true_peak_dbfs": g("Peak")}
