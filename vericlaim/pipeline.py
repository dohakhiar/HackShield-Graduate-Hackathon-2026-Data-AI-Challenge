"""Deterministic orchestrator.

The coordinator is plain code: it decides the steps, the parallelism, the
retries and the error states. Specialists run in parallel, each on its own
modality, and write into a private EvidenceStore merged in a fixed order
(reproducible output). Any agent failure becomes an explicit state and the
graph always runs to the end.
"""
from __future__ import annotations

import copy
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from . import fraud, letter, llm
from .agents import audio_agent, document_agent, form_agent, image_agent, policy_agent
from .arbiter import decide
from .citations import refs_in_text, validate_decision
from .contract import ClauseIndex, parse_contract, run_reasoner
from .loader import NormalizedClaim, load_claim
from .schemas import AgentRun, Decision, ErrorState, EvidenceStore

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "contracts" / "evidence-store.schema.json"
_INDEX: ClauseIndex | None = None


def clause_index() -> ClauseIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = ClauseIndex(parse_contract())
    return _INDEX


def _timed(name: str, fn: Callable[[EvidenceStore], tuple[list[str], ErrorState | None, str]],
           claim_id: str) -> tuple[AgentRun, EvidenceStore]:
    store = EvidenceStore(claim_id=claim_id)
    t = time.perf_counter()
    try:
        ids, state, msg = fn(store)
        status = "ok" if state is None else ("partial" if ids else "failed")
    except Exception as exc:  # unexpected crash of a specialist: isolate it
        ids, state, msg, status = [], ErrorState.EXTRACTION_FAILED, f"{type(exc).__name__}: {exc}", "failed"
    run = AgentRun(agent=name, status=status, state=state, message=msg,
                   duration_ms=round((time.perf_counter() - t) * 1000, 2), evidence_ids=ids)
    return run, store


def _schema_errors(store: EvidenceStore) -> list[str]:
    try:
        import jsonschema
    except ImportError:  # pydantic validation already ran
        return []
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    # works with jsonschema 3.x and 4.x: older versions fall back to draft-07,
    # which covers every keyword used by the official schema
    validator_cls = jsonschema.validators.validator_for(schema, default=jsonschema.Draft7Validator)
    return [e.message for e in validator_cls(schema).iter_errors(store.contract_json())]


