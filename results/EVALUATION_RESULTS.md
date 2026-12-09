# Resultats d'evaluation VeriClaim

Genere par `python -m vericlaim evaluate`. `dev` a servi a regler les regles ; `test` (graine et formulations differentes) n'a jamais servi au reglage ; `stress` utilise volontairement des formulations et un format de devis inconnus pour mesurer les limites des extracteurs.

| Metrique | dev | test | stress |
|---|---:|---:|---:|
| Dossiers | 56 | 56 | 56 |
| Exactitude decision | 100.0% | 100.0% | 92.9% |
| Exactitude routage | 100.0% | 100.0% | 67.9% |
| Exactitude decision + routage | 100.0% | 100.0% | 67.9% |
| Precision route automatique | 100.0% | 100.0% | 100.0% |
| Taux de revue humaine (predit / attendu) | 71.4% / 71.4% | 71.4% / 71.4% | 78.6% / 71.4% |
| Citations valides | 100.0% | 100.0% | 100.0% |
| Citations requises presentes | 100.0% | 100.0% | 75.0% |
| Montant eligible exact (cas couverts) | 100.0% | 100.0% | 0.0% |
| Extraction montant devis (exact) | 100.0% | 100.0% | 0.0% |
| Extraction date devis (exact) | 100.0% | 100.0% | 0.0% |
| Revue fraude : precision | 100.0% | 100.0% | 60.0% |
| Revue fraude : rappel | 100.0% | 100.0% | 37.5% |
| Revue fraude : F1 | 1.00 | 1.00 | 0.46 |
| Latence moyenne / p95 (ms) | 3.23 / 3.08 | 2.38 / 3.49 | 2.18 / 2.75 |

Recherche de clauses (RAG, 10 questions paraphrasees FR/EN) : hit@1 = 70.0%

## Split dev

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 16 | 0 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 0 | 16 |

Fraude (positif = revue fraude) : TP=16 FP=0 FN=0 TN=40. Score moyen : {'autre': 0.042, 'fraud_review attendu': 0.525}

Exactitude par scenario : area_mismatch 4/4, clean_covered 4/4, corrupted_estimate 4/4, estimate_before_incident 4/4, excluded_mechanical 4/4, inflated_amount 4/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.071, 'document_agent': 0.083, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0}

## Split test

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 16 | 0 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 0 | 16 |

Fraude (positif = revue fraude) : TP=16 FP=0 FN=0 TN=40. Score moyen : {'autre': 0.042, 'fraud_review attendu': 0.531}

Exactitude par scenario : area_mismatch 4/4, clean_covered 4/4, corrupted_estimate 4/4, estimate_before_incident 4/4, excluded_mechanical 4/4, inflated_amount 4/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.071, 'document_agent': 0.083, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0}

## Split stress

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 12 | 4 | 0 |
| human_review | 0 | 20 | 4 |
| fraud_review | 0 | 10 | 6 |

Fraude (positif = revue fraude) : TP=6 FP=4 FN=10 TN=36. Score moyen : {'autre': 0.066, 'fraud_review attendu': 0.188}

Exactitude par scenario : area_mismatch 2/4, clean_covered 0/4, corrupted_estimate 4/4, estimate_before_incident 0/4, excluded_mechanical 4/4, inflated_amount 0/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 0/4, uncovered_type 4/4, unknown_policy 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.071, 'document_agent': 0.083, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0}

Erreurs :

- `CLM-STRESS-001` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4703.34)
- `CLM-STRESS-003` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4285.0)
- `CLM-STRESS-004` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2308.0)
- `CLM-STRESS-005` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH` ; montant extrait None (vrai 1036.0)
- `CLM-STRESS-006` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1491)
- `CLM-STRESS-007` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 5594.0)
- `CLM-STRESS-010` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4775.14)
- `CLM-STRESS-011` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 4590.0)
- `CLM-STRESS-012` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4892.0)
- `CLM-STRESS-013` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1472.0)
- `CLM-STRESS-014` (soft_signals) : attendu undetermined/human_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH SEVERITY_MISMATCH RECENT_POLICY` ; montant extrait None (vrai 2597)
- `CLM-STRESS-015` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2223.0)
- `CLM-STRESS-017` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4291.19)
- `CLM-STRESS-018` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1824.0)
- `CLM-STRESS-019` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH` ; montant extrait None (vrai 3366.0)
- `CLM-STRESS-020` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 2873)
- `CLM-STRESS-021` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 623.0)
- `CLM-STRESS-024` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3321.25)
- `CLM-STRESS-025` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 2480.0)
- `CLM-STRESS-026` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3172.0)
- `CLM-STRESS-027` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3396.62)
- `CLM-STRESS-028` (soft_signals) : attendu undetermined/human_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH SEVERITY_MISMATCH RECENT_POLICY` ; montant extrait None (vrai 3577)
- `CLM-STRESS-029` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 968.83)
- `CLM-STRESS-031` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1673.0)
- `CLM-STRESS-032` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5284.62)
- `CLM-STRESS-033` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5901.62)
- `CLM-STRESS-034` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1977)
- `CLM-STRESS-035` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1270.81)
- `CLM-STRESS-038` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1605.4)
- `CLM-STRESS-039` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 3269.08)
- `CLM-STRESS-040` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5740.91)
- `CLM-STRESS-041` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2612.42)
- `CLM-STRESS-042` (soft_signals) : attendu undetermined/human_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH SEVERITY_MISMATCH RECENT_POLICY` ; montant extrait None (vrai 2444)
- `CLM-STRESS-043` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1504.0)
- `CLM-STRESS-045` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5255.0)
- `CLM-STRESS-046` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3636.0)
- `CLM-STRESS-047` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2050.0)
- `CLM-STRESS-048` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1777)
- `CLM-STRESS-049` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1339.21)
- `CLM-STRESS-052` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3367.98)
- `CLM-STRESS-053` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 3862.0)
- `CLM-STRESS-054` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3202.33)
- `CLM-STRESS-055` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3953.0)
- `CLM-STRESS-056` (soft_signals) : attendu undetermined/human_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH SEVERITY_MISMATCH RECENT_POLICY` ; montant extrait None (vrai 3873)
