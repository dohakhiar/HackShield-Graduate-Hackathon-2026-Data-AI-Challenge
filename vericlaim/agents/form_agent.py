"""Form agent: turns the declaration form into evidence."""
from __future__ import annotations

from ..loader import NormalizedClaim
from ..schemas import Evidence, EvidenceStore
from ..text_utils import areas_in, classify_incident, is_vague, severity_in


def run(claim: NormalizedClaim, store: EvidenceStore) -> list[str]:
    ids: list[str] = []
    ref = claim.source_file.split("/")[-1].split("\\")[-1] or "claim.json"

    if claim.incident_date:
        ids.append(store.add(Evidence(
            evidence_id="ev-form-incident-date", source_type="form",
            source_ref=f"{ref}#/incident/date",
            claim=f"La date du sinistre declaree est le {claim.incident_date}.",
            confidence=1.0, attributes={"incident_date": claim.incident_date},
        )).evidence_id)

    if not claim.incident_type and claim.description:
        inferred = classify_incident(claim.description)
        if inferred:
            ids.append(store.add(Evidence(
                evidence_id="ev-form-incident-type", source_type="form",
                source_ref=f"{ref}#/incident/description",
                claim=(f"Type de sinistre absent du formulaire ; deduit de la description : '{inferred}' "
                       "(classification par mots-cles, a confirmer)."),
                confidence=0.75, attributes={"incident_type": inferred, "inferred": True},
            )).evidence_id)
    if claim.incident_type:
        ids.append(store.add(Evidence(
            evidence_id="ev-form-incident-type", source_type="form",
            source_ref=f"{ref}#/incident/type",
            claim=f"Le type de sinistre declare est '{claim.incident_type}'.",
            confidence=1.0, attributes={"incident_type": claim.incident_type},
        )).evidence_id)

    if claim.description:
        ids.append(store.add(Evidence(
            evidence_id="ev-form-description", source_type="form",
            source_ref=f"{ref}#/incident/description",
            claim=f"Description declaree : \"{claim.description}\".",
            confidence=1.0,
            attributes={
                "description": claim.description,
                "areas": sorted(areas_in(claim.description)),
                "declared_severity": severity_in(claim.description),
                "vague_terms": is_vague(claim.description),
            },
        )).evidence_id)

    if claim.declared_amount_eur is not None:
        ids.append(store.add(Evidence(
            evidence_id="ev-form-declared-amount", source_type="form",
            source_ref=f"{ref}#/estimated_amount_eur",
            claim=f"Le montant declare par l'assure est de {claim.declared_amount_eur:.0f} EUR.",
            confidence=1.0, attributes={"declared_amount_eur": claim.declared_amount_eur},
        )).evidence_id)

    # Inventory of the pieces received: lets the arbiter know what is missing
    # without ever opening the files.
    received = {
        "images": [a.declared_ref for a in claim.images if a.exists and not a.issue],
        "documents": [a.declared_ref for a in claim.documents if a.exists and not a.issue],
        "rejected": [f"{a.declared_ref}: {a.issue}" for a in claim.attachments if a.issue],
    }
    ids.append(store.add(Evidence(
        evidence_id="ev-form-attachments", source_type="form", source_ref=f"{ref}#/attachments",
        claim=(f"Pieces recues : {len(received['images'])} image(s), {len(received['documents'])} "
               f"document(s), {len(received['rejected'])} piece(s) rejetee(s)."),
        confidence=1.0, attributes=received,
    )).evidence_id)
    return ids
