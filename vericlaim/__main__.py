"""Command line interface.

    python -m vericlaim run CLM-SYN-001            # one synthetic claim (compact JSON)
    python -m vericlaim run data/sample-claim/claim.json --full
    python -m vericlaim run-all                    # the 4 official cases -> results/
    python -m vericlaim evaluate                   # dev + hidden test splits -> results/
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .loader import REPO_ROOT, SYNTH_DIR
from .pipeline import public_decision, run_claim

RESULTS = REPO_ROOT / "results"


def _print(obj) -> None:
    sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_run(args) -> int:
    res = run_claim(args.claim, use_llm=args.llm or None)
    _print(res if args.full else public_decision(res))
    if args.letter:
        print("\n" + res["letter"])
    return 0


def cmd_run_all(args) -> int:
    expected = {e["claim_id"]: e for e in json.loads((SYNTH_DIR / "expected-results.json").read_text(encoding="utf-8"))}
    out_dir = RESULTS / "official"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, ok_all = [], True
    for cid in expected:
        res = run_claim(cid, use_llm=args.llm or None)
        (out_dir / f"{cid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        d, e = res["decision"], expected[cid]
        missing = [c for c in e["required_citations"] if c not in d["citations"]]
        ok = (d["decision"] == e["coverage_decision"] and d["route"] == e["route"]
              and d["fraud_risk"] == e["fraud_risk"] and not missing)
        ok_all &= ok
        rows.append({"claim_id": cid, "ok": ok,
                     "decision": f"{d['decision']} (attendu {e['coverage_decision']})",
                     "route": f"{d['route']} (attendu {e['route']})",
                     "fraud_risk": f"{d['fraud_risk']} (attendu {e['fraud_risk']}, score {d['fraud_score']})",
                     "citations_requises_manquantes": missing,
                     "eligible_amount_eur": d["eligible_amount_eur"], "latency_ms": res["latency_ms"]})
        if cid == "CLM-SYN-001":
            (RESULTS / "example-decision.json").write_text(
                json.dumps(public_decision(res), ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "official-summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(("OK  " if r["ok"] else "FAIL"), r["claim_id"], "|", r["decision"], "|", r["route"], "|", r["fraud_risk"])
    print(f"\n{sum(r['ok'] for r in rows)}/{len(rows)} cas officiels conformes. Resultats dans {out_dir}")
    return 0 if ok_all else 1


def cmd_evaluate(args) -> int:
    sys.path.insert(0, str(REPO_ROOT))
    from eval.evaluate import main as eval_main
    return eval_main(args.splits, use_llm=args.llm)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="vericlaim", description="VeriClaim - tri de sinistres automobile")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="traiter un dossier (id synthetique ou chemin JSON)")
    r.add_argument("claim")
    r.add_argument("--full", action="store_true", help="afficher EvidenceStore, agents, trace")
    r.add_argument("--letter", action="store_true", help="afficher le projet de lettre")
    r.add_argument("--llm", action="store_true", help="rediger l'explication avec Ollama")
    r.set_defaults(fn=cmd_run)
    a = sub.add_parser("run-all", help="les 4 cas officiels + comparaison aux resultats attendus")
    a.add_argument("--llm", action="store_true")
    a.set_defaults(fn=cmd_run_all)
    e = sub.add_parser("evaluate", help="evaluation sur les splits generes (dev, test)")
    e.add_argument("--splits", nargs="+", default=["dev", "test", "stress", "unseen"])
    e.add_argument("--llm", action="store_true")
    e.set_defaults(fn=cmd_evaluate)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
