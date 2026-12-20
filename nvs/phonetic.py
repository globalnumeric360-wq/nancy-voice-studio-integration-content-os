"""Script original -> script phonétique (destiné au moteur vocal uniquement).

Le script original n'est jamais modifié : il reste la source des sous-titres.
Le script phonétique est dérivé paragraphe par paragraphe et phrase par phrase,
avec le même découpage, pour pouvoir réaligner les deux.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from num2words import num2words

from .paths import LEXIQUE

LETTRES = {
    "A": "a", "B": "bé", "C": "cé", "D": "dé", "E": "eu", "F": "èf", "G": "gé",
    "H": "ache", "I": "i", "J": "ji", "K": "ka", "L": "èl", "M": "èm", "N": "èn",
    "O": "o", "P": "pé", "Q": "ku", "R": "èr", "S": "èss", "T": "té", "U": "u",
    "V": "vé", "W": "double-vé", "X": "iks", "Y": "i grec", "Z": "zèd",
}

UPPER = "A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸ"


@dataclass
class Sentence:
    original: str
    phonetic: str


@dataclass
class Paragraph:
    sentences: list[Sentence] = field(default_factory=list)

    @property
    def original(self) -> str:
        return " ".join(s.original for s in self.sentences)

    @property
    def phonetic(self) -> str:
        return " ".join(s.phonetic for s in self.sentences)


# --------------------------------------------------------------------------- lexique
def load_lexique(path=LEXIQUE) -> list[tuple[re.Pattern, str]]:
    rules = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return rules
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        src, dst = parts[0].strip(), parts[1].strip()
        flags = 0 if (len(parts) < 3 or parts[2].strip() != "ci") else re.IGNORECASE
        rules.append((re.compile(r"(?<![\w-])" + re.escape(src) + r"(?![\w-])", flags), dst))
    # les entrées les plus longues d'abord (« Mobile Money » avant « Money »)
    rules.sort(key=lambda r: -len(r[0].pattern))
    return rules


# --------------------------------------------------------------------------- nombres
def _n(x: str) -> str:
    return num2words(int(x), lang="fr")


def _number(m: re.Match) -> str:
    raw = m.group(0)
    s = re.sub(r"[ \u00a0\u202f]", "", raw)
    if re.fullmatch(r"\d+[.,]\d+", s):
        a, b = re.split(r"[.,]", s)
        dec = " ".join(_n(c) for c in b) if b.startswith("0") else _n(b)
        return f"{_n(a)} virgule {dec}"
    return _n(s)


def normalize_numbers(t: str) -> str:
    t = re.sub(r"\b(\d{1,2})[:h](\d{2})\b", lambda m: f"{_n(m[1])} heure{'s' if int(m[1]) > 1 else ''} {_n(m[2]) if m[2] != '00' else ''}".strip(), t)
    t = re.sub(r"\b1(er|re)\b", lambda m: "premier" if m[1] == "er" else "première", t)
    t = re.sub(r"\b(\d+)(e|ème|eme)\b", lambda m: num2words(int(m[1]), lang="fr", to="ordinal"), t)
    t = re.sub(r"(\d)\s?%", r"\1 pour cent", t)
    t = re.sub(r"(\d)\s?€", r"\1 euros", t)
    t = re.sub(r"\$\s?(\d[\d ]*)", r"\1 dollars", t)
    t = re.sub(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?", _number, t)
    return t


# --------------------------------------------------------------------------- casse
def _caps(m: re.Match) -> str:
    w = m.group(0)
    if len(w) >= 5:          # mot en capitales d'insistance (AFFLUENCE) -> mot normal
        return w.lower()
    return "-".join(LETTRES.get(unicodedata.normalize("NFD", c)[0], c.lower()) for c in w)  # sigle court -> épelé


def normalize_case(t: str) -> str:
    return re.sub(rf"(?<![\w-])[{UPPER}]{{2,}}(?![\w-])", _caps, t)


# --------------------------------------------------------------------------- ponctuation
def normalize_punct(t: str) -> str:
    t = re.sub(r"[*_#`>]+", "", t)                       # markdown
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", "", t)  # emojis
    t = t.replace("…", "...").replace("’", "'")
    t = re.sub(r"[«»“”\"]", "", t)
    t = re.sub(r"\s*[—–]\s*", ", ", t)
    t = re.sub(r"\s*\(\s*", ", ", t)
    t = re.sub(r"\s*\)\s*", ", ", t)
    t = t.replace(";", ",")
    t = re.sub(r"\.{2,}", ".", t)
    t = re.sub(r"\s*,\s*([.?!:])", r"\1", t)
    t = re.sub(r"\s+([,.])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip(" ,")


def to_phonetic(text: str, rules=None) -> str:
    rules = load_lexique() if rules is None else rules
    t = normalize_punct(text)
    for pat, dst in rules:
        t = pat.sub(dst, t)
    t = normalize_numbers(t)
    t = normalize_case(t)
    return re.sub(r"\s{2,}", " ", t).strip()


# --------------------------------------------------------------------------- découpage
FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)


def split_frontmatter(md: str) -> tuple[dict, str]:
    meta = {}
    m = FRONT.match(md)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        md = md[m.end():]
    return meta, md


SENT = re.compile(r"(?<=[.!?])\s+(?=[\w«\"'À-Ý])")


def parse_script(md: str, rules=None) -> tuple[dict, list[Paragraph]]:
    rules = load_lexique() if rules is None else rules
    meta, body = split_frontmatter(md)
    paras = []
    for block in re.split(r"\n\s*\n", body.strip()):
        block = " ".join(l.strip() for l in block.splitlines() if l.strip() and not l.lstrip().startswith("#"))
        if not block:
            continue
        p = Paragraph()
        for s in SENT.split(block):
            s = s.strip()
            if s:
                p.sentences.append(Sentence(original=s, phonetic=to_phonetic(s, rules)))
        paras.append(p)
    return meta, paras


# --------------------------------------------------------------------------- clés d'alignement
def keys(text: str, rules=None) -> list[str]:
    """Mots normalisés (phonétisés, sans accents ni ponctuation) pour comparer
    le texte attendu et la transcription Whisper."""
    t = to_phonetic(text, rules).lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9' -]", " ", t).replace("'", " ").replace("-", " ")
    return t.split()