def run_claim(claim: str | Path | dict | NormalizedClaim,
              arbiter_fn: Callable[..., Decision] = decide,
              use_llm: bool | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    nc = claim if isinstance(claim, NormalizedClaim) else load_claim(claim)
    states: list[ErrorState] = [i.state for i in nc.issues]

    # ---- specialists (parallel) ----
    jobs: list[tuple[str, Callable]] = [
        ("form_agent", lambda s: (form_agent.run(nc, s), None, "")),
        ("policy_agent", lambda s: (policy_agent.run(nc, s), None, "") if nc.policy
         else ([], ErrorState.INVALID_INPUT, "police introuvable")),
    ]
    usable_docs = [a for a in nc.documents if a.exists and not a.issue]
    usable_imgs = [a for a in nc.images if a.exists and not a.issue]
    for i, att in enumerate(usable_docs):
        def doc_job(s, att=att, i=i):
            r = document_agent.run_one(att, s, i)
            return r.evidence_ids, r.state, r.message
        jobs.append((f"document_agent:{att.path.name}", doc_job))
    for att in usable_imgs:
        def img_job(s, att=att):
            r = image_agent.run_one(att, s)
            return r.evidence_ids, r.state, f"{r.backend} {r.message}".strip()
        jobs.append((f"image_agent:{att.path.name}", img_job))

    for att in [a for a in nc.audios if a.exists and not a.issue]:
        def audio_job(s, att=att):
            r = audio_agent.run_one(att, s)
            return r.evidence_ids, r.state, f"{r.backend} {r.message}".strip()
        jobs.append((f"audio_agent:{att.path.name}", audio_job))

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda j: _timed(j[0], j[1], nc.claim_id), jobs))

    store = EvidenceStore(claim_id=nc.claim_id)
    runs: list[AgentRun] = []
    for run, sub in results:  # deterministic merge order
        runs.append(run)
        if run.state:
            states.append(run.state)
        for ev in sub.evidences:
            store.add(ev)

    # ---- contract RAG ----
    t = time.perf_counter()
    clauses = run_reasoner(store, clause_index())
    runs.append(AgentRun(agent="contract_reasoner", status="ok",
                         duration_ms=round((time.perf_counter() - t) * 1000, 2),
                         message=json.dumps(clauses), evidence_ids=[]))

    # ---- fraud + consistency ----
    t = time.perf_counter()
    signals = fraud.run(store)
    runs.append(AgentRun(agent="fraud_aggregator", status="ok",
                         duration_ms=round((time.perf_counter() - t) * 1000, 2),
                         message=f"score={store.fraud.score}"))

    schema_errors = _schema_errors(store)
    if schema_errors:
        states.append(ErrorState.EXTRACTION_FAILED)

    # ---- blind arbiter + citation validation (1 regeneration) ----
    t = time.perf_counter()
    rejected: list[dict] = []
    decision: Decision | None = None
    for attempt in range(2):
        candidate = arbiter_fn(copy.deepcopy(store), signals, clauses, list(states))
        problems = validate_decision(candidate, store)
        if not problems:
            decision = candidate
            break
        rejected.append({"attempt": attempt + 1, "invalid_citations": problems})
    if decision is None:
        valid = [c for c in candidate.citations if c not in {p.split(" ")[0] for p in rejected[-1]["invalid_citations"]}]
        decision = Decision(
            claim_id=nc.claim_id, decision="undetermined", route="human_review",
            fraud_score=store.fraud.score, fraud_risk="unknown", fraud_signals=[], citations=valid,
            confidence=0.0, needs_human_review=True,
            states=sorted(set(states) | {ErrorState.CITATION_INVALID, ErrorState.NEEDS_HUMAN_REVIEW},
                          key=lambda s: s.value),
            reasons=["Sortie de l'arbitre rejetee deux fois (citations inexistantes) : revue humaine."],
        )
    runs.append(AgentRun(agent="arbiter", status="ok" if not rejected else "partial",
                         state=ErrorState.CITATION_INVALID if rejected else None,
                         duration_ms=round((time.perf_counter() - t) * 1000, 2),
                         message=json.dumps(rejected, ensure_ascii=False) if rejected else ""))

    # ---- explanation (optional LLM, validated) ----
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    explanation_source = "template"
    decision.explanation = letter.template_explanation(decision)
    if use_llm if use_llm is not None else llm.enabled():
        t = time.perf_counter()
        feedback = ""
        for _ in range(2):
            try:
                text, u = llm.explain(decision, store, feedback)
            except (RuntimeError, ValueError) as exc:
                runs.append(AgentRun(agent="llm_writer", status="failed", state=ErrorState.EXTRACTION_FAILED,
                                     message=str(exc)))
                break
            usage = {k: usage[k] + u.get(k, 0) for k in usage}
            from .citations import invalid_refs
            bad = invalid_refs(refs_in_text(text), store)
            if not bad and refs_in_text(text):
                decision.explanation, explanation_source = text, f"llm:{llm.model_name()}"
                break
            feedback = f"citations invalides ou absentes: {bad or 'aucune citation'}"
            rejected.append({"llm_output_rejected": feedback})
        runs.append(AgentRun(agent="llm_writer", status="ok" if explanation_source != "template" else "partial",
                             duration_ms=round((time.perf_counter() - t) * 1000, 2), message=explanation_source))

    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "decision": decision.model_dump(mode="json"),
        "evidence_store": store.contract_json(),
        "agent_runs": [r.model_dump(mode="json") for r in runs],
        "retrieved_clauses": clauses,
        "schema_errors": schema_errors,
        "rejected_outputs": rejected,
        "explanation_source": explanation_source,
        "letter": letter.draft_letter(decision),
        "latency_ms": latency_ms,
        "llm_usage": usage,
    }


def public_decision(result: dict[str, Any]) -> dict[str, Any]:
    """Compact output in the format of RESULTS_EXPECTATIONS.md."""
    d = result["decision"]
    return {
        "claim_id": d["claim_id"], "decision": d["decision"], "route": d["route"],
        "fraud_score": d["fraud_score"], "fraud_risk": d["fraud_risk"],
        "fraud_signals": [f"[{s['code']}] {s['description']}" for s in d["fraud_signals"]],
        "eligible_amount_eur": d["eligible_amount_eur"], "citations": d["citations"],
        "confidence": d["confidence"], "needs_human_review": d["needs_human_review"],
        "states": d["states"], "explanation": d["explanation"],
    }
