# Nancy Voice Studio — cloud (CONTENT OS)

Voix off françaises automatiques pour les vidéos motion design CONTENT OS, dans n'importe quelle
session Claude Code Cloud, sans le PC de production, sans abonnement ni API payante.

- Moteur : [qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp) (Qwen3-TTS 12 Hz, CPU), commit figé.
- Modèles : [Serveurperso/Qwen3-TTS-GGUF](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF), révision figée,
  SHA-256 vérifiés — Talker 1.7B **VoiceDesign Q4_K_M** + 1.7B **Base Q4_K_M** + tokenizer 12 Hz Q8_0 (2,7 Go).
- Transcription : faster-whisper `small` (local). Mastering : FFmpeg. Montage : HyperFrames (local).

## Installation (automatique)

Le hook `.claude/hooks/session-start.sh` lance `setup/install.sh` au démarrage de chaque session cloud :
compilation du moteur (~40 s), téléchargement vérifié des modèles (~2 min), Whisper, HyperFrames + GSAP.
Idempotent : ~1 s quand tout est déjà là. À la main : `bash setup/install.sh`, puis `bin/nvs doctor`.

Réseau requis (déjà autorisé par défaut) : github.com, huggingface.co (+ CDN `*.hf.co`), pypi.org,
registry.npmjs.org. Aucun secret, aucune clé.

## Commandes

```bash
nvs voice list                                   # bibliothèque de voix
nvs voice design --instruct "…" -n 4 --out apercus/   # 4 aperçus d'une voix décrite
nvs voice save <id> --label … --instruct "…" --seed <graine retenue>
nvs voice import <id> --label … --audio ref.m4a --rights "…"   # référence dont on détient les droits
nvs phonetic script.md                           # script original vs script phonétique
nvs say script.md --voice <id> --out 04-audio --project 05-hyperframes
nvs batch scripts/*.md --voice <id> --out lot-voix
nvs master brut.wav --out final                  # mastering seul
```

Le skill projet **`cos-voice-director`** (`.claude/skills/`) décrit le déroulé complet pour Claude.

## Comment les défauts de l'ancien Nancy Voice Studio sont traités

| Défaut | Traitement |
|---|---|
| Changements de timbre entre paragraphes | La voix est créée une fois (VoiceDesign), figée comme référence, puis **toute la production passe par le modèle Base en clonage ICL** sur cette référence. Contrôle : empreinte vocale de chaque paragraphe comparée à la référence. |
| Intonation qui change brusquement | Génération **continue en une passe** jusqu'à ~120 s ; au-delà, segments par paragraphe avec la même référence. Les réparations ne remplacent qu'une phrase, coupée dans les silences voisins. |
| Variations soudaines de volume | Niveau mesuré phrase par phrase (alerte > 4 dB entre voisines), phrases régénérées et recalées en gain ; compression douce + EBU R128 (−14 LUFS, −1,5 dBTP) + limiteur. |
| Prononciations incorrectes | Script phonétique séparé (nombres, heures, %, FCFA, sigles, mots en MAJUSCULES, lexique `lexique/fr.tsv`) ; Whisper compare ce qui est dit au texte attendu (tolérant aux homophones) et signale les écarts réels. |
| Pauses / accélérations artificielles | Débit mesuré par phrase (syllabes/s hors pauses, alerte ±35 %), silences > 1,4 s dans un paragraphe signalés ; phrases régénérées. |

Ces contrôles sont **techniques**. Ils ne remplacent pas l'écoute : la porte V3 reste humaine.

## Confidentialité

Aucun audio, modèle ni latent vocal n'est versionné (`.gitignore`). Les profils VoiceDesign ne contiennent que
la description, la graine et la phrase de référence : la référence est régénérée à l'identique (vérifié par
empreinte). Les références importées restent dans `voices/<id>/private/` (ignoré par Git).

## Structure

```
bin/nvs                      CLI
nvs/                         phonetic · engine · profiles · pipeline · qc · master · captions · hyperframes · director
voices/<id>/profile.json     bibliothèque vocale
lexique/fr.tsv               prononciations
setup/                       install.sh · models.lock · patches/
.claude/skills/cos-voice-director/SKILL.md
.claude/hooks/session-start.sh
tests/                       script de test + montage automatique de la vidéo de validation
docs/RAPPORT.md              rapport de validation
```
