"""Contrôles TECHNIQUES de la voix off. Ils ne remplacent pas une écoute humaine :
ils détectent des symptômes mesurables des défauts connus (sauts de volume, changements
de timbre, accélérations, pauses anormales, mots mal prononcés, saturation)."""
from __future__ import annotations

import numpy as np

from . import engine
from .paths import SR_ENGINE

THRESH = {
    "wer_sentence": 0.25,      # part de mots non reconnus dans une phrase
    "err_keys": 3,             # ou nombre absolu d'écarts
    "loud_jump_db": 4.0,       # saut de niveau entre deux phrases voisines
    "loud_dev_db": 5.0,        # écart d'une phrase à la médiane
    "rate_dev": 0.35,          # écart de débit d'une phrase à la médiane (±35 %)
    "pause_max": 1.4,          # silence max à l'intérieur d'un paragraphe (s)
    "timbre_min_cos": 0.80,    # similarité de timbre minimale d'un paragraphe à la référence
    "wpm": (125, 185),         # débit global acceptable (mots / minute)
}


def _db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)) if len(x) else -120.0


def speech_level(x: np.ndarray, sr: int) -> float:
    """Niveau RMS des seules fenêtres parlées (exclut les silences)."""
    w = int(0.05 * sr)
    if len(x) < w:
        return _db(x)
    frames = x[: len(x) // w * w].reshape(-1, w)
    lv = 20 * np.log10(np.sqrt((frames ** 2).mean(1)) + 1e-9)
    voiced = frames[lv > lv.max() - 30]
    return _db(voiced.ravel())


def analyse(wav, aligned: dict, ref_emb: np.ndarray | None = None, para_spans: list | None = None) -> dict:
    x = engine.load(wav)
    sr = SR_ENGINE
    dur = len(x) / sr
    sents = aligned["sentences"]
    issues = []

    # ---------------------------------------------------------------- saturation
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    clipped = int(np.sum(np.abs(x) > 0.995))
    if clipped > 10:
        issues.append({"type": "saturation", "detail": f"{clipped} échantillons saturés"})

    # ---------------------------------------------------------------- niveau et débit par phrase
    levels, rates = [], []
    for s in sents:
        a, b = int(max(s["start"], 0) * sr), int(max(s["end"], 0) * sr)
        s["level_db"] = round(speech_level(x[a:b], sr), 2) if b > a else None
        syl, talk = _syllables_and_talk_time(aligned["words"], s)
        s["syllables"], s["talk_s"] = syl, round(talk, 2)
        s["rate"] = round(syl / max(talk, 0.2), 2)       # syllabes / seconde de parole (pauses exclues)
        levels.append(s["level_db"])
        rates.append(s["rate"] if syl >= 8 else None)
    lv = np.array([v for v in levels if v is not None])
    rt = np.array([v for v in rates if v is not None])
    med_l = float(np.median(lv)) if len(lv) else 0.0
    med_r = float(np.median(rt)) if len(rt) else 0.0
    for i, s in enumerate(sents):
        if s["level_db"] is not None and abs(s["level_db"] - med_l) > THRESH["loud_dev_db"]:
            issues.append({"type": "volume", "sentence": i, "detail": f"{s['level_db'] - med_l:+.1f} dB / médiane"})
        if i and s["level_db"] is not None and sents[i - 1]["level_db"] is not None \
                and abs(s["level_db"] - sents[i - 1]["level_db"]) > THRESH["loud_jump_db"]:
            # le saut est imputé à la phrase la plus éloignée de la médiane (pas aux deux voisines)
            culprit = i if abs(s["level_db"] - med_l) >= abs(sents[i - 1]["level_db"] - med_l) else i - 1
            if any(x.get("sentence") == culprit and x["type"] in ("saut_volume", "volume") for x in issues):
                continue
            issues.append({"type": "saut_volume", "sentence": culprit,
                           "detail": f"{s['level_db'] - sents[i - 1]['level_db']:+.1f} dB vs phrase précédente"})
        if rates[i] is not None and med_r and abs(rates[i] / med_r - 1) > THRESH["rate_dev"]:
            issues.append({"type": "debit", "sentence": i, "detail": f"{(rates[i] / med_r - 1) * 100:+.0f} % / médiane"})
        if s["wer"] > THRESH["wer_sentence"] or s["wer"] * s["n_keys"] >= THRESH["err_keys"]:
            issues.append({"type": "prononciation", "sentence": i,
                           "detail": f"écart {s['wer']:.0%} ; entendu : {' | '.join(s['heard'])}"})

    # ---------------------------------------------------------------- pauses
    words = aligned["words"]
    for w0, w1 in zip(words, words[1:]):
        gap = w1["start"] - w0["end"]
        same_para = w0["para"] == w1["para"]
        if same_para and gap > THRESH["pause_max"]:
            issues.append({"type": "pause", "sentence": _sent_index(sents, w1),
                           "detail": f"silence de {gap:.2f} s avant « {w1['text']} »"})

    # ---------------------------------------------------------------- timbre par paragraphe
    timbre = []
    if ref_emb is not None:
        paras = sorted({s["para"] for s in sents})
        for p in paras:
            ps = [s for s in sents if s["para"] == p]
            a, b = int(ps[0]["start"] * sr), int(ps[-1]["end"] * sr)
            if b - a < sr * 2:
                continue
            tmp = engine.Path(str(wav)).with_suffix(f".p{p}.wav")
            engine.save(x[a:b], tmp)
            try:
                e = engine.speaker_embedding(tmp)
                cos = float(np.dot(e, ref_emb) / (np.linalg.norm(e) * np.linalg.norm(ref_emb) + 1e-9))
            finally:
                for ext in (".wav", ".spk", ".rvq"):
                    tmp.with_suffix(ext).unlink(missing_ok=True)
            timbre.append({"para": p, "cos": round(cos, 3)})
            if cos < THRESH["timbre_min_cos"]:
                issues.append({"type": "timbre", "sentence": sents.index(ps[0]), "para": p,
                               "detail": f"similarité de timbre {cos:.2f} < {THRESH['timbre_min_cos']}"})

    n_words = len(words)
    speech = (words[-1]["end"] - words[0]["start"]) if words else dur
    wpm = n_words / max(speech, 1) * 60
    if not THRESH["wpm"][0] <= wpm <= THRESH["wpm"][1]:
        issues.append({"type": "debit_global", "detail": f"{wpm:.0f} mots/min"})

    return {
        "duration_s": round(dur, 2), "speech_s": round(speech, 2), "wpm": round(wpm, 1),
        "peak_dbfs": round(20 * np.log10(peak + 1e-9), 2), "clipped_samples": clipped,
        "level_median_db": round(med_l, 2), "level_spread_db": round(float(np.ptp(lv)) if len(lv) else 0, 2),
        "level_std_db": round(float(np.std(lv)) if len(lv) else 0, 2),
        "rate_median": round(med_r, 2), "rate_cv": round(float(np.std(rt) / med_r) if len(rt) and med_r else 0, 3),
        "words_timed_by_whisper": sum(1 for w in words if w["matched"]), "words_total": n_words,
        "timbre": timbre, "issues": issues,
    }


def _syllables_and_talk_time(words, s):
    import re
    from .phonetic import keys
    ws = [w for w in words if w["para"] == s["para"] and w["sent"] == s["sent"]]
    syl = sum(len(re.findall(r"[aeiouy]+", k)) for w in ws for k in keys(w["text"]))
    talk = 0.0
    for a, b in zip(ws, ws[1:] + [None]):
        talk += max(a["end"] - a["start"], 0.05)
        if b is not None:
            talk += min(max(b["start"] - a["end"], 0), 0.15)   # micro-enchaînements comptés, vraies pauses exclues
    return syl, talk


def _sent_index(sents, w):
    for i, s in enumerate(sents):
        if s["para"] == w["para"] and s["sent"] == w["sent"]:
            return i
    return None


def flagged_sentences(report: dict) -> set[int]:
    """Phrases à régénérer (les défauts globaux ne déclenchent pas de régénération locale)."""
    return {i["sentence"] for i in report["issues"]
            if i.get("sentence") is not None and i["type"] in ("prononciation", "saut_volume", "volume", "debit", "pause")}
