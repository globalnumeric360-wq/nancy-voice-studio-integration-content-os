"""Montage automatique de la vidéo de test COS-004 à partir des sorties de `nvs say`.

Lit 05-hyperframes/voix-off.json + 04-audio/sous-titres.mots.json (temps de chaque mot du
script original), puis écrit index.html et compositions/scene-*.html : chaque animation est
calée sur le début réel de la phrase qu'elle illustre. Aucune intervention manuelle.

Usage : python3 build_cos004.py <dossier_production>
"""
import json
import re
import sys
from pathlib import Path

prod = Path(sys.argv[1])
hf = prod / "05-hyperframes"
meta = json.loads((hf / "voix-off.json").read_text(encoding="utf-8"))
groups = json.loads((prod / "04-audio" / "sous-titres.mots.json").read_text(encoding="utf-8"))["groups"]
DUR = round(float(meta["duration_s"]) + 0.6, 2)

# début de chaque phrase (ordre du script)
starts = {}
for g in groups:
    for w in g["words"]:
        k = (w["para"], w["sent"])
        starts.setdefault(k, w["start"])
S = [starts[k] for k in sorted(starts)]          # S[i] = début de la phrase i
assert len(S) == 20, f"20 phrases attendues, {len(S)} trouvées"

SCENES = [(0, 0), (1, 4), (2, 7), (3, 10), (4, 13), (5, 17), (6, 18)]   # (scène, 1re phrase)
bounds = []
for i, (_, first) in enumerate(SCENES):
    a = 0.0 if i == 0 else round(S[first] - 0.25, 2)
    b = DUR if i == len(SCENES) - 1 else round(S[SCENES[i + 1][1]] - 0.25, 2)
    bounds.append((a, b))


def rel(i, scene, d=0.0):
    """temps de la phrase i, relatif au début de la scène"""
    return round(max(S[i] - bounds[scene][0] + d, 0.0), 2)


CSS_COMMON = """
    #root { position: absolute; inset: 0; background: #F5F5F5; font-family: Inter, sans-serif; color: #111111; }
    #root .eyebrow { position: absolute; left: 120px; top: 330px; font-size: 30px; font-weight: 700;
      letter-spacing: .18em; text-transform: uppercase; color: #666666; }
    #root .title { position: absolute; left: 120px; right: 300px; font-family: "Playfair Display", serif;
      font-weight: 700; line-height: 1.08; color: #111111; }
    #root .body { position: absolute; left: 120px; right: 300px; font-size: 48px; font-weight: 700; line-height: 1.2; }
    #root .accent { color: #D83088; }
    #root .violet { color: #A84090; }
    #root .bar { position: absolute; height: 10px; border-radius: 5px;
      background: linear-gradient(135deg, #D83088 0%, #A84090 100%); transform-origin: left center; }
    #root .card { position: absolute; left: 120px; right: 300px; background: #FFFFFF; border: 2px solid #E6E6E6;
      border-radius: 28px; box-shadow: 0 10px 40px rgba(17,17,17,.06); }
"""


def scene(n, body, css, js):
    a, b = bounds[n]
    return f"""<template>
  <style>{CSS_COMMON}{css}
  </style>
  <div id="root" data-composition-id="scene-{n + 1}" data-width="1080" data-height="1920">
{body}
  </div>
  <script>
    (function () {{
      const tl = gsap.timeline({{ paused: true }});
{js}
      window.__timelines["scene-{n + 1}"] = tl;
    }})();
  </script>
</template>
"""


def store(prefix, x, filled):
    """vitrine de restaurant minimaliste (SVG) ; filled = clients visibles"""
    dots = ""
    if filled:
        pts = [(60, 250), (110, 230), (160, 255), (210, 235), (85, 300), (135, 290), (185, 305), (235, 285),
               (60, 350), (120, 345), (180, 355), (240, 340)]
        dots = "".join(f'<circle class="{prefix}-dot" cx="{cx}" cy="{cy}" r="16" fill="#111111"/>' for cx, cy in pts)
    return f"""    <svg id="{prefix}" style="position:absolute;left:{x}px;top:560px" width="300" height="420" viewBox="0 0 300 420">
      <rect x="10" y="60" width="280" height="350" rx="10" fill="#FFFFFF" stroke="#111111" stroke-width="6"/>
      <path d="M10 60 L40 10 L260 10 L290 60 Z" fill="#E6E6E6" stroke="#111111" stroke-width="6"/>
      <line x1="30" y1="200" x2="270" y2="200" stroke="#A6A6A6" stroke-width="4"/>
      {dots}
    </svg>"""


