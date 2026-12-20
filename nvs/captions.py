"""Transcription Whisper (faster-whisper, local, gratuit) et synchronisation des
sous-titres : les MOTS AFFICHÉS viennent toujours du script original ; Whisper ne
fournit que les temps."""
from __future__ import annotations

import difflib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import engine
from .phonetic import Paragraph, keys, load_lexique

WHISPER_MODEL = os.environ.get("NVS_WHISPER", "small")


@lru_cache(maxsize=2)
def _model(name: str):
    from faster_whisper import WhisperModel
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)


def transcribe(wav: Path, prompt: str | None = None, model: str | None = None) -> dict:
    audio = engine.load(wav, sr=16000)
    segs, _ = _model(model or WHISPER_MODEL).transcribe(
        audio, language="fr", word_timestamps=True, beam_size=5, vad_filter=False,
        condition_on_previous_text=False)
    # Pas d'initial_prompt : avec le texte attendu en invite, Whisper saute le début de l'audio.
    # Les mots affichés viennent du script original de toute façon (voir align()).
    words, text = [], []
    for s in segs:
        text.append(s.text)
        for w in s.words or []:
            words.append({"word": w.word, "start": float(w.start), "end": float(w.end), "p": float(w.probability)})
    return {"text": "".join(text).strip(), "words": words}


# --------------------------------------------------------------------------- alignement
def align(paragraphs: list[Paragraph], tr: dict) -> dict:
    """Aligne les mots du script original sur la transcription.

    Retourne words=[{text,start,end,para,sent,matched}] et, par phrase, les métriques
    d'écart (mots attendus manquants / substitués / insérés) qui servent au contrôle de
    prononciation."""
    rules = load_lexique()
    ow, okeys, owner = [], [], []          # mots originaux, clés, propriétaire de chaque clé
    for pi, p in enumerate(paragraphs):
        for si, s in enumerate(p.sentences):
            for tok in s.original.split():
                ks = keys(tok, rules)
                idx = len(ow)
                ow.append({"text": tok, "para": pi, "sent": si, "start": None, "end": None, "matched": 0, "n": len(ks)})
                for k in ks:
                    okeys.append(k)
                    owner.append(idx)
    wkeys, wowner = [], []
    for j, w in enumerate(tr["words"]):
        for k in keys(w["word"], rules):
            wkeys.append(k)
            wowner.append(j)

    sm = difflib.SequenceMatcher(a=[sound(k) for k in okeys], b=[sound(k) for k in wkeys], autojunk=False)
    sent_err: dict[tuple, dict] = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace" and sound("".join(okeys[i1:i2])) == sound("".join(wkeys[j1:j2])):
            # même suite de sons, découpage différent (« Libreville » / « libre ville »)
            t0, t1 = tr["words"][wowner[j1]]["start"], tr["words"][wowner[j2 - 1]]["end"]
            for a in range(i1, i2):
                o = ow[owner[a]]
                o["start"] = t0 if o["start"] is None else o["start"]
                o["end"] = t1
                o["matched"] += 1
            continue
        if tag == "equal":
            for a, b in zip(range(i1, i2), range(j1, j2)):
                o, w = ow[owner[a]], tr["words"][wowner[b]]
                o["start"] = w["start"] if o["start"] is None else min(o["start"], w["start"])
                o["end"] = w["end"] if o["end"] is None else max(o["end"], w["end"])
                o["matched"] += 1
        else:
            if i2 > i1:
                for a in range(i1, i2):
                    o = ow[owner[a]]
                    e = sent_err.setdefault((o["para"], o["sent"]), {"err": 0, "heard": []})
                    e["err"] += 1
                if j2 > j1:
                    o = ow[owner[i1]]
                    sent_err[(o["para"], o["sent"])]["heard"].append(" ".join(wkeys[j1:j2]))
            else:  # insertion pure : attribuée à la phrase du mot original précédent
                o = ow[owner[max(i1 - 1, 0)]]
                e = sent_err.setdefault((o["para"], o["sent"]), {"err": 0, "heard": []})
                e["err"] += j2 - j1
                e["heard"].append("+" + " ".join(wkeys[j1:j2]))

    _interpolate(ow)
    sentences = []
    for pi, p in enumerate(paragraphs):
        for si, s in enumerate(p.sentences):
            ws = [w for w in ow if w["para"] == pi and w["sent"] == si]
            nk = sum(w["n"] for w in ws) or 1
            e = sent_err.get((pi, si), {"err": 0, "heard": []})
            sentences.append({"para": pi, "sent": si, "original": s.original, "phonetic": s.phonetic,
                              "start": ws[0]["start"], "end": ws[-1]["end"], "n_keys": nk,
                              "wer": round(e["err"] / nk, 3), "heard": e["heard"]})
    return {"words": [{k: w[k] for k in ("text", "start", "end", "para", "sent", "matched")} for w in ow],
            "sentences": sentences}


