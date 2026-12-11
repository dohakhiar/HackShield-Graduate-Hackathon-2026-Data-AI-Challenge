"""Claim intake: load, normalize and validate an incoming claim file.

Two input formats are supported:
  * synthetic-dataset format (data/synthetic-dataset/claims.json entries,
    policy looked up in policies.json);
  * sample-claim format (data/sample-claim/claim.json, policy inline).
Both are normalized into a NormalizedClaim. Validation problems never raise:
they are recorded as issues with an ErrorState so the pipeline can still finish.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .schemas import ErrorState

REPO_ROOT = Path(__file__).resolve().parent.parent
SYNTH_DIR = REPO_ROOT / "data" / "synthetic-dataset"

IMAGE_EXT = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}
DOC_EXT = {".txt", ".pdf", ".md"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm"}
TRANSCRIPT_SUFFIX = ".transcript.txt"  # pre-transcribed voice statement
MAX_FILE_BYTES = 25 * 1024 * 1024

COVERAGE_ALIASES = {
    "dommages collision": "collision_damage",
    "collision": "collision_damage",
    "collision_damage": "collision_damage",
    "vol": "theft",
    "theft": "theft",
    "bris de glace": "glass",
    "glass": "glass",
    "responsabilite civile": "third_party_liability",
    "third_party_liability": "third_party_liability",
}


@dataclass
class Attachment:
    path: Path
    kind: str  # "image" | "document" | "audio" | "unknown"
    declared_ref: str
    exists: bool = True
    issue: str | None = None


@dataclass
class Policy:
    policy_id: str
    coverage: list[str]
    deductible_eur: float | None
    effective_from: str | None = None
    effective_to: str | None = None
    product: str | None = None


@dataclass
class ValidationIssue:
    state: ErrorState
    field: str
    message: str


@dataclass
class NormalizedClaim:
    claim_id: str
    source_file: str
    incident_date: str | None
    incident_type: str | None
    description: str | None
    declared_amount_eur: float | None
    location: str | None
    reported_by: str | None
    policy: Policy | None
    attachments: list[Attachment] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def images(self) -> list[Attachment]:
        return [a for a in self.attachments if a.kind == "image"]

    @property
    def audios(self) -> list[Attachment]:
        return [a for a in self.attachments if a.kind == "audio"]

    @property
    def documents(self) -> list[Attachment]:
        return [a for a in self.attachments if a.kind == "document"]


def load_policies(path: Path | None = None) -> dict[str, Policy]:
    path = path or SYNTH_DIR / "policies.json"
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        p["policy_id"]: Policy(
            policy_id=p["policy_id"],
            coverage=[COVERAGE_ALIASES.get(c.lower(), c.lower()) for c in p.get("coverage", [])],
            deductible_eur=p.get("deductible_eur"),
            effective_from=p.get("effective_from"),
            effective_to=p.get("effective_to"),
            product=p.get("product"),
        )
        for p in data
    }


def load_claims_file(path: Path | None = None) -> list[dict[str, Any]]:
    path = path or SYNTH_DIR / "claims.json"
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _classify(path: Path, declared_type: str | None) -> str:
    ext = path.suffix.lower()
    if ext in AUDIO_EXT or path.name.lower().endswith(TRANSCRIPT_SUFFIX) or declared_type == "audio":
        return "audio"
    if ext in IMAGE_EXT:
        return "image"
    if ext in DOC_EXT:
        return "document"
    if declared_type in {"image"}:
        return "image"
    if declared_type in {"pdf", "document"}:
        return "document"
    return "unknown"


def _num(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def normalize_claim(
    raw: dict[str, Any],
    base_dir: Path,
    policies: dict[str, Policy] | None = None,
    source_file: str = "",
) -> NormalizedClaim:
    """Normalize either supported format and run intake validation."""
    issues: list[ValidationIssue] = []
    incident = raw.get("incident") or {}

    claim_id = raw.get("claim_id") or "UNKNOWN"
    if claim_id == "UNKNOWN":
        issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "claim_id", "claim_id manquant"))

    # ---- policy ----
    policy: Policy | None = None
    if isinstance(raw.get("policy"), dict):  # sample-claim format, inline policy
        p = raw["policy"]
        cov = p.get("coverage", [])
        cov = [cov] if isinstance(cov, str) else cov
        policy = Policy(
            policy_id=p.get("policy_id", "UNKNOWN"),
            coverage=[COVERAGE_ALIASES.get(c.lower(), c.lower()) for c in cov],
            deductible_eur=_num(p.get("deductible_eur")),
            effective_from=p.get("effective_from"),
            effective_to=p.get("effective_to"),
        )
    else:
        pid = raw.get("policy_id")
        if not pid:
            issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "policy_id", "policy_id manquant"))
        elif policies is not None and pid not in policies:
            issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "policy_id", f"police inconnue: {pid}"))
        elif policies is not None:
            policy = policies[pid]

    # ---- core fields ----
    amount = _num(raw.get("estimated_amount_eur", incident.get("estimated_amount_eur")))
    if amount is not None and amount < 0:
        issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "estimated_amount_eur", "montant negatif"))
        amount = None
    if not incident.get("date"):
        issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "incident.date", "incident.date manquant"))
    if not incident.get("type") and not (incident.get("description") or "").strip():
        # without a type we can still classify from the description (form agent)
        issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "incident.type", "incident.type manquant"))
    if not (incident.get("description") or "").strip():
        issues.append(ValidationIssue(ErrorState.INVALID_INPUT, "incident.description", "description manquante"))

    # ---- attachments ----
    attachments: list[Attachment] = []
    for item in raw.get("attachments", []) or []:
        ref, declared = (item.get("path"), item.get("type")) if isinstance(item, dict) else (item, None)
        if not ref:
            continue
        p = (base_dir / ref).resolve()
        att = Attachment(path=p, kind=_classify(p, declared), declared_ref=str(ref))
        if not p.exists():
            att.exists = False
            att.issue = "fichier introuvable"
            issues.append(ValidationIssue(ErrorState.INVALID_INPUT, ref, "piece jointe introuvable"))
        elif att.kind == "unknown":
            att.issue = "type de fichier non supporte"
            issues.append(ValidationIssue(ErrorState.INVALID_INPUT, ref, "type de fichier non supporte"))
        elif p.stat().st_size == 0:
            att.issue = "fichier vide"
            issues.append(ValidationIssue(ErrorState.LOW_QUALITY, ref, "fichier vide"))
        elif p.stat().st_size > MAX_FILE_BYTES:
            att.issue = "fichier trop volumineux"
            issues.append(ValidationIssue(ErrorState.INVALID_INPUT, ref, "fichier trop volumineux"))
        attachments.append(att)

    return NormalizedClaim(
        claim_id=claim_id,
        source_file=source_file,
        incident_date=incident.get("date"),
        incident_type=(incident.get("type") or None),
        description=(incident.get("description") or None),
        declared_amount_eur=amount,
        location=incident.get("location"),
        reported_by=raw.get("reported_by"),
        policy=policy,
        attachments=attachments,
        issues=issues,
        raw=raw,
    )


def load_claim(claim: str | Path | dict[str, Any], base_dir: Path | None = None,
               policies: dict[str, Policy] | None = None) -> NormalizedClaim:
    """Load a claim by synthetic id (e.g. CLM-SYN-001), by JSON path, or from a dict."""
    if isinstance(claim, dict):
        return normalize_claim(claim, base_dir or SYNTH_DIR, policies or load_policies())
    s = str(claim)
    if s.upper().startswith("CLM-") and not s.lower().endswith(".json"):
        for raw in load_claims_file():
            if raw["claim_id"] == s.upper():
                return normalize_claim(raw, SYNTH_DIR, policies or load_policies(), "claims.json")
        raise KeyError(f"claim {s} not found in synthetic dataset")
    path = Path(s).resolve()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        raise ValueError("file contains several claims; pass a claim id instead")
    return normalize_claim(raw, base_dir or path.parent, policies or load_policies(), str(path))
