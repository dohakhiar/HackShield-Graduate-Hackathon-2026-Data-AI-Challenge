"""Contract RAG: section-aware clause chunking + BM25 retrieval.

Each clause ("## Clause C-0X - Title") is one chunk, so a retrieved passage is
always a complete clause with a stable identifier that can be cited and checked.
The contract reasoner writes the retrieved clauses into the EvidenceStore as
``ev-contract-c-0x`` evidences: the arbiter therefore sees contract text only
through the store.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .schemas import Evidence, EvidenceStore
from .text_utils import fold

DEFAULT_CONTRACT = Path(__file__).resolve().parent.parent / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
CLAUSE_RE = re.compile(r"^##\s*Clause\s+(C-\d+)\s*[-:]\s*(.+)$", re.M)
MIN_SCORE = 1.5  # below this, no clause is considered relevant
STOP = set("the a an of is are be to and or in on by when it its de la le les des du un une et ou en est a".split())
# light query expansion FR/EN -> contract vocabulary
SYNONYMS = {
    "panne": "failure", "mecanique": "mechanical", "moteur": "engine mechanical",
    "franchise": "deductible", "manquant": "missing", "manquante": "missing",
    "absent": "missing", "piece": "evidence", "pieces": "evidence", "preuve": "evidence",
    "contradiction": "contradictions", "incoherence": "contradictions", "fraude": "fraud",
    "garantie": "covered coverage", "couvert": "covered", "exclu": "excluded", "exclusion": "excluded",
    "dates": "date", "devis": "estimate repair", "accident": "collision", "choc": "collision",
}


@dataclass
class Clause:
    clause_id: str
    title: str
    text: str

    @property
    def evidence_id(self) -> str:
        return f"ev-contract-{self.clause_id.lower()}"


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9_]+", fold(text).replace("_", " "))
    out: list[str] = []
    for t in toks:
        if t in STOP:
            continue
        out.extend(SYNONYMS.get(t, t).split())
    return [_stem(t) for t in out]


def _stem(t: str) -> str:
    """Crude stemming: 'covered'/'coverage' -> 'cover', 'contradictions' -> 'contradiction'."""
    for prefix in ("cover", "exclu", "contradict", "deduct", "evidenc", "insur"):
        if t.startswith(prefix):
            return prefix
    return t[:-1] if len(t) > 4 and t.endswith("s") else t


def parse_contract(path: Path | None = None) -> list[Clause]:
    text = Path(path or DEFAULT_CONTRACT).read_text(encoding="utf-8")
    matches = list(CLAUSE_RE.finditer(text))
    clauses = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end].strip()
        clauses.append(Clause(m.group(1), m.group(2).strip(), body))
    return clauses


class ClauseIndex:
    """Okapi BM25 over clause title + body."""

    def __init__(self, clauses: list[Clause], k1: float = 1.5, b: float = 0.75):
        self.clauses = clauses
        self.docs = [tokenize(c.title + " " + c.title + " " + c.text) for c in clauses]
        self.k1, self.b = k1, b
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def search(self, query: str, k: int = 3) -> list[tuple[Clause, float]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i])
            s = 0.0
            for t in q:
                if t in tf:
                    s += self.idf[t] * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
            scores.append((self.clauses[i], s))
        scores.sort(key=lambda x: -x[1])
        return [(c, s) for c, s in scores[:k] if s > 0]

    def get(self, clause_id: str) -> Clause | None:
        return next((c for c in self.clauses if c.clause_id == clause_id), None)


# Questions the contract reasoner asks, built from facts in the EvidenceStore.
def build_queries(store: EvidenceStore) -> dict[str, str]:
    itype = next((e.attributes["incident_type"] for e in store.find_attr("incident_type")), "")
    return {
        "coverage": f"{itype.replace('_', ' ')} damage covered",
        "period": "incident occurs between the policy effective dates",
        "evidence": "missing evidence description of the incident reasonable evidence of the damage human review",
        "fraud": "material contradictions declared date damage description repair estimate fraud review",
        "deductible": "covered claim accepted deductible subtracted eligible repair amount",
    }


def run_reasoner(store: EvidenceStore, index: ClauseIndex) -> dict[str, str | None]:
    """Retrieve one clause per question; write retrieved clauses into the store.

    Returns {question: clause_id or None}.
    """
    picked: dict[str, str | None] = {}
    for intent, query in build_queries(store).items():
        hits = index.search(query, k=1)
        if not hits or hits[0][1] < MIN_SCORE:
            picked[intent] = None
            continue
        clause, score = hits[0]
        picked[intent] = clause.clause_id
        if store.get(clause.evidence_id) is None:
            store.add(Evidence(
                evidence_id=clause.evidence_id, source_type="contract",
                source_ref=f"{DEFAULT_CONTRACT.name}#{clause.clause_id}",
                claim=f"Clause {clause.clause_id} ({clause.title}) : {clause.text}",
                confidence=min(1.0, 0.5 + score / 20),
                attributes={"clause_id": clause.clause_id, "title": clause.title,
                            "retrieved_for": [intent], "bm25": round(score, 3)},
            ))
        else:
            ev = store.get(clause.evidence_id)
            ev.attributes.setdefault("retrieved_for", []).append(intent)
    return picked