def sound(k: str) -> str:
    """Clé « sonore » grossière du français : neutralise les finales muettes et les
    homophones grammaticaux (même/mêmes, entres/entrez, voit/voient) que Whisper ne
    peut pas distinguer à l'oreille."""
    k = re.sub(r"(ent|es|ez|er|ee|e|s|x|z|t|d|p)$", "", k) if len(k) > 3 else k
    k = re.sub(r"(s|x|z|t|d)$", "", k) if len(k) > 2 else k
    return k.replace("ph", "f").replace("qu", "k").replace("ss", "s")


def _interpolate(ow: list[dict]):
    """Mots non reconnus : temps interpolés entre voisins, au prorata des caractères."""
    n = len(ow)
    i = 0
    while i < n:
        if ow[i]["start"] is not None:
            i += 1
            continue
        j = i
        while j < n and ow[j]["start"] is None:
            j += 1
        t0 = ow[i - 1]["end"] if i > 0 else 0.0
        t1 = ow[j]["start"] if j < n else (t0 + 0.35 * (j - i))
        total = sum(len(w["text"]) for w in ow[i:j]) or 1
        t = t0
        for w in ow[i:j]:
            d = (t1 - t0) * len(w["text"]) / total
            w["start"], w["end"] = round(t, 3), round(t + d, 3)
            t += d
        i = j


# --------------------------------------------------------------------------- sorties
def caption_groups(words: list[dict], max_words: int = 5, max_chars: int = 24, max_dur: float = 2.4) -> list[dict]:
    """Groupes de sous-titres courts (TikTok) coupés sur la ponctuation et les changements de phrase."""
    groups, cur = [], []

    def flush():
        if cur:
            groups.append({"text": " ".join(w["text"] for w in cur), "start": cur[0]["start"], "end": cur[-1]["end"],
                           "words": [dict(w) for w in cur]})
            cur.clear()

    for w in words:
        if cur and (w["sent"] != cur[-1]["sent"] or w["para"] != cur[-1]["para"]
                    or len(cur) >= max_words
                    or len(" ".join(x["text"] for x in cur + [w])) > max_chars
                    or w["end"] - cur[0]["start"] > max_dur):
            flush()
        cur.append(w)
        if re.search(r"[,.:;!?…]$", w["text"]):
            flush()
    flush()
    if groups and groups[0]["start"] < 0.12:    # un sous-titre à 0 s paraît préexistant
        groups[0]["start"] = 0.12
    for a, b in zip(groups, groups[1:]):      # pas de trou visuel < 0,3 s entre deux sous-titres
        if 0 < b["start"] - a["end"] < 0.3:
            a["end"] = b["start"]
    return groups


def _ts(t: float, sep=",") -> str:
    h, r = divmod(max(t, 0), 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)):03d}"


def write_outputs(aligned: dict, out_dir: Path, stem: str = "sous-titres") -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = caption_groups(aligned["words"])
    srt = "\n".join(f"{i}\n{_ts(g['start'])} --> {_ts(g['end'])}\n{g['text']}\n" for i, g in enumerate(groups, 1))
    vtt = "WEBVTT\n\n" + "\n".join(f"{_ts(g['start'], '.')} --> {_ts(g['end'], '.')}\n{g['text']}\n" for g in groups)
    # Format « réponse Whisper OpenAI » : importable tel quel par `hyperframes transcribe <fichier>`
    whisper_json = {"text": " ".join(w["text"] for w in aligned["words"]),
                    "words": [{"word": w["text"], "start": w["start"], "end": w["end"]} for w in aligned["words"]],
                    "segments": [{"id": i, "start": g["start"], "end": g["end"], "text": g["text"]}
                                 for i, g in enumerate(groups)]}
    paths = {"srt": out_dir / f"{stem}.srt", "vtt": out_dir / f"{stem}.vtt",
             "json": out_dir / f"{stem}.json", "words": out_dir / f"{stem}.mots.json"}
    paths["srt"].write_text(srt, encoding="utf-8")
    paths["vtt"].write_text(vtt, encoding="utf-8")
    paths["json"].write_text(json.dumps(whisper_json, ensure_ascii=False, indent=1), encoding="utf-8")
    paths["words"].write_text(json.dumps({"groups": groups}, ensure_ascii=False, indent=1), encoding="utf-8")
    return paths
