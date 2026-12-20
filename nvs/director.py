"""Orchestration d'une voix off CONTENT OS : script -> voix masterisée -> sous-titres -> HyperFrames."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

from . import captions, hyperframes, master, pipeline, qc
from .phonetic import parse_script
from .profiles import Profile, pick_profile


def produce(script: Path, out_dir: Path, *, voice: str | None = None, project: Path | None = None,
            mode: str = "auto", seed: int | None = None, max_rounds: int = 2, stem: str = "voix-off") -> dict:
    t0 = time.time()
    script = Path(script)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta, paras = parse_script(script.read_text(encoding="utf-8"))
    if not paras:
        raise ValueError("Script vide")
    direction = " ".join(str(meta.get(k, "")) for k in ("direction", "voix", "pilier", "ton", "titre"))
    profile = Profile.load(voice or meta.get("voix") or "") if (voice or meta.get("voix")) else pick_profile(direction)

    # 1. deux scripts distincts, conservés côte à côte
    (out_dir / "script-original.txt").write_text("\n\n".join(p.original for p in paras) + "\n", encoding="utf-8")
    (out_dir / "script-phonetique.txt").write_text("\n\n".join(p.phonetic for p in paras) + "\n", encoding="utf-8")

    # 2. génération + contrôle + réparation
    work = out_dir / "_travail"
    g = pipeline.generate(paras, profile, work, mode=mode, seed=seed, max_rounds=max_rounds)

    # 3. mastering
    wav, mp3 = out_dir / f"{stem}.wav", out_dir / f"{stem}.mp3"
    m = master.master(g["raw"], wav, mp3)

    # 4. transcription du master + sous-titres sur le texte original + contrôle final (timbre inclus)
    aligned = captions.align(paras, captions.transcribe(wav))
    ref_emb = profile.embedding()
    final = qc.analyse(wav, aligned, ref_emb)
    cap_paths = captions.write_outputs(aligned, out_dir, stem="sous-titres")
    groups = json.loads(cap_paths["words"].read_text(encoding="utf-8"))["groups"]

    status = "OK technique" if not final["issues"] else "À ÉCOUTER (alertes)"
    meta_out = {
        "script": str(script), "profil": profile.id, "statut_technique": status,
        "duration_s": final["duration_s"], "wpm": final["wpm"], "loudness": m["output"],
        "fichiers": {"wav": str(wav), "mp3": str(mp3), **{k: str(v) for k, v in cap_paths.items()}},
        "temps_total_s": round(time.time() - t0, 1), "journal": g["log"],
        "controle_final": final,
    }
    # 5. HyperFrames
    if project:
        meta_out["hyperframes"] = hyperframes.handoff(Path(project), wav, cap_paths, groups, meta_out)
    (out_dir / "rapport-voix.json").write_text(json.dumps(meta_out, ensure_ascii=False, indent=1, default=str),
                                               encoding="utf-8")
    (out_dir / "rapport-voix.md").write_text(render_report(meta_out, aligned), encoding="utf-8")
    return meta_out


def render_report(r: dict, aligned: dict) -> str:
    f = r["controle_final"]
    L = [f"# Rapport voix off — {Path(r['script']).name}", "",
         f"- Profil vocal : `{r['profil']}`",
         f"- Statut : **{r['statut_technique']}** (contrôles techniques automatiques ; "
         "ils ne remplacent pas une écoute humaine)",
         f"- Durée : {f['duration_s']} s · débit {f['wpm']} mots/min",
         f"- Sonie : {r['loudness']['integrated_lufs']} LUFS intégrés · crête vraie "
         f"{r['loudness']['true_peak_dbfs']} dBTP · LRA {r['loudness']['lra_lu']} LU",
         f"- Homogénéité du niveau entre phrases : écart-type {f['level_std_db']} dB "
         f"(écart max {f['level_spread_db']} dB)",
         f"- Régularité du débit : coefficient de variation {f['rate_cv']}",
         f"- Timbre par paragraphe (similarité à la référence, 1 = identique) : "
         + ", ".join(f"§{t['para'] + 1} {t['cos']}" for t in f["timbre"]),
         f"- Mots du script retrouvés par Whisper : {f['words_timed_by_whisper']}/{f['words_total']}",
         f"- Temps de production : {r['temps_total_s']} s", "", "## Journal", ""]
    for e in r["journal"]:
        L.append("- " + ", ".join(f"{k} : {v}" for k, v in e.items()))
    L += ["", "## Alertes restantes", ""]
    if not f["issues"]:
        L.append("Aucune.")
    for i in f["issues"]:
        s = aligned["sentences"][i["sentence"]]["original"] if i.get("sentence") is not None else ""
        L.append(f"- **{i['type']}** — {i['detail']}" + (f" — « {s} »" if s else ""))
    L += ["", "## À valider à l'écoute (non vérifiable automatiquement)", "",
          "- naturel de l'intonation et justesse émotionnelle par rapport à la direction artistique",
          "- prononciation des noms propres et termes rares (ajouter au lexique `lexique/fr.tsv` si besoin)",
          "- respirations, attaques et fins de phrases autour des phrases remplacées (journal ci-dessus)"]
    return "\n".join(L) + "\n"
