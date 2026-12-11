"""Evaluation bench: runs the pipeline on generated splits and reports metrics.

    python -m vericlaim evaluate            # dev + test
    python eval/evaluate.py test            # only the hidden test split

Outputs results/eval-<split>.json, results/eval-<split>-cases.csv and
results/EVALUATION_RESULTS.md (tables ready for the report).
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim.citations import validate_decision  # noqa: E402
from vericlaim.contract import ClauseIndex, parse_contract  # noqa: E402
from vericlaim.loader import load_policies, normalize_claim  # noqa: E402
from vericlaim.pipeline import run_claim  # noqa: E402
from vericlaim.schemas import Decision, EvidenceStore  # noqa: E402

GEN = ROOT / "eval" / "generated"
RESULTS = ROOT / "results"
ROUTES = ["automatic", "human_review", "fraud_review"]

# Retrieval probes: paraphrased questions (FR/EN) never used as pipeline queries.
RETRIEVAL_PROBES = [
    ("Is a crash with another car covered?", "C-01"),
    ("La garantie collision s'applique-t-elle pendant la periode du contrat ?", "C-01"),
    ("engine breakdown with no accident", "C-02"),
    ("panne mecanique moteur sans choc", "C-02"),
    ("the customer did not send any photo or repair quote", "C-03"),
    ("piece manquante, que faire ?", "C-03"),
    ("the estimate date contradicts the incident date", "C-04"),
    ("incoherences entre la declaration et le devis", "C-04"),
    ("how much is taken off the repair amount", "C-05"),
    ("franchise a deduire du montant", "C-05"),
]


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))] if xs else 0.0


def evaluate_split(split: str, use_llm: bool = False) -> dict:
    d = GEN / split
    claims = json.loads((d / "claims.json").read_text(encoding="utf-8"))
    labels = {l["claim_id"]: l for l in json.loads((d / "labels.json").read_text(encoding="utf-8"))}
    policies = load_policies(d / "policies.json")

    rows, lat, agent_fail = [], [], defaultdict(lambda: [0, 0])
    route_cm = {a: Counter() for a in ROUTES}
    fraud_scores = defaultdict(list)
    tp = fp = fn = tn = 0
    for raw in claims:
        lab = labels[raw["claim_id"]]
        nc = normalize_claim(raw, d, policies, "claims.json")
        res = run_claim(nc, use_llm=use_llm)
        dec = res["decision"]
        store = EvidenceStore.model_validate(res["evidence_store"])
        valid = not validate_decision(Decision.model_validate(dec), store)
        lat.append(res["latency_ms"])
        for r in res["agent_runs"]:
            k = r["agent"].split(":")[0]
            agent_fail[k][1] += 1
            agent_fail[k][0] += r["status"] == "failed"

        ext_amount = next((e["attributes"]["amount_eur"] for e in res["evidence_store"]["evidences"]
                           if e["attributes"].get("is_estimate") and "amount_eur" in e["attributes"]), None)
        ext_date = next((e["attributes"]["document_date"] for e in res["evidence_store"]["evidences"]
                         if e["attributes"].get("is_estimate") and "document_date" in e["attributes"]), None)
        missing_cites = [c for c in lab["required_citations"] if c not in dec["citations"]]
        amount_ok = (lab["eligible_amount_eur"] is None or
                     (dec["eligible_amount_eur"] is not None and abs(dec["eligible_amount_eur"] - lab["eligible_amount_eur"]) < 0.01))
        route_cm[lab["route"]][dec["route"]] += 1
        exp_f, pred_f = lab["route"] == "fraud_review", dec["route"] == "fraud_review"
        tp += exp_f and pred_f
        fp += (not exp_f) and pred_f
        fn += exp_f and not pred_f
        tn += (not exp_f) and not pred_f
        fraud_scores["fraud_review attendu" if exp_f else "autre"].append(dec["fraud_score"])
        rows.append({
            "claim_id": raw["claim_id"], "scenario": lab["scenario"],
            "expected_decision": lab["coverage_decision"], "predicted_decision": dec["decision"],
            "expected_route": lab["route"], "predicted_route": dec["route"],
            "expected_risk": lab["fraud_risk"], "predicted_risk": dec["fraud_risk"],
            "fraud_score": dec["fraud_score"],
            "decision_ok": dec["decision"] == lab["coverage_decision"],
            "route_ok": dec["route"] == lab["route"],
            "citations_valid": valid, "missing_required_citations": " ".join(missing_cites),
            "eligible_ok": amount_ok,
            "extracted_amount_ok": (lab["truth_estimate_amount"] is None or
                                    (ext_amount is not None and abs(ext_amount - lab["truth_estimate_amount"]) < 0.01))
            if lab["scenario"] != "corrupted_estimate" else None,
            "extracted_amount": ext_amount, "truth_amount": lab["truth_estimate_amount"],
            "extracted_date_ok": (lab["truth_estimate_date"] is None or ext_date == lab["truth_estimate_date"])
            if lab["scenario"] != "corrupted_estimate" else None,
            "states": " ".join(dec["states"]), "latency_ms": res["latency_ms"],
            "signals": " ".join(s["code"] for s in dec["fraud_signals"]),
        })

    n = len(rows)
    auto_pred = [r for r in rows if r["predicted_route"] == "automatic"]
    review_pred = [r for r in rows if r["predicted_route"] != "automatic"]
    ext = [r for r in rows if r["extracted_amount_ok"] is not None and r["truth_amount"] is not None]
    ext_d = [r for r in rows if r["extracted_date_ok"] is not None and r["truth_amount"] is not None]
    p, rcl, f1 = prf(tp, fp, fn)
    by_scn = defaultdict(lambda: [0, 0])
    for r in rows:
        by_scn[r["scenario"]][1] += 1
        by_scn[r["scenario"]][0] += r["decision_ok"] and r["route_ok"]
    metrics = {
        "split": split, "n_cases": n,
        "decision_accuracy": sum(r["decision_ok"] for r in rows) / n,
        "route_accuracy": sum(r["route_ok"] for r in rows) / n,
        "joint_accuracy": sum(r["decision_ok"] and r["route_ok"] for r in rows) / n,
        "automatic_route_precision": (sum(r["expected_route"] == "automatic" and r["decision_ok"] for r in auto_pred)
                                      / len(auto_pred)) if auto_pred else None,
        "review_route_precision": (sum(r["expected_route"] != "automatic" for r in review_pred) / len(review_pred))
        if review_pred else None,
        "human_review_rate_predicted": len(review_pred) / n,
        "human_review_rate_expected": sum(r["expected_route"] != "automatic" for r in rows) / n,
        "citation_validity_rate": sum(r["citations_valid"] for r in rows) / n,
        "required_citation_recall": sum(not r["missing_required_citations"] for r in rows) / n,
        "eligible_amount_exact": (sum(r["eligible_ok"] for r in rows if r["expected_decision"] == "covered")
                                  / max(1, sum(r["expected_decision"] == "covered" for r in rows))),
        "extraction_amount_exact_match": sum(r["extracted_amount_ok"] for r in ext) / len(ext) if ext else None,
        "extraction_date_exact_match": sum(r["extracted_date_ok"] for r in ext_d) / len(ext_d) if ext_d else None,
        "fraud_review": {"precision": p, "recall": rcl, "f1": f1, "tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "fraud_score_mean": {k: round(statistics.mean(v), 3) for k, v in fraud_scores.items()},
        "route_confusion": {k: dict(v) for k, v in route_cm.items()},
        "latency_ms_mean": round(statistics.mean(lat), 2), "latency_ms_p95": round(p95(lat), 2),
        "agent_failure_rate": {k: round(v[0] / v[1], 3) for k, v in agent_fail.items()},
        "accuracy_by_scenario": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_scn.items())},
        "errors": [r for r in rows if not (r["decision_ok"] and r["route_ok"]) or r["missing_required_citations"]
                   or not r["eligible_ok"] or r["extracted_amount_ok"] is False or r["extracted_date_ok"] is False],
        "llm": use_llm,
        "cost_eur_per_claim": 0.0 if not use_llm else "local model: 0 EUR API, see latency",
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"eval-{split}.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(RESULTS / f"eval-{split}-cases.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return metrics


def retrieval_eval() -> dict:
    ix = ClauseIndex(parse_contract())
    hits = [(q, exp, (ix.search(q, 1) or [(None, 0)])[0][0]) for q, exp in RETRIEVAL_PROBES]
    ok = sum(c is not None and c.clause_id == exp for _, exp, c in hits)
    return {"hit_at_1": ok / len(hits), "n": len(hits),
            "misses": [{"query": q, "expected": e, "got": c.clause_id if c else None}
                       for q, e, c in hits if not c or c.clause_id != e]}


def to_markdown(all_m: list[dict], retr: dict) -> str:
    L = ["# Resultats d'evaluation VeriClaim", "",
         "Genere par `python -m vericlaim evaluate`. `dev` a servi a regler les regles ; `test` (graine et formulations "
         "differentes) n'a jamais servi au reglage ; `stress` utilise volontairement des formulations et un format de devis "
         "inconnus ; il a ensuite servi a corriger les extracteurs. `unseen` a ete ecrit apres cette correction et "
         "n'a jamais servi au reglage : c'est la mesure de generalisation la plus honnete.", "",
         "| Metrique | " + " | ".join(m["split"] for m in all_m) + " |",
         "|---|" + "---:|" * len(all_m)]

    def row(name, fn):
        L.append(f"| {name} | " + " | ".join(fn(m) for m in all_m) + " |")
    row("Dossiers", lambda m: str(m["n_cases"]))
    row("Exactitude decision", lambda m: pct(m["decision_accuracy"]))
    row("Exactitude routage", lambda m: pct(m["route_accuracy"]))
    row("Exactitude decision + routage", lambda m: pct(m["joint_accuracy"]))
    row("Precision route automatique", lambda m: pct(m["automatic_route_precision"] or 0))
    row("Taux de revue humaine (predit / attendu)",
        lambda m: f"{pct(m['human_review_rate_predicted'])} / {pct(m['human_review_rate_expected'])}")
    row("Citations valides", lambda m: pct(m["citation_validity_rate"]))
    row("Citations requises presentes", lambda m: pct(m["required_citation_recall"]))
    row("Montant eligible exact (cas couverts)", lambda m: pct(m["eligible_amount_exact"]))
    row("Extraction montant devis (exact)", lambda m: pct(m["extraction_amount_exact_match"] or 0))
    row("Extraction date devis (exact)", lambda m: pct(m["extraction_date_exact_match"] or 0))
    row("Revue fraude : precision", lambda m: pct(m["fraud_review"]["precision"]))
    row("Revue fraude : rappel", lambda m: pct(m["fraud_review"]["recall"]))
    row("Revue fraude : F1", lambda m: f"{m['fraud_review']['f1']:.2f}")
    row("Latence moyenne / p95 (ms)", lambda m: f"{m['latency_ms_mean']} / {m['latency_ms_p95']}")
    L += ["", f"Recherche de clauses (RAG, {retr['n']} questions paraphrasees FR/EN) : hit@1 = {pct(retr['hit_at_1'])}", ""]
    for m in all_m:
        L += [f"## Split {m['split']}", "", "Matrice de confusion du routage (ligne = attendu, colonne = predit) :", "",
              "| attendu \\ predit | " + " | ".join(ROUTES) + " |", "|---|" + "---:|" * len(ROUTES)]
        for a in ROUTES:
            L.append(f"| {a} | " + " | ".join(str(m["route_confusion"][a].get(p, 0)) for p in ROUTES) + " |")
        fr = m["fraud_review"]
        L += ["", f"Fraude (positif = revue fraude) : TP={fr['tp']} FP={fr['fp']} FN={fr['fn']} TN={fr['tn']}. "
              f"Score moyen : {m['fraud_score_mean']}", "",
              "Exactitude par scenario : " + ", ".join(f"{k} {v}" for k, v in m["accuracy_by_scenario"].items()), "",
              f"Taux d'echec par agent : {m['agent_failure_rate']}", ""]
        if m["errors"]:
            L += ["Erreurs :", ""]
            for e in m["errors"]:
                L.append(f"- `{e['claim_id']}` ({e['scenario']}) : attendu {e['expected_decision']}/{e['expected_route']}, "
                         f"predit {e['predicted_decision']}/{e['predicted_route']} ; signaux `{e['signals']}` ; "
                         f"montant extrait {e['extracted_amount']} (vrai {e['truth_amount']})")
            L.append("")
    return "\n".join(L)


def main(splits: list[str] | None = None, use_llm: bool = False) -> int:
    splits = splits or ["dev", "test", "stress", "unseen"]
    if not all((GEN / s / "claims.json").exists() for s in splits):
        from eval.generate_cases import main as gen
        gen()
    all_m = [evaluate_split(s, use_llm) for s in splits]
    retr = retrieval_eval()
    (RESULTS / "eval-retrieval.json").write_text(json.dumps(retr, ensure_ascii=False, indent=2), encoding="utf-8")
    md = to_markdown(all_m, retr)
    (RESULTS / "EVALUATION_RESULTS.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or None))