files = {}

# ---------------------------------------------------------------- scène 1 : hook (frame 0 lisible sans le son)
files[0] = scene(0, f"""    <div id="s1-eyebrow" class="eyebrow">Libreville · même menu</div>
    <div id="s1-title" class="title" style="top:390px;font-size:84px">Plein <span class="accent">ou</span> vide ?</div>
{store("s1-left", 120, True)}
{store("s1-right", 470, False)}
    <div id="s1-l1" class="body" style="top:1000px;left:120px;right:auto;width:300px;text-align:center;font-size:40px">PLEIN</div>
    <div id="s1-l2" class="body" style="top:1000px;left:470px;right:auto;width:300px;text-align:center;font-size:40px;color:#666666">VIDE</div>
    <div id="s1-q" class="title" style="top:390px;font-size:88px;opacity:0">Tu entres <span class="accent">où ?</span></div>""",
"""
    #root .s1-left-dot { opacity: 0; }""",
f"""      tl.fromTo("#s1-left", {{ y: 30 }}, {{ y: 0, duration: 0.6, ease: "power3.out" }}, 0);
      tl.fromTo("#s1-right", {{ y: 30 }}, {{ y: 0, duration: 0.6, ease: "power3.out" }}, 0.08);
      tl.fromTo("#s1-eyebrow", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, {rel(1, 0)});
      tl.to(".s1-left-dot", {{ opacity: 1, duration: 0.25, stagger: 0.07, ease: "power2.out" }}, {rel(2, 0)});
      tl.fromTo("#s1-right", {{ opacity: 1 }}, {{ opacity: 0.45, duration: 0.6 }}, {rel(2, 0, 1.0)});
      tl.to("#s1-title", {{ opacity: 0, y: -20, duration: 0.3 }}, {rel(3, 0, -0.2)});
      tl.fromTo("#s1-q", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {rel(3, 0)});""")

# ---------------------------------------------------------------- scène 2 : le raccourci
files[1] = scene(1, """    <div id="s2-eyebrow" class="eyebrow">Ton cerveau</div>
    <div id="s2-t1" class="title" style="top:400px;font-size:76px">Face à <span class="violet">l'incertitude</span></div>
    <svg style="position:absolute;left:120px;top:620px" width="660" height="236" viewBox="0 0 840 300">
      <path id="s2-long" d="M20 150 C 120 -40, 220 340, 330 150 S 540 -40, 640 150 S 760 300, 820 150" fill="none"
        stroke="#A6A6A6" stroke-width="8" stroke-linecap="round" pathLength="100" stroke-dasharray="100 120" stroke-dashoffset="110"/>
      <path id="s2-short" d="M20 150 L 820 150" fill="none" stroke="#D83088" stroke-width="12" stroke-linecap="round"
        pathLength="100" stroke-dasharray="100 120" stroke-dashoffset="110"/>
      <circle cx="20" cy="150" r="16" fill="#111111"/><circle cx="820" cy="150" r="16" fill="#111111"/>
    </svg>
    <div id="s2-t2" class="body" style="top:1000px;opacity:0">→ un <span class="accent">raccourci</span></div>
    <div id="s2-t3" class="title" style="top:400px;font-size:76px;opacity:0">Observer <span class="accent">les autres</span></div>""",
"",
f"""      tl.fromTo("#s2-t1", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, 0.1);
      tl.to("#s2-long", {{ strokeDashoffset: 0, duration: 1.6, ease: "power1.inOut", autoRound: false }}, {rel(5, 1)});
      tl.to("#s2-short", {{ strokeDashoffset: 0, duration: 0.5, ease: "power3.out", autoRound: false }}, {rel(5, 1, 1.4)});
      tl.fromTo("#s2-t2", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35 }}, {rel(5, 1, 1.5)});
      tl.to("#s2-t1", {{ opacity: 0, duration: 0.3 }}, {rel(6, 1, 1.2)});
      tl.to("#s2-t2", {{ opacity: 0, duration: 0.3 }}, {rel(6, 1, 1.2)});
      tl.fromTo("#s2-t3", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {rel(6, 1, 1.4)});""")

