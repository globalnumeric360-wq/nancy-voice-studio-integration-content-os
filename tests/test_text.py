"""Tests rapides (sans moteur) : python3 tests/test_text.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nvs.phonetic import to_phonetic, parse_script, keys
from nvs.captions import align, caption_groups, sound

def test_phonetic():
    assert to_phonetic("Écris AFFLUENCE en commentaire.") == "Écris affluence en commentaire."
    assert "dix mille francs" in to_phonetic("10 000 FCFA")
    assert "sept heures trente" in to_phonetic("à 07:30")
    assert "trois virgule cinq pour cent" in to_phonetic("3,5 %")
    assert to_phonetic("Le 1er client").endswith("premier client")
    assert "«" not in to_phonetic("« Bonjour »")

def test_original_kept():
    meta, paras = parse_script("---\nid: X\n---\n\nPour une PME, c'est 3 %.\n\nÉcris AFFLUENCE.")
    assert meta["id"] == "X" and len(paras) == 2
    assert paras[0].original == "Pour une PME, c'est 3 %."
    assert "PME" not in paras[0].phonetic

def test_homophones():
    assert sound("meme") == sound("memes") and sound("entres") == sound("entrez")

def test_align_uses_original_words():
    _, paras = parse_script("Écris AFFLUENCE en commentaire.")
    tr = {"words": [{"word": w, "start": i * .4, "end": i * .4 + .3, "p": 1} for i, w in
                    enumerate(["Écris", "affluence", "en", "commentaire."])]}
    a = align(paras, tr)
    assert [w["text"] for w in a["words"]] == ["Écris", "AFFLUENCE", "en", "commentaire."]
    assert a["sentences"][0]["wer"] == 0
    g = caption_groups(a["words"])
    assert g[0]["start"] >= 0.12 and g[-1]["text"].endswith("commentaire.")

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("OK", n)
