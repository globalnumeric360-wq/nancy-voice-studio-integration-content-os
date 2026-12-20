"""Génération complète d'une voix off : continue si possible, réparation ciblée sinon."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from . import engine, qc
from .captions import align, transcribe
from .paths import SR_ENGINE
from .phonetic import Paragraph, Sentence, keys
from .profiles import Profile

SR = SR_ENGINE
PARA_PAUSE = 0.55          # pause entre paragraphes en mode segmenté (s)
ONESHOT_MAX_S = 120        # au-delà : segmentation par paragraphes


def estimate_seconds(paras: list[Paragraph]) -> float:
    syl = sum(len(re.findall(r"[aeiouy]+", k)) for p in paras for k in keys(p.phonetic))
    return syl / 5.3 + 0.4 * sum(len(p.sentences) for p in paras)


def _trim(x: np.ndarray, thr_db: float = -45, pad: float = 0.03) -> np.ndarray:
    w = int(0.01 * SR)
    if len(x) < w * 3:
        return x
    fr = x[: len(x) // w * w].reshape(-1, w)
    lv = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    on = np.where(lv > max(thr_db, lv.max() - 40))[0]
    if not len(on):
        return x
    a = max(on[0] * w - int(pad * SR), 0)
    b = min((on[-1] + 1) * w + int(pad * SR), len(x))
    return x[a:b]


def _gain_to(x: np.ndarray, target_db: float) -> np.ndarray:
    return x * 10 ** ((target_db - qc.speech_level(x, SR)) / 20)


def _fade(x: np.ndarray, ms: float = 8) -> np.ndarray:
    n = min(int(ms / 1000 * SR), len(x) // 2)
    if n > 1:
        r = np.linspace(0, 1, n, dtype=np.float32)
        x = x.copy()
        x[:n] *= r
        x[-n:] *= r[::-1]
    return x


# --------------------------------------------------------------------------- génération
def _gen(text: str, out: Path, ref: dict, profile: Profile, seed: int) -> engine.GenResult:
    return engine.synthesize(text, out, mode="base", ref=ref, seed=seed, temp=profile.temp, lang=profile.lang)


def first_pass(paras, profile, ref, work: Path, mode: str, seed: int, log: list) -> Path:
    raw = work / "brut.wav"
    if mode == "auto":
        mode = "continu" if estimate_seconds(paras) <= ONESHOT_MAX_S else "paragraphes"
    if mode == "continu":
        text = " ".join(p.phonetic for p in paras)
        r = _gen(text, raw, ref, profile, seed)
        log.append({"etape": "generation_continue", "audio_s": round(r.seconds, 2), "calcul_s": round(r.wall, 1),
                    "rtf": round(r.rtf, 2)})
    else:
        parts, t_audio, t_wall = [], 0.0, 0.0
        for i, p in enumerate(paras):
            r = _gen(p.phonetic, work / f"para{i:02d}.wav", ref, profile, seed)
            parts.append(_trim(engine.load(r.wav)))
            t_audio += r.seconds
            t_wall += r.wall
        target = float(np.median([qc.speech_level(x, SR) for x in parts]))
        gap = np.zeros(int(PARA_PAUSE * SR), np.float32)
        out = []
        for i, x in enumerate(parts):
            out += ([gap] if i else []) + [_fade(_gain_to(x, target))]
        engine.save(np.concatenate(out), raw)
        log.append({"etape": "generation_paragraphes", "segments": len(parts), "audio_s": round(t_audio, 2),
                    "calcul_s": round(t_wall, 1), "rtf": round(t_wall / max(t_audio, 1e-6), 2)})
    log.append({"mode": mode})
    return raw


def _score(s: dict, med_rate: float, med_level: float) -> float:
    rate_dev = abs(s["rate"] / med_rate - 1) if med_rate and s.get("rate") else 0
    lvl_dev = abs(s["level_db"] - med_level) / 6 if s.get("level_db") is not None else 0
    return s["wer"] * 10 + rate_dev * 3 + lvl_dev


def repair(raw: Path, paras, profile, ref, work: Path, report: dict, aligned: dict, seed: int,
           log: list, attempts: int = 3) -> tuple[Path, bool]:
    """Régénère seulement les phrases signalées et les réinsère dans les silences voisins."""
    flagged = sorted(qc.flagged_sentences(report), reverse=True)
    if not flagged:
        return raw, False
    x = engine.load(raw)
    sents, words = aligned["sentences"], aligned["words"]
    med_rate, med_level = report["rate_median"], report["level_median_db"]
    changed = False
    for i in flagged:                                  # de la fin vers le début : les temps restent valides
        s = sents[i]
        current = _score(s, med_rate, med_level)
        one = [Paragraph([Sentence(s["original"], s["phonetic"])])]
        best = None
        for k in range(1, attempts + 1):
            cand = work / f"rep_s{i:02d}_{k}.wav"
            _gen(s["phonetic"], cand, ref, profile, seed + 1000 * k + i)
            y = _trim(engine.load(cand))
            engine.save(y, cand)
            a = align(one, transcribe(cand))
            r = qc.analyse(cand, a)
            cs = a["sentences"][0]
            cs["rate"], cs["level_db"] = (r["rate_median"] or cs.get("rate", 0)), r["level_median_db"]
            sc = _score(cs, med_rate, med_level)
            if best is None or sc < best[0]:
                best = (sc, y, k, cs["wer"], cs["rate"])
            if sc < 0.5:
                break
        entry = {"phrase": i, "texte": s["original"], "score_avant": round(current, 2),
                 "score_apres": round(best[0], 2), "essai": best[2]}
        if best[0] >= current:
            entry["decision"] = "conservée (aucun essai meilleur)"
            log.append(entry)
            continue
        ws = [w for w in words if w["para"] == s["para"] and w["sent"] == s["sent"]]
        prev_end = next((w["end"] for w in reversed(words) if w["end"] <= ws[0]["start"] and w not in ws), 0.0)
        nxt = [w["start"] for w in words if w["start"] >= ws[-1]["end"] and w not in ws]
        next_start = nxt[0] if nxt else len(x) / SR
        cut_a = (prev_end + s["start"]) / 2 if prev_end else max(s["start"] - 0.05, 0)
        cut_b = (s["end"] + next_start) / 2 if nxt else len(x) / SR
        pre = np.zeros(int(max(s["start"] - cut_a, 0.05) * SR), np.float32)
        post = np.zeros(int(max(cut_b - s["end"], 0.05) * SR), np.float32)
        y = _fade(_gain_to(best[1], med_level))
        a, b = int(cut_a * SR), int(cut_b * SR)
        x = np.concatenate([x[:a], pre, y, post, x[b:]])
        entry["decision"] = "remplacée"
        log.append(entry)
        changed = True
    out = work / f"repare_{int(time.time())}.wav"
    engine.save(x, out)
    return out, changed


def generate(paras: list[Paragraph], profile: Profile, work: Path, *, mode: str = "auto",
             seed: int | None = None, max_rounds: int = 2, check_timbre: bool = True) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    seed = profile.gen_seed if seed is None else seed
    log: list = []
    t0 = time.time()
    ref = profile.ensure_reference()
    if not ref["reproducible"]:
        log.append({"alerte": "référence régénérée différente de l'empreinte validée (CPU différent ?) : "
                              "timbre possiblement légèrement différent ; écoute recommandée"})
    ref_emb = np.fromfile(ref["spk"], dtype=np.float32) if check_timbre else None
    raw = first_pass(paras, profile, ref, work, mode, seed, log)
    for rnd in range(max_rounds + 1):
        aligned = align(paras, transcribe(raw))
        report = qc.analyse(raw, aligned, ref_emb if rnd == 0 else None)
        log.append({"controle": rnd, "alertes": len(report["issues"]),
                    "types": sorted({i["type"] for i in report["issues"]})})
        if rnd == max_rounds:
            break
        raw, changed = repair(raw, paras, profile, ref, work, report, aligned, seed, log)
        if not changed:
            break
    (work / "journal.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"raw": raw, "report": report, "aligned": aligned, "log": log, "seconds": round(time.time() - t0, 1)}
