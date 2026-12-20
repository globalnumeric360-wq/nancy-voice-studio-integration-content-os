"""Transmission directe de la voix off et des sous-titres à un projet HyperFrames.

Écrit dans <projet>/ :
  assets/voix-off.wav           voix masterisée (48 kHz)
  assets/sous-titres.srt        sous-titres (texte ORIGINAL)
  transcript.json               transcription mot à mot (convention HyperFrames)
  compositions/nvs-sous-titres.html  sous-composition de sous-titres aux couleurs de la charte
  voix-off.json                 métadonnées (durée, profil, rapport)
et, si index.html existe, insère/actualise entre balises <!-- nvs:voix --> la piste audio
et les sous-titres, puis allonge la durée de la composition racine si nécessaire.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

from .paths import HOME

CAPTION_TEMPLATE = """<template>
  <style>
    /* Charte CONTENT OS : texte #111111 sur pastille blanche, mot prononcé en rose #D83088 */
    #root { position: absolute; inset: 0; font-family: Inter, sans-serif; }
    #root .cap { position: absolute; left: 120px; right: 300px; bottom: {bottom}px; text-align: center; opacity: 0;
      overflow: visible; }
    #root .box { display: inline-block; background: #FFFFFF; color: #111111; font-weight: 700;
      font-size: {size}px; line-height: 1.18; padding: 14px 28px; border-radius: 18px; max-width: 660px;
      box-shadow: 0 6px 24px rgba(17,17,17,.14); }
    #root .w.on { color: #D83088; }
  </style>
  <div id="root" data-composition-id="nvs-sous-titres" data-width="1080" data-height="1920">
{groups_html}
  </div>
  <script>
    (function () {
      const tl = gsap.timeline({ paused: true });
      const G = {groups_json};
      G.forEach((g, i) => {
        const el = document.getElementById("nvs-cap" + i);
        tl.set(el, { opacity: 1, visibility: "visible" }, g.start);
        tl.set(el, { opacity: 0, visibility: "hidden" }, g.end);
        g.words.forEach((w, j) => {
          const we = document.getElementById("nvs-cap" + i + "w" + j);
          tl.set(we, { attr: { class: "w on" } }, w.start);
          tl.set(we, { attr: { class: "w" } }, Math.min(w.end, g.end));
        });
      });
      window.__timelines["nvs-sous-titres"] = tl;
    })();
  </script>
</template>
"""


def caption_composition(groups: list[dict], duration: float, bottom: int = 700, size: int = 50) -> str:
    """bottom=700 : bas des sous-titres à y≈1220 ; colonne x 120→780 : zone sûre commune TikTok/Reels/Shorts."""
    rows = []
    for i, g in enumerate(groups):
        ws = "".join(f'<span class="w" id="nvs-cap{i}w{j}">{html.escape(w["text"])}</span> '
                     for j, w in enumerate(g["words"]))
        rows.append(f'    <div class="cap" id="nvs-cap{i}"><span class="box">{ws.strip()}</span></div>')
    slim = [{"start": round(g["start"], 3), "end": round(g["end"], 3),
             "words": [{"start": round(w["start"], 3), "end": round(w["end"], 3)} for w in g["words"]]}
            for g in groups]
    return (CAPTION_TEMPLATE.replace("{groups_html}", "\n".join(rows))
            .replace("{groups_json}", json.dumps(slim))
            .replace("{bottom}", str(bottom)).replace("{size}", str(size)))


def vendor_gsap(project: Path):
    src = HOME / "node" / "node_modules" / "gsap" / "dist" / "gsap.min.js"
    dst = project / "vendor" / "gsap.min.js"
    if src.exists() and not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)


def handoff(project: Path, voice_wav: Path, captions: dict, groups: list[dict], meta: dict) -> dict:
    project = Path(project)
    (project / "assets").mkdir(parents=True, exist_ok=True)
    (project / "compositions").mkdir(parents=True, exist_ok=True)
    vendor_gsap(project)
    dur = float(meta["duration_s"])
    shutil.copy(voice_wav, project / "assets" / "voix-off.wav")
    shutil.copy(captions["srt"], project / "assets" / "sous-titres.srt")
    shutil.copy(captions["json"], project / "transcript.json")
    (project / "compositions" / "nvs-sous-titres.html").write_text(caption_composition(groups, dur), encoding="utf-8")
    (project / "voix-off.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    idx = project / "index.html"
    injected = False
    if idx.exists():
        h = idx.read_text(encoding="utf-8")
        block = ("<!-- nvs:voix -->\n"
                 f'      <audio id="nvs-voix-off" src="assets/voix-off.wav" data-start="0" data-duration="{dur:.2f}" '
                 'data-track-index="4" data-volume="1"></audio>\n'
                 f'      <div id="nvs-sous-titres" data-composition-id="nvs-sous-titres" '
                 f'data-composition-src="compositions/nvs-sous-titres.html" data-start="0" data-duration="{dur:.2f}" '
                 'data-track-index="3" data-track-kind="captions" data-width="1080" data-height="1920" '
                 'style="z-index:50"></div>\n'
                 "      <!-- /nvs:voix -->")
        if "<!-- nvs:voix -->" in h:
            h = re.sub(r"<!-- nvs:voix -->.*?<!-- /nvs:voix -->", block, h, flags=re.S)
        else:
            m = re.search(r'(<div[^>]*data-composition-id="[^"]+"[^>]*>)', h)
            if m:
                h = h[: m.end()] + "\n      " + block + h[m.end():]
        # durée racine >= durée de la voix
        def fix(mm):
            tag = mm.group(0)
            d = re.search(r'data-duration="([\d.]+)"', tag)
            if d and float(d.group(1)) < dur:
                tag = tag.replace(d.group(0), f'data-duration="{dur:.2f}"')
            return tag
        h = re.sub(r'<div[^>]*id="root"[^>]*>', fix, h, count=1)
        # GSAP servi localement (pas de CDN : rendu hors ligne et réseau cloud restreint)
        h = re.sub(r'<script src="https://cdn\.jsdelivr\.net/npm/gsap@[^"]+"></script>',
                   '<script src="vendor/gsap.min.js"></script>', h)
        idx.write_text(h, encoding="utf-8")
        injected = True
    return {"project": str(project), "index_updated": injected, "duration_s": dur}