# ---------------------------------------------------------------- scène 3 : la preuve sociale
files[2] = scene(2, """    <div id="s3-eyebrow" class="eyebrow">Psychologie du consommateur</div>
    <div id="s3-t1" class="title" style="top:420px;font-size:96px">La preuve<br/>sociale</div>
    <div id="s3-bar" class="bar" style="left:120px;top:650px;width:440px"></div>
    <div id="s3-t2" class="body" style="top:780px;opacity:0">Le choix des autres<br/>= <span class="accent">une information</span></div>
    <div id="s3-card" class="card" style="top:780px;height:240px;opacity:0">
      <div style="position:absolute;left:44px;top:52px;font-family:'Playfair Display',serif;font-size:48px;font-weight:700">« Ici, on <span class="accent">mange bien</span>. »</div>
      <div style="position:absolute;left:60px;top:130px;font-size:30px;font-weight:700;color:#666666">dit une salle remplie, sans un mot</div>
    </div>""",
"",
f"""      tl.fromTo("#s3-eyebrow", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, 0.1);
      tl.fromTo("#s3-t1", {{ opacity: 0, y: 40 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: "power3.out" }}, {rel(7, 2, 1.2)});
      tl.fromTo("#s3-bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.6, ease: "power3.out" }}, {rel(7, 2, 1.6)});
      tl.fromTo("#s3-t2", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.4 }}, {rel(8, 2, 1.0)});
      tl.to("#s3-t2", {{ opacity: 0, duration: 0.3 }}, {rel(9, 2, -0.3)});
      tl.fromTo("#s3-card", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {rel(9, 2)});""")

# ---------------------------------------------------------------- scène 4 : la confiance
files[3] = scene(3, f"""    <div id="s4-eyebrow" class="eyebrow">Le restaurant vide</div>
{store("s4-store", 300, False)}
    <div id="s4-t1" class="title" style="top:400px;font-size:76px">Le signal <span class="violet">inverse</span></div>
    <div id="s4-t2" class="title" style="top:400px;font-size:76px;opacity:0">Avant le plat…</div>
    <div id="s4-t3" class="title" style="top:1000px;font-size:80px;opacity:0;text-align:center"><span class="accent">la confiance</span></div>""",
"",
f"""      tl.fromTo("#s4-t1", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, 0.1);
      tl.fromTo("#s4-store", {{ opacity: 1, scale: 1 }}, {{ opacity: 0.35, scale: 0.94, duration: 1.2, ease: "power2.inOut" }}, {rel(10, 3, 1.0)});
      tl.to("#s4-t1", {{ opacity: 0, duration: 0.3 }}, {rel(11, 3, -0.3)});
      tl.fromTo("#s4-t2", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {rel(11, 3)});
      tl.fromTo("#s4-t3", {{ opacity: 0, scale: 0.9 }}, {{ opacity: 1, scale: 1, duration: 0.5, ease: "back.out(1.6)" }}, {rel(12, 3, 0.5)});""")

# ---------------------------------------------------------------- scène 5 : les signes (PME)
cards = ["Avis authentiques", "Clients qui reviennent", "Témoignages réels", "Activité visible"]
card_html = "\n".join(
    f"""    <div id="s5-c{i}" class="card" style="top:{600 + i * 120}px;height:96px;opacity:0">
      <div style="position:absolute;left:40px;top:24px;width:48px;height:48px;border-radius:24px;background:linear-gradient(135deg,#D83088 0%,#A84090 100%)"></div>
      <svg style="position:absolute;left:52px;top:38px" width="24" height="20" viewBox="0 0 24 20"><path d="M2 10 L9 17 L22 3" stroke="#FFFFFF" stroke-width="4" fill="none" stroke-linecap="round"/></svg>
      <div style="position:absolute;left:110px;top:24px;font-size:36px;font-weight:700">{c}</div>
    </div>""" for i, c in enumerate(cards))
# phrase 16 : apparition de chaque carte sur le mot correspondant
w16 = [w for g in groups for w in g["words"] if (w["para"], w["sent"]) == sorted(starts)[16]]
anchors = []
for c in ("authentiques", "reviennent", "témoignages", "visible"):
    t = next((w["start"] for w in w16 if c in w["text"].lower()), S[16])
    anchors.append(round(t - bounds[4][0] - 0.3, 2))
