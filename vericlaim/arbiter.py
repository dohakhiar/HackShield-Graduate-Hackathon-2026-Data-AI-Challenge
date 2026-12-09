"""Blind arbiter.

The arbiter's only inputs are the EvidenceStore (validated), the fraud signals
computed from it, the clause ids the contract reasoner retrieved for each
question, and the processing states of the pipeline. It never receives a file
path or a raw document: see tests/test_blind_arbiter.py.

The decision logic is deterministic and ordered:
  1. intake unusable            -> human review (invalid_input)
  2. incident type not insured  -> not covered (exclusion clause)
  3. incident outside the policy period -> not covered (C-01)
  4. material contradiction / high score -> fraud review (C-01 + C-04)
  5. missing or unusable evidence -> human review (C-03)
  6. medium fraud score          -> human review (C-04)
  7. otherwise                   -> covered, deductible applied (C-01 + C-05)
"""
from __future__ import annotations

from datetime import date

from .fraud import FRAUD_REVIEW_THRESHOLD, MEDIUM_THRESHOLD, aggregate, risk_level
from .schemas import Decision, ErrorState, EvidenceStore, FraudSignal

# incident type -> coverage key that must be present in the policy (None = never insured here)
REQUIRED_COVERAGE = {
    "collision": "collision_damage", "collision_damage": "collision_damage", "accident": "collision_damage",
    "theft": "theft", "vol": "theft", "glass": "glass", "glass_breakage": "glass", "bris_de_glace": "glass",
    "mechanical_failure": None, "panne_mecanique": None, "breakdown": None,
}


def _attr(store: EvidenceStore, key: str, source: str | None = None, estimate_only: bool = False):
    for e in store.find_attr(key, source):
        if estimate_only and not e.attributes.get("is_estimate", False):
            continue
        return e
    return None


def _conf(store: EvidenceStore, refs: list[str], base: float) -> float:
    confs = [e.confidence for r in refs if (e := store.get(r)) is not None]
    return round(min([base] + confs), 2)


