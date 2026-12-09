"""Typed contracts shared by every agent.

The EvidenceStore mirrors contracts/evidence-store.schema.json (the official
contract of the starter kit). Agents write Evidence objects; downstream
components (contract reasoner, fraud aggregator, arbiter) read ONLY the store.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

EVIDENCE_ID_PATTERN = r"^ev-[a-z0-9-]+$"


class ErrorState(str, Enum):
    """Error states required by ARCHITECTURE.md."""

    INVALID_INPUT = "invalid_input"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    CITATION_INVALID = "citation_invalid"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class Evidence(BaseModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    source_ref: str = ""
    claim: str
    confidence: float = Field(ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)


class FraudBlock(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)


class ConsistencyBlock(BaseModel):
    status: Literal["consistent", "ambiguous", "inconsistent"] = "consistent"
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    claim_id: str
    domain: Literal["auto"] = "auto"
    evidences: list[Evidence] = Field(default_factory=list)
    fraud: FraudBlock = Field(default_factory=lambda: FraudBlock(score=0.0))
    consistency: ConsistencyBlock = Field(default_factory=ConsistencyBlock)

    # ---- helpers (not part of the JSON contract) ----
    def add(self, ev: Evidence) -> Evidence:
        if self.get(ev.evidence_id) is not None:
            raise ValueError(f"duplicate evidence_id {ev.evidence_id}")
        self.evidences.append(ev)
        return ev

    def get(self, evidence_id: str) -> Evidence | None:
        return next((e for e in self.evidences if e.evidence_id == evidence_id), None)

    def ids(self) -> set[str]:
        return {e.evidence_id for e in self.evidences}

    def by_source(self, source_type: str) -> list[Evidence]:
        return [e for e in self.evidences if e.source_type == source_type]

    def find_attr(self, key: str, source_type: str | None = None) -> list[Evidence]:
        return [
            e for e in self.evidences
            if key in e.attributes and (source_type is None or e.source_type == source_type)
        ]

    def contract_json(self) -> dict[str, Any]:
        """Serialize exactly to the official schema."""
        return self.model_dump(mode="json")


class FraudSignal(BaseModel):
    code: str
    description: str
    weight: float = Field(ge=0.0, le=1.0)
    material: bool = False  # material contradiction in the sense of clause C-04
    evidence_ids: list[str] = Field(default_factory=list)


class AgentRun(BaseModel):
    agent: str
    status: Literal["ok", "partial", "failed", "skipped"]
    state: ErrorState | None = None
    message: str = ""
    duration_ms: float = 0.0
    evidence_ids: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    claim_id: str
    decision: Literal["covered", "not_covered", "undetermined"]
    route: Literal["automatic", "human_review", "fraud_review"]
    fraud_score: float = Field(ge=0.0, le=1.0)
    fraud_risk: Literal["low", "medium", "high", "unknown"]
    fraud_signals: list[FraudSignal] = Field(default_factory=list)
    eligible_amount_eur: float | None = None
    citations: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool
    states: list[ErrorState] = Field(default_factory=list)
    explanation: str = ""
    reasons: list[str] = Field(default_factory=list)

    @field_validator("citations")
    @classmethod
    def _no_empty(cls, v: list[str]) -> list[str]:
        if any(not c.strip() for c in v):
            raise ValueError("empty citation")
        return v
