"""Bibliothèque de profils vocaux.

Deux origines :
- design  : voix créée par description (VoiceDesign). Le profil versionné contient la
            description, la graine et la phrase de référence ; la référence audio est
            régénérée à l'identique dans chaque session (génération déterministe), puis
            figée et encodée pour le modèle Base (clonage ICL). Aucun audio dans Git.
- import  : référence MP3/WAV/M4A fournie (droits confirmés). L'audio reste dans
            voices/<id>/private/ (ignoré par Git) sauf autorisation explicite.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import engine
from .paths import VOICE_CACHE, VOICES_DIR

REF_TEXT_FR = ("Dans une entreprise, chaque décision commerciale repose sur une question simple : "
               "qu'est-ce qui pousse réellement un client à acheter ? "
               "La réponse est souvent plus subtile qu'on ne le pense.")

PREVIEW_TEXT_FR = ("Bonjour. Aujourd'hui, je vais vous montrer pourquoi la plupart des entreprises "
                   "perdent leurs clients avant même de les avoir convaincus. Et surtout, comment l'éviter.")


@dataclass
class Profile:
    id: str
    label: str
    origin: str                     # design | import
    lang: str = "French"
    instruct: str = ""              # design
    design_seed: int = 0            # design
    ref_text: str = REF_TEXT_FR
    ref_audio: str = ""             # import : chemin relatif au dossier du profil
    gen_seed: int = 7               # graine de production par défaut
    temp: float | None = None
    tags: list[str] = field(default_factory=list)
    usages: list[str] = field(default_factory=list)
    notes: str = ""
    ref_sha256: str = ""            # empreinte de la référence validée (contrôle de reproductibilité)
    rights: str = ""                # import : déclaration de droits

    # ------------------------------------------------------------------ io
    @property
    def dir(self) -> Path:
        return VOICES_DIR / self.id

    @property
    def cache(self) -> Path:
        return VOICE_CACHE / self.id

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "profile.json").write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n",
                                               encoding="utf-8")

    @classmethod
    def load(cls, pid: str) -> "Profile":
        p = VOICES_DIR / pid / "profile.json"
        if not p.exists():
            raise FileNotFoundError(f"Profil inconnu : {pid} (voir `nvs voice list`)")
        d = json.loads(p.read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    # ------------------------------------------------------------------ référence
    def ensure_reference(self, force: bool = False) -> dict:
        """Retourne {spk, rvq, txt, wav} prêts pour le clonage ICL (construits si besoin)."""
        c = self.cache
        c.mkdir(parents=True, exist_ok=True)
        wav, txt = c / "ref.wav", c / "ref.txt"
        if force or not (wav.exists() and wav.with_suffix(".spk").exists()):
            if self.origin == "design":
                engine.synthesize(self.ref_text, wav, mode="voicedesign", instruct=self.instruct,
                                  seed=self.design_seed, lang=self.lang)
            else:
                src = self.dir / self.ref_audio
                if not src.exists():
                    raise FileNotFoundError(
                        f"Référence privée absente de cette session : {src}. "
                        "Elle n'est pas versionnée ; importe-la à nouveau avec `nvs voice import`.")
                engine.to_wav(src, wav)
            txt.write_text(self.ref_text, encoding="utf-8")
            engine.encode_reference(wav)
        sha = hashlib.sha256(engine.load(wav).tobytes()).hexdigest()[:16]
        ref = {"wav": wav, "spk": wav.with_suffix(".spk"), "rvq": wav.with_suffix(".rvq"), "txt": txt, "sha": sha}
        ref["reproducible"] = (not self.ref_sha256) or self.ref_sha256 == sha
        return ref

    def embedding(self) -> np.ndarray:
        return np.fromfile(self.ensure_reference()["spk"], dtype=np.float32)


def list_profiles() -> list[Profile]:
    out = []
    for p in sorted(VOICES_DIR.glob("*/profile.json")):
        try:
            out.append(Profile.load(p.parent.name))
        except Exception:
            pass
    return out


def slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "voix"


# ---------------------------------------------------------------------- création
def design_previews(instruct: str, out_dir: Path, n: int = 4, seeds: list[int] | None = None,
                    text: str = PREVIEW_TEXT_FR, lang: str = "French") -> list[dict]:
    """Génère n aperçus d'une même description avec des graines différentes."""
    seeds = seeds or [11, 23, 42, 77, 101, 137, 199, 256][:n]
    out_dir.mkdir(parents=True, exist_ok=True)
    res = []
    for s in seeds:
        wav = out_dir / f"apercu_seed{s}.wav"
        r = engine.synthesize(text, wav, mode="voicedesign", instruct=instruct, seed=s, lang=lang)
        mp3 = wav.with_suffix(".mp3")
        engine.subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True)
        res.append({"seed": s, "wav": str(wav), "mp3": str(mp3), "seconds": round(r.seconds, 2)})
    return res


