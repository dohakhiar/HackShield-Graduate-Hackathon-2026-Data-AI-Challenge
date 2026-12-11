"""Document agent: reads repair estimates (.txt / .md / .pdf) and extracts fields.

Deterministic extraction (regex) keeps the agent fast, free and testable.
Text that looks like instructions to an AI (prompt injection) is never obeyed:
it is recorded as evidence so the fraud aggregator can flag it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..loader import Attachment
from ..schemas import ErrorState, Evidence, EvidenceStore
from ..text_utils import areas_in, fold, injection_hits

AMOUNT_RE = re.compile(
    r"(montant(?: total)?(?: ttc)?|net a payer|total(?: ttc| due)?|amount(?: due)?|grand total|to pay)"
    r"[^0-9\n]{0,15}?([0-9][0-9 .,\u00a0]*[0-9])", re.I)
MONTHS = {
    "jan": 1, "janv": 1, "january": 1, "janvier": 1, "feb": 2, "fev": 2, "february": 2, "fevrier": 2,
    "mar": 3, "march": 3, "mars": 3, "apr": 4, "avr": 4, "april": 4, "avril": 4, "may": 5, "mai": 5,
    "jun": 6, "june": 6, "juin": 6, "jul": 7, "july": 7, "juil": 7, "juillet": 7, "aug": 8, "august": 8,
    "aout": 8, "sep": 9, "sept": 9, "september": 9, "septembre": 9, "oct": 10, "october": 10, "octobre": 10,
    "nov": 11, "november": 11, "novembre": 11, "dec": 12, "december": 12, "decembre": 12,
}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RE = re.compile(
    r"(date(?: du devis)?|estimate date|dated?|issued(?: on)?|emis le|etabli le)\s*[:=]?\s*"
    rf"(\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{4}}|(?:{_MONTH})\.? \d{{1,2}},? \d{{4}}|\d{{1,2}} (?:{_MONTH})\.? \d{{4}})",
    re.I)
ZONE_RE = re.compile(r"(zone|parties?|area|damaged parts?)\s*[:=]\s*(.+)", re.I)
REF_RE = re.compile(r"(reference|ref\.?|numero)\s*[:=]\s*([A-Za-z0-9-]+)", re.I)


class DocumentError(Exception):
    def __init__(self, state: ErrorState, message: str):
        super().__init__(message)
        self.state = state


@dataclass
class DocResult:
    evidence_ids: list[str] = field(default_factory=list)
    state: ErrorState | None = None
    message: str = ""


def read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:  # pragma: no cover
            raise DocumentError(ErrorState.EXTRACTION_FAILED, "pypdf non installe") from exc
        try:
            text = "\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)
        except Exception as exc:  # corrupted pdf
            raise DocumentError(ErrorState.LOW_QUALITY, f"PDF illisible: {exc}") from exc
    else:
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    printable = sum(ch.isprintable() or ch in "\n\r\t" for ch in text)
    if not text.strip() or printable / max(len(text), 1) < 0.9:
        raise DocumentError(ErrorState.LOW_QUALITY, "document vide ou illisible")
    return text


def _parse_amount(raw: str) -> float | None:
    s = raw.replace(" ", "").replace(" ", "").strip(".,")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _iso(d: str) -> str:
    """Normalise 2026-11-18, 18/11/2026, Nov 18, 2026 and 18 novembre 2026 to ISO."""
    d = fold(d).replace(",", " ").replace(".", " ")
    if "/" in d:
        dd, mm, yyyy = d.split("/")
        return f"{int(yyyy):04d}-{int(mm):02d}-{int(dd):02d}"
    parts = d.split()
    if len(parts) == 3:
        if parts[0].isdigit():  # 18 novembre 2026
            dd, mon, yyyy = parts
        else:  # nov 18 2026
            mon, dd, yyyy = parts
        return f"{int(yyyy):04d}-{MONTHS[mon]:02d}-{int(dd):02d}"
    return d


def run_one(att: Attachment, store: EvidenceStore, index: int) -> DocResult:
    res = DocResult()
    suffix = "" if index == 0 else f"-{index + 1}"
    name = att.path.name
    try:
        text = read_text(att.path)
    except DocumentError as exc:
        res.state, res.message = exc.state, str(exc)
        return res

    is_estimate = any(k in fold(text) for k in ("devis", "estimate", "reparation", "repair", "quote"))
    kind = "estimate" if is_estimate else "doc"

    amount_m = AMOUNT_RE.search(text)
    date_m = DATE_RE.search(text)
    zone_m = ZONE_RE.search(text)
    ref_m = REF_RE.search(text)

    amount = _parse_amount(amount_m.group(2)) if amount_m else None
    if amount_m and amount is not None:
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"ev-pdf-{kind}-amount{suffix}", source_type="pdf",
            source_ref=f"{name}#{amount_m.group(1).strip()}",
            claim=f"Le document {name} indique un montant de {amount:.0f} EUR.",
            confidence=0.99, attributes={"amount_eur": amount, "is_estimate": is_estimate},
        )).evidence_id)
    if date_m:
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"ev-pdf-{kind}-date{suffix}", source_type="pdf",
            source_ref=f"{name}#{date_m.group(1).strip()}",
            claim=f"Le document {name} est date du {_iso(date_m.group(2))}.",
            confidence=0.98, attributes={"document_date": _iso(date_m.group(2)), "is_estimate": is_estimate},
        )).evidence_id)
    if zone_m:
        zone_txt = zone_m.group(2).strip()
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"ev-pdf-{kind}-zone{suffix}", source_type="pdf",
            source_ref=f"{name}#{zone_m.group(1).strip()}",
            claim=f"Le document {name} decrit les zones reparees : {zone_txt}.",
            confidence=0.95, attributes={"zone": zone_txt, "areas": sorted(areas_in(zone_txt))},
        )).evidence_id)
    if ref_m:
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"ev-pdf-{kind}-reference{suffix}", source_type="pdf",
            source_ref=f"{name}#{ref_m.group(1).strip()}",
            claim=f"Reference du document : {ref_m.group(2)}.",
            confidence=0.98, attributes={"reference": ref_m.group(2)},
        )).evidence_id)

    hits = injection_hits(text)
    if hits:
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"ev-pdf-suspicious-instructions{suffix}", source_type="pdf",
            source_ref=f"{name}#texte",
            claim=(f"Le document {name} contient un texte qui s'adresse a un systeme automatique "
                   "(tentative d'injection). Ce texte n'a pas ete suivi."),
            confidence=0.9, attributes={"patterns": hits},
        )).evidence_id)

    if is_estimate and not amount_m:
        res.state, res.message = ErrorState.EXTRACTION_FAILED, "montant introuvable dans le devis"
    return res
