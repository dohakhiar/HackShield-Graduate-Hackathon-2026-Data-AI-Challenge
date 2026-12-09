"""Policy agent: writes the policy facts (coverage, dates, deductible) as evidence."""
from __future__ import annotations

from ..loader import NormalizedClaim
from ..schemas import Evidence, EvidenceStore


def run(claim: NormalizedClaim, store: EvidenceStore) -> list[str]:
    p = claim.policy
    if p is None:
        return []
    ids = [store.add(Evidence(
        evidence_id="ev-policy-coverage", source_type="contract",
        source_ref=f"policies.json#{p.policy_id}/coverage",
        claim=f"La police {p.policy_id} couvre : {', '.join(p.coverage) or 'aucune garantie listee'}.",
        confidence=1.0, attributes={"policy_id": p.policy_id, "coverage": p.coverage},
    )).evidence_id]
    if p.effective_from or p.effective_to:
        ids.append(store.add(Evidence(
            evidence_id="ev-policy-period", source_type="contract",
            source_ref=f"policies.json#{p.policy_id}/effective",
            claim=f"La police est en vigueur du {p.effective_from} au {p.effective_to}.",
            confidence=1.0,
            attributes={"effective_from": p.effective_from, "effective_to": p.effective_to},
        )).evidence_id)
    if p.deductible_eur is not None:
        ids.append(store.add(Evidence(
            evidence_id="ev-policy-deductible", source_type="contract",
            source_ref=f"policies.json#{p.policy_id}/deductible_eur",
            claim=f"La franchise prevue par la police est de {p.deductible_eur:.0f} EUR.",
            confidence=1.0, attributes={"deductible_eur": p.deductible_eur},
        )).evidence_id)
    return ids
