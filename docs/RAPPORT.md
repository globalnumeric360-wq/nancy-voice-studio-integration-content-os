# Rapport de validation — Nancy Voice Studio cloud (20/12/2026)

Tous les tests ci-dessous ont été exécutés **dans Claude Code Cloud** (Ubuntu 24.04, 4 vCPU Xeon 2,1 GHz,
15 Go RAM, sans GPU). Aucun test n'a été fait sur Windows.

## 1. Audit

| Élément | Résultat |
|---|---|
| `C:\QwenTTS`, `C:\QwenTTS\Studio`, `C:\Users\Administrator\Videos\CONTENT-OS` | **Non audités** : ton PC est visible mais refusé, car Claude y tourne en administrateur. Rien n'a été lu ni modifié sur le PC. |
| Skills CONTENT OS (cloud) | 6 skills `cos-` présents (brand-charter, content-strategist, scriptwriter, research-references, creative-director, storyboard-designer). `cos-video-producer-qc`, `cos-publishing-manager`, `cos-growth-analyst` sont cités par la charte mais absents de la session. |
| Scripts CONTENT OS | Le calendrier « CONTENT OS — Mois 01 » (Google Drive) liste 120 vidéos, toutes « Script : À faire ». Aucun script validé V1 n'est accessible depuis le cloud. |
| Workflow HyperFrames | Reconstitué depuis la charte (dossier `05-hyperframes`, rendu 1080×1920, 30 i/s) et la CLI HyperFrames 0.10.56. |

## 2. Fonctionnalités opérationnelles (vérifiées)

| Fonction | État | Preuve |
|---|---|---|
| Installation reproductible cloud | ✅ | à froid : 2 min 28 (moteur + 2,7 Go de modèles SHA-256) ; à chaud : 1–2 s |
| VoiceDesign 1.7B Q4_K_M (voix par description) | ✅ | 4 aperçus générés |
| Base 1.7B Q4_K_M (clonage ICL sur référence figée) | ✅ | toute la production |
| Profils vocaux réutilisables | ✅ | `nancy-premium` reconstruit à l'identique (empreinte égale) depuis une installation vierge |
| Import de références MP3/WAV/M4A | ⚠️ codé, **non testé** | aucune référence fournie avec droits |
| Aperçus multiples | ✅ | `nvs voice design -n 4` |
| Script complet / lots | ✅ / ⚠️ | script complet testé ; `nvs batch` codé, non exécuté sur plusieurs scripts |
| Export WAV + MP3 | ✅ | WAV 48 kHz 24 bits stéréo, MP3 192 kb/s |
| Script phonétique séparé du script original | ✅ | 3 mots transformés (PME, checklist, AFFLUENCE) ; sous-titres sur l'original |
| Contrôle qualité technique | ✅ | prononciation, volume, sauts, débit, pauses, timbre, saturation, sonie |
| Régénération ciblée | ✅ | défauts injectés : 4 alertes → 0 |
| Mastering FFmpeg | ✅ | −14,0 LUFS, −1,5 dBTP, dans le master **et** dans le MP4 |
| Whisper + sous-titres synchronisés | ✅ | 196/202 mots horodatés par Whisper, 6 interpolés |
| Transmission HyperFrames | ✅ | audio + sous-titres injectés automatiquement, `check` à 0 erreur |
| Vidéo motion design complète | ✅ | `COS-004_test_v1.mp4`, 78,8 s, sans intervention manuelle |

## 3. Performances mesurées (4 vCPU)

| Étape | Mesure |
|---|---|
| Génération voix (RTF) | 3,3 à 3,7 × la durée audio (77,9 s d'audio en 291 s) |
| Patch threads (2 → 4 threads) | décodage audio −45 %, total −10 %, audio identique au bit près |
| Création d'un profil (référence + encodage) | 38–40 s |
| Whisper small (75 s d'audio) | 19–21 s |
| Contrôle de timbre (7 paragraphes) | ~17 s |
| Mastering | ~4 s |
| `nvs say` complet (78 s de voix) | **6 min 18** |
| Réparation de 3 phrases | 2 min 36 |
| Rendu HyperFrames 1080×1920, 30 i/s, 78,8 s | 1 min 56 |
| **Vidéo complète, script → MP4** | **≈ 9 min** → 10 vidéos ≈ 1 h 30 en séquentiel |

## 4. Résultats qualité (techniques) du test COS-004

- Génération continue en une passe (78 s) : 0 alerte, aucune réparation nécessaire.
- Niveau entre phrases : écart-type 0,52 dB (max 2,06 dB). Débit : coefficient de variation 0,13.
- Timbre par paragraphe vs référence : 0,957 à 0,968 (seuil d'alerte 0,80).
- Défaut réel trouvé lors du premier essai : « AFFLUENCE » en majuscules prononcé « é-é-effluence »
  → corrigé par le script phonétique (minuscules) ; plus signalé ensuite.

**Aucune validation perceptive n'a été faite** : Claude ne peut pas écouter. Les chiffres ci-dessus mesurent
des symptômes, pas le naturel, l'émotion ou l'adéquation à la marque.

## 5. Blocages et limites restants

1. **PC non accessible** (Claude en administrateur) : l'audit de `C:\QwenTTS` et la reprise des réglages de
   Nancy Voice Studio Windows restent à faire si utiles.
2. **Choix de la voix** : `nancy-premium` (graine 42) est un choix technique provisoire ; 4 aperçus attendent
   l'écoute de Nancy.
3. **Scripts validés** : aucun dans le cloud. La vidéo de test utilise un script de test non validé V1.
4. **Reproductibilité inter-machines** : vérifiée sur ce type de CPU. Sur une autre famille de processeur,
   la référence pourrait différer légèrement ; `nvs voice build` le détecte (« identique : False »). Option :
   autoriser le versionnement des latents de référence (`.spk/.rvq`, 11 Ko, voix synthétique).
5. **Contraintes de durée** : ~9 min par vidéo ; 10 vidéos tiennent dans une session, mais au-delà d'une
   quarantaine par jour il faudra paralléliser sur plusieurs sessions.
6. **Musique et effets** : non intégrés tant que `00-SYSTEME\sons\REGISTRE-DROITS.md` n'est pas accessible.
7. **Portes de validation** : la charte impose V1/V2/V3 humaines ; l'objectif « produis les dix vidéos de
   demain » est compatible si les scripts du lot sont déjà validés V1/V2, la V3 restant une écoute/visionnage.
