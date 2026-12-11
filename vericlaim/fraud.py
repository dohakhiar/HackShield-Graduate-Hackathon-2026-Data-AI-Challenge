"""Consistency auditor + fraud aggregator.

Both read ONLY the EvidenceStore. Each signal is explainable: it has a code,
a human-readable description, a weight and the evidence_ids it relies on.

Signals marked ``material`` are material contradictions in the sense of
clause C-04 (date / description / estimate contradictions, tampering): any one
of them sends the claim to fraud review. Soft signals only add up.

Score = noisy-OR of the weights: 1 - prod(1 - w). A score is a reason to look,
never a proof of fraud (clause C-04).
"""
from __future__ import annotations

from datetime import date

from .schemas import EvidenceStore, FraudSignal

FRAUD_REVIEW_THRESHOLD = 0.50
MEDIUM_THRESHOLD = 0.30
RECENT_POLICY_DAYS = 30
AMOUNT_RATIO_MATERIAL = 2.0
AMOUNT_RATIO_STRONG = 4.0
SEVERITY_RANK = {"none": 0, "minor": 1, "moderate": 2, "severe": 3}


def _d(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def _first(store: EvidenceStore, key: str, source: str | None = None, estimate_only: bool = False):
    for e in store.find_attr(key, source):
        if estimate_only and not e.attributes.get("is_estimate", False):
            continue
        return e
    return None


def detect_signals(store: EvidenceStore) -> list[FraudSignal]:
    sig: list[FraudSignal] = []
    inc = _first(store, "incident_date", "form")
    desc = _first(store, "description", "form")
    declared = _first(store, "declared_amount_eur", "form")
    est_amount = _first(store, "amount_eur", "pdf", estimate_only=True)
    est_date = _first(store, "document_date", "pdf", estimate_only=True)
    est_zone = _first(store, "zone", "pdf")
    period = _first(store, "effective_from", "contract")
    images = [e for e in store.by_source("image") if "damage_detected" in e.attributes]

    # 1. estimate dated before the incident (material)
    if inc and est_date:
        di, de = _d(inc.attributes["incident_date"]), _d(est_date.attributes["document_date"])
        if di and de and de < di:
            sig.append(FraudSignal(
                code="ESTIMATE_BEFORE_INCIDENT", material=True, weight=0.55,
                description=f"Le devis est date du {de} soit {(di - de).days} jour(s) AVANT le sinistre declare ({di}).",
                evidence_ids=[inc.evidence_id, est_date.evidence_id]))

    # 2. declared amount far above the documented estimate (material)
    if declared and est_amount and est_amount.attributes["amount_eur"] > 0:
        ratio = declared.attributes["declared_amount_eur"] / est_amount.attributes["amount_eur"]
        if ratio >= AMOUNT_RATIO_MATERIAL:
            sig.append(FraudSignal(
                code="AMOUNT_MISMATCH", material=True, weight=0.6 if ratio >= AMOUNT_RATIO_STRONG else 0.5,
                description=(f"Montant declare {declared.attributes['declared_amount_eur']:.0f} EUR = "
                             f"{ratio:.1f}x le devis ({est_amount.attributes['amount_eur']:.0f} EUR)."),
                evidence_ids=[declared.evidence_id, est_amount.evidence_id]))

    # 3. damaged area: declaration vs photos vs estimate
    declared_areas = set(desc.attributes.get("areas", [])) if desc else set()
    damaged_imgs = [e for e in images if e.attributes.get("damage_detected")]
    observed = {a for e in damaged_imgs for a in e.attributes.get("areas", [])}
    if declared_areas and observed and not (declared_areas & observed):
        sig.append(FraudSignal(
            code="DAMAGE_AREA_MISMATCH", material=True, weight=0.5,
            description=(f"Zone declaree ({', '.join(sorted(declared_areas))}) differente de la zone "
                         f"endommagee visible sur les photos ({', '.join(sorted(observed))})."),
            evidence_ids=[desc.evidence_id] + [e.evidence_id for e in damaged_imgs]))
    elif declared_areas and not observed:
        clear_views = [e for e in images if not e.attributes.get("damage_detected")
                       and set(e.attributes.get("areas") or [_view_area(e.attributes.get("view"))]) & declared_areas]
        if clear_views:
            sig.append(FraudSignal(
                code="DECLARED_DAMAGE_NOT_VISIBLE", material=False, weight=0.35,
                description="La photo de la zone declaree ne montre pas de dommage notable.",
                evidence_ids=[desc.evidence_id] + [e.evidence_id for e in clear_views]))
    if est_zone and observed:
        est_areas = set(est_zone.attributes.get("areas", []))
        if est_areas and not (est_areas & observed):
            sig.append(FraudSignal(
                code="ESTIMATE_ZONE_MISMATCH", material=True, weight=0.5,
                description="Les zones du devis ne correspondent pas aux dommages visibles sur les photos.",
                evidence_ids=[est_zone.evidence_id] + [e.evidence_id for e in damaged_imgs]))

    # 3b. voice statement vs written declaration (multimodal cross-check)
    for a in store.by_source("audio"):
        spoken = set(a.attributes.get("areas", []))
        if desc and declared_areas and spoken and not (spoken & declared_areas):
            sig.append(FraudSignal(
                code="AUDIO_FORM_MISMATCH", material=True, weight=0.5,
                description=(f"Declaration orale : choc {_fr(spoken)} ; formulaire : choc {_fr(declared_areas)}."),
                evidence_ids=[a.evidence_id, desc.evidence_id]))
        elif spoken and observed and not (spoken & observed):
            sig.append(FraudSignal(
                code="AUDIO_PHOTO_MISMATCH", material=True, weight=0.5,
                description="La zone decrite a l'oral ne correspond pas aux dommages visibles sur les photos.",
                evidence_ids=[a.evidence_id] + [e.evidence_id for e in damaged_imgs]))
        if a.attributes.get("vague_terms"):
            sig.append(FraudSignal(
                code="VAGUE_AUDIO_STATEMENT", weight=0.1,
                description=f"Declaration orale vague : {', '.join(a.attributes['vague_terms'])}.",
                evidence_ids=[a.evidence_id]))
        if inc and a.attributes.get("dates"):
            spoken_dates = {d if "-" in d else "-".join(reversed(d.split("/"))) for d in a.attributes["dates"]}
            if inc.attributes["incident_date"] not in spoken_dates:
                sig.append(FraudSignal(
                    code="AUDIO_DATE_MISMATCH", material=True, weight=0.55,
                    description=(f"Date citee a l'oral ({', '.join(sorted(spoken_dates))}) differente de la "
                                 f"date declaree ({inc.attributes['incident_date']})."),
                    evidence_ids=[a.evidence_id, inc.evidence_id]))

    # 4. declared severity vs observed severity (soft)
    if desc and desc.attributes.get("declared_severity") and damaged_imgs:
        worst = max(damaged_imgs, key=lambda e: SEVERITY_RANK.get(e.attributes.get("severity", "none"), 0))
        obs = SEVERITY_RANK.get(worst.attributes.get("severity", "none"), 0)
        decl = desc.attributes["declared_severity"]
        if (decl == "severe" and obs <= 2) or (decl == "minor" and obs == 3):
            sig.append(FraudSignal(
                code="SEVERITY_MISMATCH", weight=0.2,
                description=(f"Gravite declaree '{decl}' vs gravite observee "
                             f"'{worst.attributes.get('severity')}' sur {worst.source_ref.split('#')[0]}."),
                evidence_ids=[desc.evidence_id, worst.evidence_id]))

    # 5. vague / hearsay wording (soft)
    if desc and desc.attributes.get("vague_terms"):
        sig.append(FraudSignal(
            code="VAGUE_DESCRIPTION", weight=0.15,
            description=f"Description vague ou non temoin : {', '.join(desc.attributes['vague_terms'])}.",
            evidence_ids=[desc.evidence_id]))

    # 6. incident shortly after policy start (soft)
    if inc and period:
        di, df = _d(inc.attributes["incident_date"]), _d(period.attributes.get("effective_from"))
        if di and df and 0 <= (di - df).days <= RECENT_POLICY_DAYS:
            sig.append(FraudSignal(
                code="RECENT_POLICY", weight=0.15,
                description=f"Sinistre {(di - df).days} jour(s) apres le debut de la police.",
                evidence_ids=[inc.evidence_id, period.evidence_id]))

    # 7. instructions hidden in a document (material: possible tampering)
    for e in store.by_source("pdf") + store.by_source("audio"):
        if "suspicious-instructions" in e.evidence_id:
            sig.append(FraudSignal(
                code="DOCUMENT_INJECTION", material=True, weight=0.5,
                description="Un document contient des instructions adressees au systeme (falsification possible).",
                evidence_ids=[e.evidence_id]))
    return sig


def _fr(areas: set[str]) -> str:
    names = {"front": "avant", "rear": "arriere", "side": "lateral"}
    return " / ".join(names.get(a, a) for a in sorted(areas))


def _view_area(view: str | None) -> str:
    return {"front": "front", "rear": "rear", "left": "side", "right": "side", "side": "side"}.get(view or "", "")


def aggregate(signals: list[FraudSignal]) -> float:
    p = 1.0
    for s in signals:
        p *= 1.0 - s.weight
    return round(1.0 - p, 3)


def risk_level(score: float) -> str:
    if score >= FRAUD_REVIEW_THRESHOLD:
        return "high"
    if score >= MEDIUM_THRESHOLD:
        return "medium"
    return "low"


def run(store: EvidenceStore) -> list[FraudSignal]:
    """Detect signals and write the official fraud + consistency blocks."""
    signals = detect_signals(store)
    score = aggregate(signals)
    store.fraud.score = score
    store.fraud.signals = [f"[{s.code}] {s.description} (preuves: {', '.join(s.evidence_ids)})" for s in signals]
    material = [s for s in signals if s.material]
    store.consistency.issues = [s.description for s in signals
                                if s.code not in ("VAGUE_DESCRIPTION", "VAGUE_AUDIO_STATEMENT", "RECENT_POLICY")]
    store.consistency.status = "inconsistent" if material else ("ambiguous" if store.consistency.issues else "consistent")
    return signals
