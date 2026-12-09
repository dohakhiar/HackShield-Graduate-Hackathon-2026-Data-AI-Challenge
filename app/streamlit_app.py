"""VeriClaim demo + human review portal + evaluation dashboard.

    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim.loader import SYNTH_DIR, load_policies, normalize_claim  # noqa: E402
from vericlaim.pipeline import run_claim  # noqa: E402

RESULTS = ROOT / "results"
REVIEW_LOG = RESULTS / "review-log.jsonl"
ROUTE_LABEL = {"automatic": "Decision automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}

st.set_page_config(page_title="VeriClaim - Data Defenders", layout="wide")


def claim_sources() -> dict[str, tuple]:
    src: dict[str, tuple] = {}
    for c in json.loads((SYNTH_DIR / "claims.json").read_text(encoding="utf-8")):
        src[f"Officiel - {c['claim_id']} - {c['incident']['description'][:45]}"] = ("id", c["claim_id"])
    src["Demo - data/sample-claim/claim.json"] = ("path", str(SYNTH_DIR.parent / "sample-claim" / "claim.json"))
    for split in ("test", "stress"):
        d = ROOT / "eval" / "generated" / split
        if (d / "claims.json").exists():
            labels = {l["claim_id"]: l for l in json.loads((d / "labels.json").read_text(encoding="utf-8"))}
            for c in json.loads((d / "claims.json").read_text(encoding="utf-8")):
                src[f"{split} - {c['claim_id']} - {labels[c['claim_id']]['scenario']}"] = ("gen", (split, c))
    return src


@st.cache_data(show_spinner=False)
def process(kind: str, key: str, payload_json: str, use_llm: bool) -> dict:
    if kind == "gen":
        split, raw = json.loads(payload_json)
        d = ROOT / "eval" / "generated" / split
        return run_claim(normalize_claim(raw, d, load_policies(d / "policies.json"), "claims.json"), use_llm=use_llm)
    return run_claim(key, use_llm=use_llm)


def run_source(src: tuple, use_llm: bool = False) -> dict:
    kind, val = src
    if kind == "gen":
        return process(kind, val[1]["claim_id"], json.dumps(val), use_llm)
    return process(kind, val, "", use_llm)


def evidence_text(res: dict, ref: str) -> str:
    eid = f"ev-contract-{ref.lower()}" if ref.startswith("C-") else ref
    ev = next((e for e in res["evidence_store"]["evidences"] if e["evidence_id"] == eid), None)
    return ev["claim"] if ev else "INTROUVABLE"


st.title("VeriClaim - tri explicable des sinistres auto")
st.caption("HackShield 2026 - equipe Data Defenders - donnees 100 % synthetiques, assureur fictif")
tab_demo, tab_review, tab_eval = st.tabs(["Traiter un dossier", "File de revue humaine", "Evaluation"])

sources = claim_sources()

with tab_demo:
    c1, c2 = st.columns([3, 1])
    choice = c1.selectbox("Dossier", list(sources))
    use_llm = c2.toggle("Explication LLM (Ollama)", value=False)
    res = run_source(sources[choice], use_llm)
    d = res["decision"]

    m = st.columns(5)
    m[0].metric("Decision", d["decision"])
    m[1].metric("Routage", ROUTE_LABEL[d["route"]])
    m[2].metric("Score fraude", f"{d['fraud_score']:.2f}", d["fraud_risk"])
    m[3].metric("Montant eligible", "-" if d["eligible_amount_eur"] is None else f"{d['eligible_amount_eur']:.0f} EUR")
    m[4].metric("Latence", f"{res['latency_ms']:.0f} ms")
    if d["states"]:
        st.warning("Etats : " + ", ".join(d["states"]))
    st.info(d["explanation"])

    st.subheader("1. Sorties des specialistes")
    st.dataframe(pd.DataFrame(res["agent_runs"])[["agent", "status", "state", "duration_ms", "message"]],
                 width="stretch", hide_index=True)

    st.subheader("2. EvidenceStore (seule entree de l'arbitre)")
    ev = pd.DataFrame(res["evidence_store"]["evidences"])
    st.dataframe(ev[["evidence_id", "source_type", "claim", "confidence", "source_ref"]],
                 width="stretch", hide_index=True)

    st.subheader("3. Citations verifiees")
    st.dataframe(pd.DataFrame([{"citation": c, "preuve": evidence_text(res, c)} for c in d["citations"]]),
                 width="stretch", hide_index=True)

    st.subheader("4. Signaux de fraude (aucun n'est une preuve)")
    if d["fraud_signals"]:
        st.dataframe(pd.DataFrame(d["fraud_signals"]), width="stretch", hide_index=True)
    else:
        st.write("Aucun signal.")

    with st.expander("Projet de lettre"):
        st.text(res["letter"])
    with st.expander("JSON complet"):
        st.json(res)

with tab_review:
    st.write("Dossiers orientes vers un humain (cas officiels + split test). La decision du gestionnaire est journalisee.")
    queue = []
    for name, src in sources.items():
        if name.startswith("stress"):
            continue
        r = run_source(src)
        if r["decision"]["needs_human_review"]:
            queue.append((name, r))
    st.metric("Dossiers en attente", len(queue))
    for name, r in queue:
        d = r["decision"]
        with st.expander(f"{ROUTE_LABEL[d['route']]} - {name} - score {d['fraud_score']:.2f}"):
            st.write(d["explanation"])
            for s in d["fraud_signals"]:
                st.write(f"- **{s['code']}** : {s['description']} (preuves : {', '.join(s['evidence_ids'])})")
            note = st.text_input("Commentaire", key=f"note-{name}")
            b1, b2, b3 = st.columns(3)
            for col, verdict in ((b1, "accepter"), (b2, "refuser"), (b3, "demander des pieces")):
                if col.button(verdict.capitalize(), key=f"{verdict}-{name}"):
                    RESULTS.mkdir(exist_ok=True)
                    with open(REVIEW_LOG, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"claim_id": d["claim_id"], "verdict": verdict, "note": note,
                                             "system_route": d["route"], "fraud_score": d["fraud_score"],
                                             "at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False) + "\n")
                    st.success(f"Decision '{verdict}' enregistree pour {d['claim_id']}")

with tab_eval:
    files = sorted(RESULTS.glob("eval-*.json"))
    files = [f for f in files if f.stem != "eval-retrieval"]
    if not files:
        st.write("Lancez `python -m vericlaim evaluate` pour generer les resultats.")
    else:
        ms = [json.loads(f.read_text(encoding="utf-8")) for f in files]
        keys = ["n_cases", "decision_accuracy", "route_accuracy", "joint_accuracy", "automatic_route_precision",
                "human_review_rate_predicted", "citation_validity_rate", "required_citation_recall",
                "extraction_amount_exact_match", "latency_ms_mean", "latency_ms_p95"]
        st.dataframe(pd.DataFrame({m["split"]: {k: m[k] for k in keys} for m in ms}), width="stretch")
        st.subheader("Revue fraude (positif = revue fraude attendue)")
        st.dataframe(pd.DataFrame({m["split"]: m["fraud_review"] for m in ms}), width="stretch")
        for m in ms:
            st.subheader(f"Matrice de confusion du routage - {m['split']}")
            st.dataframe(pd.DataFrame(m["route_confusion"]).T.fillna(0).astype(int), width="stretch")
        retr = RESULTS / "eval-retrieval.json"
        if retr.exists():
            r = json.loads(retr.read_text(encoding="utf-8"))
            st.metric("RAG clauses : hit@1", f"{100 * r['hit_at_1']:.0f} %")
            if r["misses"]:
                st.dataframe(pd.DataFrame(r["misses"]), hide_index=True)
