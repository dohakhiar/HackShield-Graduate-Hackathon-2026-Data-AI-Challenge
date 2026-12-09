"""Citation validator: every reference in a decision must exist in the EvidenceStore.

Accepted references:
  * an evidence_id present in the store (``ev-...``);
  * a clause id (``C-01``) whose clause was retrieved into the store as
    ``ev-contract-c-01``. A clause that exists in the contract but was never put
    in the store is also rejected: the arbiter may only use what it was given.
"""
from __future__ import annotations

import re

from .schemas import Decision, EvidenceStore

REF_RE = re.compile(r"\b(ev-[a-z0-9-]+|C-\d{2})\b")


def clause_to_evidence(ref: str) -> str:
    return f"ev-contract-{ref.lower()}"


def invalid_refs(refs: list[str], store: EvidenceStore) -> list[str]:
    ids = store.ids()
    bad = []
    for r in refs:
        target = clause_to_evidence(r) if re.fullmatch(r"C-\d{2}", r) else r
        if target not in ids:
            bad.append(r)
    return bad


def refs_in_text(text: str) -> list[str]:
    return [m.rstrip("-") for m in REF_RE.findall(text or "")]


def validate_decision(decision: Decision, store: EvidenceStore) -> list[str]:
    """Return the list of invalid references (empty list == valid)."""
    problems = invalid_refs(decision.citations, store)
    problems += [f"{r} (dans l'explication)" for r in invalid_refs(refs_in_text(decision.explanation), store)]
    for s in decision.fraud_signals:
        problems += [f"{r} (signal {s.code})" for r in invalid_refs(s.evidence_ids, store)]
    if decision.decision in ("covered", "not_covered") and not decision.citations:
        problems.append("decision sans aucune citation")
    return problems