def create_design(pid: str, label: str, instruct: str, seed: int, *, tags=(), usages=(), lang="French",
                  ref_text: str = REF_TEXT_FR, notes: str = "") -> Profile:
    p = Profile(id=slug(pid), label=label, origin="design", lang=lang, instruct=instruct, design_seed=seed,
                ref_text=ref_text, tags=list(tags), usages=list(usages), notes=notes)
    ref = p.ensure_reference(force=True)
    p.ref_sha256 = ref["sha"]
    p.save()
    return p


def import_reference(pid: str, label: str, audio: Path, *, transcript: str | None, rights: str,
                     tags=(), usages=(), lang="French", max_seconds: float = 15.0) -> Profile:
    """Importe une référence (MP3/WAV/M4A…). Elle est convertie, débarrassée des silences,
    limitée à ~15 s (fenêtre la plus stable), puis transcrite si besoin."""
    if not rights.strip():
        raise ValueError("Déclaration de droits obligatoire (--rights) pour importer une voix.")
    p = Profile(id=slug(pid), label=label, origin="import", lang=lang, rights=rights,
                tags=list(tags), usages=list(usages))
    priv = p.dir / "private"
    priv.mkdir(parents=True, exist_ok=True)
    (p.dir / ".gitignore").write_text("private/\n")
    raw = priv / ("source" + Path(audio).suffix.lower())
    shutil.copy(audio, raw)
    clean = priv / "reference.wav"
    engine.subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-ac", "1", "-ar", "24000",
                           "-af", "highpass=f=60,silenceremove=start_periods=1:start_threshold=-45dB:"
                                  "stop_periods=-1:stop_duration=0.6:stop_threshold=-45dB,"
                                  "loudnorm=I=-20:TP=-3",
                           "-t", str(max_seconds), "-c:a", "pcm_s16le", str(clean)], check=True)
    if not transcript:
        from .captions import transcribe
        transcript = " ".join(w["word"].strip() for w in transcribe(clean)["words"])
    p.ref_text = transcript.strip()
    p.ref_audio = "private/reference.wav"
    ref = p.ensure_reference(force=True)
    p.ref_sha256 = ref["sha"]
    p.save()
    return p


def pick_profile(direction: str, profiles: list[Profile] | None = None) -> Profile:
    """Choix heuristique : recouvrement entre la direction artistique et tags/usages du profil.
    Le skill cos-voice-director peut toujours imposer un profil explicitement."""
    profiles = profiles or list_profiles()
    if not profiles:
        raise RuntimeError("Aucun profil vocal. Crée-en un avec `nvs voice design`.")
    words = set(re.findall(r"\w+", direction.lower()))

    def score(p: Profile):
        vocab = " ".join(p.tags + p.usages).lower()
        return sum(1 for w in words if len(w) > 3 and w in vocab) + (0.5 if "defaut" in p.tags else 0)

    return max(profiles, key=score)
