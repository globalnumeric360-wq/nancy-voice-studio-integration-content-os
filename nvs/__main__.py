"""nvs — Nancy Voice Studio (cloud). Lancer `nvs --help`."""
from __future__ import annotations

import argparse
import glob
import json
import sys
import time
from pathlib import Path


def _p(o):
    print(json.dumps(o, ensure_ascii=False, indent=1, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nvs", description="Nancy Voice Studio — voix off CONTENT OS (Qwen3-TTS, local, gratuit)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("voice", help="bibliothèque de voix").add_subparsers(dest="vcmd", required=True)
    v.add_parser("list", help="lister les profils")
    d = v.add_parser("design", help="générer des aperçus d'une voix décrite (VoiceDesign)")
    d.add_argument("--instruct", required=True, help="description détaillée de la voix")
    d.add_argument("--out", default="apercus")
    d.add_argument("-n", type=int, default=4, help="nombre d'aperçus (graines différentes)")
    d.add_argument("--text", default=None, help="texte des aperçus")
    s = v.add_parser("save", help="enregistrer un aperçu choisi comme profil")
    s.add_argument("id")
    s.add_argument("--label", required=True)
    s.add_argument("--instruct", required=True)
    s.add_argument("--seed", type=int, required=True, help="graine de l'aperçu retenu")
    s.add_argument("--tags", default="")
    s.add_argument("--usages", default="")
    s.add_argument("--notes", default="")
    i = v.add_parser("import", help="importer une référence MP3/WAV/M4A (droits requis)")
    i.add_argument("id")
    i.add_argument("--label", required=True)
    i.add_argument("--audio", required=True)
    i.add_argument("--transcript", default=None, help="transcription exacte (sinon Whisper)")
    i.add_argument("--rights", required=True, help="déclaration de droits, ex. « voix de X, accord écrit du 12/12/2026 »")
    i.add_argument("--tags", default="")
    i.add_argument("--usages", default="")
    b = v.add_parser("build", help="(re)construire la référence en cache d'un ou de tous les profils")
    b.add_argument("id", nargs="?")

    g = sub.add_parser("say", help="générer une voix off à partir d'un texte ou d'un script")
    g.add_argument("script", help="fichier .md/.txt ou '-' pour stdin")
    g.add_argument("--voice", default=None)
    g.add_argument("--out", default="sortie-voix")
    g.add_argument("--project", default=None, help="projet HyperFrames à alimenter")
    g.add_argument("--mode", default="auto", choices=["auto", "continu", "paragraphes"])
    g.add_argument("--seed", type=int, default=None)
    g.add_argument("--rounds", type=int, default=2, help="cycles contrôle/réparation")

    bt = sub.add_parser("batch", help="générer un lot de scripts")
    bt.add_argument("scripts", nargs="+", help="fichiers ou motifs (ex. scripts/*.md)")
    bt.add_argument("--voice", default=None)
    bt.add_argument("--out", default="lot-voix")
    bt.add_argument("--mode", default="auto", choices=["auto", "continu", "paragraphes"])

    ph = sub.add_parser("phonetic", help="afficher le script phonétique d'un script")
    ph.add_argument("script")

    mt = sub.add_parser("master", help="masteriser un fichier audio existant")
    mt.add_argument("src")
    mt.add_argument("--out", required=True)

    sub.add_parser("doctor", help="vérifier l'installation")

    a = ap.parse_args(argv)

    if a.cmd == "voice":
        from . import profiles
        if a.vcmd == "list":
            _p([{"id": p.id, "label": p.label, "origine": p.origin, "tags": p.tags, "usages": p.usages}
                for p in profiles.list_profiles()])
        elif a.vcmd == "design":
            kw = {"text": a.text} if a.text else {}
            _p(profiles.design_previews(a.instruct, Path(a.out), n=a.n, **kw))
        elif a.vcmd == "save":
            p = profiles.create_design(a.id, a.label, a.instruct, a.seed, tags=_l(a.tags), usages=_l(a.usages),
                                       notes=a.notes)
            _p({"profil": p.id, "empreinte_reference": p.ref_sha256})
        elif a.vcmd == "import":
            p = profiles.import_reference(a.id, a.label, Path(a.audio), transcript=a.transcript, rights=a.rights,
                                          tags=_l(a.tags), usages=_l(a.usages))
            _p({"profil": p.id, "transcription_reference": p.ref_text})
        elif a.vcmd == "build":
            ps = [profiles.Profile.load(a.id)] if a.id else profiles.list_profiles()
            for p in ps:
                t = time.time()
                r = p.ensure_reference()
                print(f"{p.id}: référence prête en {time.time() - t:.1f} s ; identique à la validée : {r['reproducible']}")
    elif a.cmd == "say":
        from .director import produce
        src = Path(a.script)
        if a.script == "-":
            src = Path(a.out) / "script.md"
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_text(sys.stdin.read(), encoding="utf-8")
        r = produce(src, Path(a.out), voice=a.voice, project=Path(a.project) if a.project else None,
                    mode=a.mode, seed=a.seed, max_rounds=a.rounds)
        _summary(r)
    elif a.cmd == "batch":
        from .director import produce
        files = [f for pat in a.scripts for f in sorted(glob.glob(pat))]
        results = []
        for f in files:
            out = Path(a.out) / Path(f).stem
            try:
                r = produce(Path(f), out, voice=a.voice, mode=a.mode)
                results.append({"script": f, "statut": r["statut_technique"], "duree_s": r["duration_s"],
                                "temps_s": r["temps_total_s"], "dossier": str(out)})
            except Exception as e:  # un échec n'arrête pas le lot
                results.append({"script": f, "statut": f"ÉCHEC : {e}"})
            print(json.dumps(results[-1], ensure_ascii=False), flush=True)
        (Path(a.out) / "lot.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    elif a.cmd == "phonetic":
        from .phonetic import parse_script
        _, paras = parse_script(Path(a.script).read_text(encoding="utf-8"))
        for p in paras:
            for s in p.sentences:
                print(f"ORIGINAL   : {s.original}\nPHONÉTIQUE : {s.phonetic}\n")
    elif a.cmd == "master":
        from .master import master
        out = Path(a.out)
        _p(master(Path(a.src), out.with_suffix(".wav"), out.with_suffix(".mp3")))
    elif a.cmd == "doctor":
        from .paths import BIN_DIR, MODELS
        ok = {"moteur": (BIN_DIR / "qwen-tts").exists(), **{k: p.exists() for k, p in MODELS.items()}}
        try:
            import faster_whisper  # noqa
            ok["whisper"] = True
        except Exception:
            ok["whisper"] = False
        _p(ok)
        sys.exit(0 if all(ok.values()) else 1)


def _l(s):
    return [x.strip() for x in s.split(",") if x.strip()]


def _summary(r):
    f = r["controle_final"]
    print(json.dumps({"statut": r["statut_technique"], "profil": r["profil"], "duree_s": r["duration_s"],
                      "wpm": r["wpm"], "lufs": r["loudness"]["integrated_lufs"],
                      "alertes": [f"{i['type']}: {i['detail']}" for i in f["issues"]],
                      "temps_s": r["temps_total_s"], "fichiers": r["fichiers"],
                      "hyperframes": r.get("hyperframes")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
