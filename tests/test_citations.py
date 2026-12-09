"""An invented citation must be rejected, regenerated once, then routed to a human."""
from vericlaim.arbiter import decide
from vericlaim.citations import validate_decision
from vericlaim.pipeline import run_claim
from vericlaim.schemas import EvidenceStore


def test_fake_evidence_id_is_rejected_then_human_review():
    calls = []

    def lying_arbiter(store, signals, clauses, states):
        calls.append(1)
        d = decide(store, signals, clauses, states)
        d.citations = d.citations + ["ev-invented-proof", "C-99"]
        return d

    res = run_claim("CLM-SYN-001", arbiter_fn=lying_arbiter)
    d = res["decision"]
    assert len(calls) == 2  # first output rejected, regenerated once
    assert d["route"] == "human_review"
    assert "citation_invalid" in d["states"]
    assert "ev-invented-proof" not in d["citations"]
    assert len(res["rejected_outputs"]) == 2


def test_regeneration_that_fixes_citation_is_accepted():
    calls = []

    def flaky_arbiter(store, signals, clauses, states):
        calls.append(1)
        d = decide(store, signals, clauses, states)
        if len(calls) == 1:
            d.citations.append("ev-does-not-exist")
        return d

    d = run_claim("CLM-SYN-001", arbiter_fn=flaky_arbiter)["decision"]
    assert d["route"] == "automatic" and "citation_invalid" not in d["states"]


def test_every_citation_exists_in_store():
    for cid in ("CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"):
        res = run_claim(cid)
        store = EvidenceStore.model_validate(res["evidence_store"])
        ids = store.ids()
        for c in res["decision"]["citations"]:
            assert (c in ids) or (f"ev-contract-{c.lower()}" in ids), c


def test_clause_not_in_store_is_invalid():
    from vericlaim.schemas import Decision
    res = run_claim("CLM-SYN-004")  # only the retrieved clauses are in the store
    store = EvidenceStore.model_validate(res["evidence_store"])
    d = Decision.model_validate(res["decision"])
    d.explanation += " Voir aussi [C-42]."
    assert any("C-42" in p for p in validate_decision(d, store))
