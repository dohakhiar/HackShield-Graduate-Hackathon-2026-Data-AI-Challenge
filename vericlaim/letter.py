"""Deterministic explanation and draft settlement letter (FR)."""
from __future__ import annotations

from .schemas import Decision

LABEL = {
    "covered": "pris en charge", "not_covered": "non pris en charge", "undetermined": "en cours d'examen",
}


def template_explanation(d: Decision) -> str:
    cites = " ".join(f"[{c}]" for c in d.citations)
    if d.decision == "covered":
        head = (f"Sinistre couvert. Montant eligible : {d.eligible_amount_eur:.0f} EUR apres franchise. "
                f"Risque de fraude {d.fraud_risk} (score {d.fraud_score:.2f}).")
    elif d.decision == "not_covered":
        head = "Sinistre non couvert par les garanties de la police."
    elif d.route == "fraud_review":
        head = (f"Dossier transmis en revue fraude (score {d.fraud_score:.2f}). "
                "Des contradictions doivent etre verifiees ; elles ne prouvent pas une fraude.")
    else:
        head = "Dossier transmis a un gestionnaire : les preuves ne permettent pas de conclure automatiquement."
    return f"{head} {' '.join(d.reasons)} Preuves : {cites}".strip()


def draft_letter(d: Decision) -> str:
    lines = [
        "VeriClaim Mutual (assureur fictif) - PROJET DE LETTRE, a valider par un gestionnaire",
        "",
        f"Objet : votre declaration de sinistre {d.claim_id}",
        "",
        "Madame, Monsieur,",
        "",
    ]
    if d.decision == "covered":
        lines.append(f"Nous avons le plaisir de vous informer que votre sinistre est {LABEL['covered']}. "
                     f"Le montant de l'indemnisation s'eleve a {d.eligible_amount_eur:.2f} EUR, "
                     "franchise contractuelle deduite.")
    elif d.decision == "not_covered":
        lines.append("Apres examen, nous ne pouvons pas prendre en charge ce sinistre au titre de votre contrat. "
                     f"Motif : {d.reasons[0]}")
    elif d.route == "fraud_review":
        lines.append("Votre dossier necessite des verifications complementaires avant toute decision. "
                     "Un gestionnaire pourra vous contacter pour obtenir des precisions.")
    else:
        lines.append("Votre dossier est incomplet ou necessite un examen par un gestionnaire. "
                     "Merci de nous transmettre les pieces manquantes (par exemple le devis de reparation).")
    clauses = [c for c in d.citations if c.startswith("C-")]
    if clauses:
        lines += ["", f"References contractuelles : {', '.join(clauses)}."]
    lines += ["", "Nous restons a votre disposition.", "", "Le service sinistres"]
    return "\n".join(lines)