def decide(store: EvidenceStore, signals: list[FraudSignal], clauses: dict[str, str | None],
           states: list[ErrorState]) -> Decision:
    cid = store.claim_id
    score = aggregate(signals)
    material = [s for s in signals if s.material]
    sig_refs = sorted({r for s in signals for r in s.evidence_ids})
    C = clauses  # alias: question -> clause id retrieved by the RAG

    def mk(**kw) -> Decision:
        kw.setdefault("fraud_score", score)
        kw.setdefault("fraud_signals", signals)
        kw.setdefault("states", sorted(set(states), key=lambda s: s.value))
        kw["needs_human_review"] = kw["route"] != "automatic"
        if kw["needs_human_review"] and ErrorState.NEEDS_HUMAN_REVIEW not in kw["states"]:
            kw["states"] = kw["states"] + [ErrorState.NEEDS_HUMAN_REVIEW]
        kw["citations"] = [c for c in dict.fromkeys(kw["citations"]) if c]
        return Decision(claim_id=cid, **kw)

    itype = _attr(store, "incident_type", "form")
    inc = _attr(store, "incident_date", "form")
    desc = _attr(store, "description", "form")
    cov = _attr(store, "coverage", "contract")
    period = _attr(store, "effective_from", "contract")
    ded = _attr(store, "deductible_eur", "contract")
    est = _attr(store, "amount_eur", "pdf", estimate_only=True)
    declared = _attr(store, "declared_amount_eur", "form")
    attachments = store.get("ev-form-attachments")
    images = [e for e in store.by_source("image") if e.attributes.get("damage_detected") is not None]

    # 1. intake unusable: we cannot even read the policy or the incident
    if cov is None or itype is None or inc is None:
        missing = [n for n, e in (("police", cov), ("type de sinistre", itype), ("date", inc)) if e is None]
        return mk(decision="undetermined", route="human_review", fraud_risk="unknown",
                  citations=[r for r in ("ev-form-attachments", C.get("evidence")) if r],
                  confidence=0.3, reasons=[f"Dossier incomplet ou invalide : {', '.join(missing)} manquant(s)."],
                  states=sorted(set(states) | {ErrorState.INVALID_INPUT}, key=lambda s: s.value))

    # 2. coverage: is this type of incident insured by this policy?
    t = itype.attributes["incident_type"].lower()
    needed = REQUIRED_COVERAGE.get(t, "unknown")
    covered_keys = cov.attributes["coverage"]
    if needed is None or (needed != "unknown" and needed not in covered_keys):
        clause = C.get("coverage")
        refs = [itype.evidence_id, cov.evidence_id, clause]
        return mk(decision="not_covered", route="automatic", fraud_score=0.0, fraud_risk="low",
                  citations=refs, confidence=_conf(store, refs[:2], 0.95),
                  reasons=[f"Le type de sinistre '{t}' n'est pas couvert par les garanties de la police "
                           f"({', '.join(covered_keys)}).",
                           "Aucun paiement possible : le risque de fraude (paiement injustifie) est donc faible ; "
                           f"{len(signals)} signal(aux) observe(s) conserve(s) a titre d'information."])
    if needed == "unknown":
        return mk(decision="undetermined", route="human_review", fraud_risk=risk_level(score),
                  citations=[itype.evidence_id, cov.evidence_id], confidence=0.4,
                  reasons=[f"Type de sinistre '{t}' non reconnu : qualification par un gestionnaire."])

    # 3. policy period
    if period:
        di = date.fromisoformat(inc.attributes["incident_date"])
        f, to = period.attributes.get("effective_from"), period.attributes.get("effective_to")
        if (f and di < date.fromisoformat(f)) or (to and di > date.fromisoformat(to)):
            refs = [inc.evidence_id, period.evidence_id, C.get("period")]
            return mk(decision="not_covered", route="automatic", fraud_score=0.0, fraud_risk="low",
                      citations=refs, confidence=_conf(store, refs[:2], 0.95),
                      reasons=[f"Le sinistre du {di} est en dehors de la periode de validite de la police ({f} - {to})."])

    # 4. material contradictions -> fraud review (never an accusation)
    if material or score >= FRAUD_REVIEW_THRESHOLD:
        refs = sig_refs + [C.get("period"), C.get("fraud")]
        return mk(decision="undetermined", route="fraud_review", fraud_risk="high",
                  citations=refs, confidence=0.7,
                  reasons=["Contradictions materielles detectees : une revue fraude est requise. "
                           "Ces signaux ne constituent pas une preuve de fraude."]
                  + [f"[{s.code}] {s.description}" for s in signals])

    # 5. missing / unusable evidence -> human review, never a fraud conclusion
    problems = []
    if desc is None:
        problems.append("description de l'incident manquante")
    if est is None:
        problems.append("devis de reparation absent ou illisible (montant non verifiable)")
    if not images and est is None:
        problems.append("aucune preuve exploitable du dommage")
    if attachments and attachments.attributes.get("rejected"):
        problems.append("piece(s) rejetee(s) : " + "; ".join(attachments.attributes["rejected"]))
    degraded = sorted({s.value for s in states if s in (ErrorState.LOW_QUALITY, ErrorState.EXTRACTION_FAILED,
                                                        ErrorState.INVALID_INPUT)})
    if degraded:  # conservative: any unusable piece is checked by a human
        problems.append("piece(s) inexploitable(s) : " + ", ".join(degraded))
    if problems:
        refs = [r for r in ("ev-form-attachments", desc.evidence_id if desc else None) if r] + [C.get("evidence")]
        return mk(decision="undetermined", route="human_review", fraud_risk="unknown",
                  citations=refs, confidence=0.5,
                  reasons=["Preuves insuffisantes pour conclure (clause sur les preuves) : " + "; ".join(problems) + ".",
                           "Une piece manquante ne prouve pas une fraude."]
                  + [f"Signal observe : [{s.code}] {s.description}" for s in signals])

    # 6. medium risk -> human review
    if score >= MEDIUM_THRESHOLD:
        refs = sig_refs + [C.get("fraud")]
        return mk(decision="undetermined", route="human_review", fraud_risk="medium",
                  citations=refs, confidence=0.6,
                  reasons=["Signaux faibles cumules : verification humaine recommandee."]
                  + [f"[{s.code}] {s.description}" for s in signals])

    # 7. covered, apply deductible
    amount = est.attributes["amount_eur"]
    if declared:
        amount = min(amount, declared.attributes["declared_amount_eur"])
    deductible = ded.attributes["deductible_eur"] if ded else 0.0
    eligible = max(0.0, amount - deductible)
    dmg_imgs = [e.evidence_id for e in images if e.attributes.get("damage_detected")]
    refs = [inc.evidence_id, itype.evidence_id, est.evidence_id, cov.evidence_id] + dmg_imgs \
        + ([ded.evidence_id] if ded else []) + [C.get("period"), C.get("deductible")]
    conf = _conf(store, refs, 0.95)
    if not dmg_imgs:
        conf = round(conf * 0.85, 2)
    return mk(decision="covered", route="automatic", fraud_risk=risk_level(score),
              eligible_amount_eur=eligible, citations=refs, confidence=conf,
              reasons=[f"Collision couverte pendant la periode de validite de la police.",
                       f"Montant eligible = {amount:.0f} EUR - franchise {deductible:.0f} EUR = {eligible:.0f} EUR."])
