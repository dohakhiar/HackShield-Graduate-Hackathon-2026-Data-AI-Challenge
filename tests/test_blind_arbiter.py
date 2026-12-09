"""The arbiter must decide from the EvidenceStore alone, with raw pieces unavailable."""
import builtins
import inspect
from pathlib import Path

from vericlaim import arbiter
from vericlaim.contract import ClauseIndex, parse_contract, run_reasoner
from vericlaim.fraud import run as fraud_run
from vericlaim.pipeline import run_claim
from vericlaim.schemas import EvidenceStore


def test_arbiter_source_never_opens_files():
    src = inspect.getsource(arbiter)
    for forbidden in ("open(", "read_text", "read_bytes", "Path(", "loader", "Attachment"):
        assert forbidden not in src, forbidden


def test_arbiter_works_with_raw_files_unavailable(monkeypatch):
    res = run_claim("CLM-SYN-003")
    store = EvidenceStore.model_validate(res["evidence_store"])
    clauses = res["retrieved_clauses"]

    def no_files(*a, **k):
        raise AssertionError("arbiter tried to open a file")

    monkeypatch.setattr(builtins, "open", no_files)
    monkeypatch.setattr(Path, "read_text", no_files)
    monkeypatch.setattr(Path, "read_bytes", no_files)
    signals = fraud_run(store)
    d = arbiter.decide(store, signals, clauses, [])
    assert d.route == "fraud_review"
