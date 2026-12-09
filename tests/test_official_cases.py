"""The 4 cases the jury runs (EVALUATOR_GUIDE.md)."""
import json

import pytest

from vericlaim.loader import SYNTH_DIR
from vericlaim.pipeline import run_claim

EXPECTED = {e["claim_id"]: e for e in json.loads((SYNTH_DIR / "expected-results.json").read_text(encoding="utf-8"))}


@pytest.mark.parametrize("claim_id", sorted(EXPECTED))
def test_official_case(claim_id):
    d = run_claim(claim_id)["decision"]
    e = EXPECTED[claim_id]
    assert d["decision"] == e["coverage_decision"]
    assert d["route"] == e["route"]
    assert d["fraud_risk"] == e["fraud_risk"]
    for c in e["required_citations"]:
        assert c in d["citations"], f"{c} missing"


def test_case_001_deductible_applied():
    d = run_claim("CLM-SYN-001")["decision"]
    assert d["eligible_amount_eur"] == 1550
    assert d["needs_human_review"] is False


def test_case_003_flags_contradictions_without_accusing():
    d = run_claim("CLM-SYN-003")["decision"]
    codes = {s["code"] for s in d["fraud_signals"]}
    assert {"ESTIMATE_BEFORE_INCIDENT", "AMOUNT_MISMATCH"} <= codes
    text = (d["explanation"] + " ".join(d["reasons"])).lower()
    assert "ne constituent pas une preuve" in text or "ne prouvent pas" in text


def test_case_002_missing_piece_is_not_fraud():
    d = run_claim("CLM-SYN-002")["decision"]
    assert d["route"] == "human_review" and d["fraud_risk"] == "unknown"


def test_evidence_store_matches_official_schema():
    res = run_claim("CLM-SYN-001")
    assert res["schema_errors"] == []
