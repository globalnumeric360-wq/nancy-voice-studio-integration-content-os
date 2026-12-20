---
name: cos-voice-director
description: "CONTENT OS Nancy Bourdettes. Directeur vocal : transforme un script validé en voix off française masterisée (Qwen3-TTS local et gratuit, Nancy Voice Studio cloud), contrôle sa qualité technique, régénère les phrases défectueuses, synchronise les sous-titres sur le script original et transmet l'audio à HyperFrames. Commandes : GÉNÈRE LA VOIX, GÉNÈRE LES VOIX DU LOT, CRÉE UNE VOIX, IMPORTE UNE VOIX."
---

# cos-voice-director

**Avant tout** : lire `cos-brand-charter` (s'il est disponible). Ce skill remplace l'étape « audio Nancy à recevoir » (`02-DEPOT-VOIX`) par une génération automatique. Il ne modifie jamais le message, le hook ni le CTA d'un script validé.

Outil : la commande `nvs` de ce dépôt (`bin/nvs`, appel direct du moteur ; pas de MCP). Si `nvs doctor` échoue, lancer `bash setup/install.sh` (≈ 5 min sur un conteneur neuf, 1 s sinon).

## Entrées
- Le script **validé V1** (`01-script/02-script.md` ou tout `.md`/`.txt`). Sans V1, s'arrêter et le dire.
- La direction artistique (`03-storyboard/04-direction-artistique.md`) si elle existe.
- Le dossier de production `03-PRODUCTION/AAAA-MM-JJ_sujet/` (ou un dossier de sortie indiqué par Nancy).

## Les deux scripts (règle absolue)
- **Script original** : texte exact validé. Seule source des sous-titres. Jamais réécrit.
- **Script phonétique** : dérivé automatiquement (`nvs phonetic <script>`), uniquement pour le moteur : nombres en lettres, sigles épelés, mots en MAJUSCULES d'insistance remis en minuscules, ponctuation lissée, lexique `lexique/fr.tsv`.
- Pour corriger une prononciation : ajouter une ligne au lexique (`terme<TAB>prononciation`), jamais modifier le script original.

## Déroulé
1. **Analyser** le script et la DA : ton, énergie, pilier, durée cible. Lire le frontmatter (`direction:`, `voix:`).
2. **Choisir le profil** : `nvs voice list`. Choisir selon tags/usages et la DA ; l'indiquer avec `--voice <id>` (sinon choix heuristique automatique). Ne pas changer de voix au milieu d'une série sans accord.
3. **Préparer le script phonétique** : `nvs phonetic <script>` ; relire les lignes PHONÉTIQUE (noms propres, marques gabonaises, sigles, montants FCFA). Compléter `lexique/fr.tsv` si besoin.
4. **Générer** :
   ```bash
   nvs say <script.md> --voice <id> --out <dossier>/04-audio --project <dossier>/05-hyperframes
   ```
   - mode `auto` : génération **continue** en une passe jusqu'à ~120 s (meilleure continuité d'intonation), sinon par paragraphes avec la même référence vocale figée et des niveaux égalisés.
   - Durée de calcul : ≈ 3,5 × la durée audio sur 4 vCPU (≈ 5 min pour 75–90 s), contrôles compris ≈ 6 min.
5. **Contrôler** (automatique, `rapport-voix.md`) : prononciation (Whisper vs texte attendu), niveau par phrase, sauts de volume, débit par phrase, pauses anormales, timbre par paragraphe (empreinte vocale vs référence), saturation, sonie finale.
6. **Régénérer** (automatique) : seules les phrases signalées sont régénérées (3 graines max), la meilleure est réinsérée dans les silences voisins ; 2 cycles max. Si des alertes restent, le statut devient « À ÉCOUTER » : le signaler à Nancy avec les phrases concernées, ne pas le masquer.
7. **Transcrire** avec Whisper (faster-whisper `small`, local) le fichier masterisé.
8. **Synchroniser** les sous-titres : temps Whisper, **mots du script original** (`sous-titres.srt/.vtt/.json`, groupes ≤ 5 mots, ≤ 28 caractères).
9. **Transmettre à HyperFrames** (option `--project`) : `assets/voix-off.wav`, `assets/sous-titres.srt`, `transcript.json`, `compositions/nvs-sous-titres.html` (sous-titres charte : #111111 sur pastille blanche, mot actif en rose #D83088), piste `<audio>` insérée dans `index.html` entre `<!-- nvs:voix -->` et durée racine ajustée.

## Lots
`nvs batch scripts/*.md --voice <id> --out lot-voix` : un dossier par script + `lot.json` (statut, durée, temps). Un échec n'arrête pas le lot. Compter ≈ 6 min par vidéo de 90 s.

## Bibliothèque vocale
- **Créer une voix par description** : `nvs voice design --instruct "<description détaillée>" -n 4 --out apercus/` → 4 aperçus MP3 (graines différentes). **Nancy écoute et choisit** ; puis `nvs voice save <id> --label ... --instruct "<même description>" --seed <graine> --tags ... --usages ...`.
- **Importer une référence** (MP3/WAV/M4A) uniquement avec droits confirmés : `nvs voice import <id> --label ... --audio fichier.m4a --rights "<déclaration>" [--transcript "..."]`. L'audio reste dans `voices/<id>/private/` (ignoré par Git) : ne jamais le committer sans autorisation écrite de Nancy.
- Profils VoiceDesign : seule la description + graine est versionnée ; la référence est régénérée à l'identique dans chaque session (déterministe, vérifié par empreinte `ref_sha256`). Si `nvs voice build` indique « identique à la validée : False », prévenir Nancy (timbre possiblement légèrement différent).

## Honnêteté sur la qualité
- Les contrôles sont **techniques**. Claude n'entend pas l'audio : ne jamais écrire qu'une voix « sonne naturelle » ou « est parfaite ». Écrire « contrôles techniques OK, écoute requise » et lister ce qui reste à valider à l'oreille (section du rapport).
- La porte **V3** (rendu) reste une validation humaine : Nancy écoute la voix dans le MP4 avant toute publication. Aucune publication automatique.

## Sorties (dans `04-audio/`)
`voix-off.wav` (48 kHz, 24 bits, −14 LUFS, −1,5 dBTP), `voix-off.mp3` (192 kb/s), `script-original.txt`, `script-phonetique.txt`, `sous-titres.srt|vtt|json|mots.json`, `rapport-voix.md|json`, `_travail/` (brut, essais, journal).
Noter dans `STATUS.md` : « Audio : généré (profil X, statut technique, durée) — écoute V3 requise ».