files[4] = scene(4, f"""    <div id="s5-eyebrow" class="eyebrow">Pour une PME</div>
    <div id="s5-t1" class="title" style="top:400px;font-size:68px">Ta qualité est <span class="violet">invisible</span></div>
    <div id="s5-t2" class="title" style="top:400px;font-size:68px;opacity:0">Il voit <span class="accent">des signes</span></div>
{card_html}""",
"",
f"""      tl.fromTo("#s5-eyebrow", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, 0.1);
      tl.fromTo("#s5-t1", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {rel(14, 4, -0.1)});
      tl.to("#s5-t1", {{ opacity: 0, duration: 0.25 }}, {rel(15, 4, -0.25)});
      tl.fromTo("#s5-t2", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: "power3.out" }}, {rel(15, 4)});
""" + "\n".join(f'      tl.fromTo("#s5-c{i}", {{ opacity: 0, x: -40 }}, {{ opacity: 1, x: 0, duration: 0.4, ease: "power3.out" }}, {max(a, 0.1)});'
                for i, a in enumerate(anchors)))

# ---------------------------------------------------------------- scène 6 : la question
files[5] = scene(5, """    <div id="s6-eyebrow" class="eyebrow">Une seule question</div>
    <div id="s6-card" class="card" style="top:460px;height:520px">
      <div id="s6-q" style="position:absolute;left:50px;right:50px;top:70px;font-family:'Playfair Display',serif;font-size:62px;font-weight:700;line-height:1.12">Que voit ton <span class="accent">futur client</span> avant de te faire confiance ?</div>
    </div>""",
"",
"""      tl.fromTo("#s6-eyebrow", { opacity: 0 }, { opacity: 1, duration: 0.4 }, 0.1);
      tl.fromTo("#s6-card", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, 0.2);
      tl.fromTo("#s6-q", { opacity: 0 }, { opacity: 1, duration: 0.5 }, 1.2);""")

# ---------------------------------------------------------------- scène 7 : CTA
files[6] = scene(6, f"""    <div id="s7-eyebrow" class="eyebrow">Ressource gratuite</div>
    <div id="s7-card" class="card" style="top:420px;height:330px">
      <div style="position:absolute;left:50px;top:50px;font-family:'Playfair Display',serif;font-size:54px;font-weight:700;line-height:1.1">Checklist de<br/>preuve sociale</div>
      <div style="position:absolute;left:50px;top:230px;font-size:32px;font-weight:700;color:#666666">pour un commerce</div>
    </div>
    <div id="s7-cta" style="position:absolute;left:120px;right:300px;top:820px;height:200px;border-radius:30px;background:#111111;opacity:0">
      <div style="position:absolute;left:0;right:0;top:34px;text-align:center;font-size:34px;font-weight:700;color:#FFFFFF">Écris en commentaire</div>
      <div style="position:absolute;left:0;right:0;top:90px;text-align:center;font-size:62px;font-weight:900;letter-spacing:.04em;color:#D83088">AFFLUENCE</div>
    </div>""",
"",
f"""      tl.fromTo("#s7-eyebrow", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, 0.1);
      tl.fromTo("#s7-card", {{ opacity: 0, y: 40 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, 0.3);
      tl.fromTo("#s7-cta", {{ opacity: 0, scale: 0.92 }}, {{ opacity: 1, scale: 1, duration: 0.5, ease: "back.out(1.6)" }}, {rel(19, 6)});""")

(hf / "compositions").mkdir(exist_ok=True)
hosts = []
for n, (a, b) in enumerate(bounds):
    (hf / "compositions" / f"scene-{n + 1}.html").write_text(files[n], encoding="utf-8")
    hosts.append(f'      <div id="scene-{n + 1}" data-composition-id="scene-{n + 1}" data-composition-src="compositions/scene-{n + 1}.html" '
                 f'data-start="{a}" data-duration="{round(b - a, 2)}" data-track-index="1" data-track-kind="graphics" '
                 f'data-width="1080" data-height="1920"></div>')

idx = hf / "index.html"
h = idx.read_text(encoding="utf-8")
h = re.sub(r"\s*<!-- scenes -->.*?<!-- /scenes -->", "", h, flags=re.S)
h = h.replace("<!-- nvs:voix -->", "<!-- scenes -->\n" + "\n".join(hosts) + "\n      <!-- /scenes -->\n      <!-- nvs:voix -->", 1)
h = re.sub(r'(<div[^>]*id="root"[^>]*data-duration=")[\d.]+', rf"\g<1>{DUR}", h, count=1)
idx.write_text(h, encoding="utf-8")
print(json.dumps({"duree": DUR, "scenes": bounds}, ensure_ascii=False))
