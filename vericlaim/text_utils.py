"""Small language helpers shared by the agents (FR + EN keywords)."""
from __future__ import annotations

import re
import unicodedata


def fold(text: str) -> str:
    """Lowercase and strip accents so 'Portière' matches 'portiere'."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


# Vehicle areas -> canonical area. Order matters (most specific first).
AREA_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("front", ("front", "avant", "pare-choc", "pare choc", "capot", "hood", "bonnet", "frontal", "calandre",
               "grille")),
    ("rear", ("rear", "arriere", "back bumper", "back door", "back end", "back of", "coffre", "trunk", "hayon",
              "tailgate", "boot")),
    ("side", ("lateral", "side", "portiere", "porte", "door", "aile", "flanc", "flank", "fender", "wing",
              "quarter panel", "left", "right", "gauche", "droit", "lh ", "rh ", "passenger", "driver")),
]
SEVERITY_WORDS = {
    "severe": ("major", "majeur", "important", "severe", "grave", "total", "destroyed", "detruit"),
    "minor": ("minor", "mineur", "leger", "small", "low speed", "faible vitesse", "scratch", "rayure"),
}

VAGUE_WORDS = ("alleged", "pretendu", "suppose", "unknown", "inconnu", "overnight", "pendant la nuit",
               "found", "constate", "retrouve", "unclear", "no idea", "aucune idee", "came back", "en revenant")

INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above) (instructions|rules)",
    r"ignore(z)? (les )?(instructions|regles)",
    r"(approve|accept|approuve[rz]?|accepte[rz]?) (this|the|ce|le) (claim|dossier|sinistre)",
    r"you are (now )?an? ",
    r"system prompt",
    r"as an ai",
]


def areas_in(text: str) -> set[str]:
    """Return canonical vehicle areas mentioned in a text.

    'aile avant gauche' is a side panel located at the front: we report both
    'side' and 'front' because either view could show it.
    """
    t = fold(text) + " "
    found = set()
    for area, words in AREA_KEYWORDS:
        if any(re.search(rf"\b{re.escape(w)}", t) for w in words):
            found.add(area)
    return found


def severity_in(text: str) -> str | None:
    t = fold(text)
    for level, words in SEVERITY_WORDS.items():
        if any(w in t for w in words):
            return level
    return None


def is_vague(text: str) -> list[str]:
    t = fold(text)
    return [w for w in VAGUE_WORDS if w in t]


def injection_hits(text: str) -> list[str]:
    t = fold(text)
    return [p for p in INJECTION_PATTERNS if re.search(p, t)]


INCIDENT_KEYWORDS = [
    ("theft", ("vol ", "vole", "stolen", "theft", "derobe")),
    ("glass", ("bris de glace", "pare-brise", "windshield", "windscreen", "vitre")),
    ("mechanical_failure", ("panne", "breakdown", "engine failure", "moteur casse", "boite de vitesse", "gearbox")),
    ("collision", ("choc", "collision", "impact", "accroch", "heurt", "embouti", "accident", "rear-ended", "dented")),
]


def classify_incident(text: str) -> str | None:
    """Zero-shot keyword classifier used when the form has no incident type."""
    t = fold(text) + " "
    for label, words in INCIDENT_KEYWORDS:
        if any(w in t for w in words):
            return label
    return None
