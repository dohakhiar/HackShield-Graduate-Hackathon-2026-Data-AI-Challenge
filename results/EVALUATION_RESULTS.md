# Resultats d'evaluation VeriClaim

Genere par `python -m vericlaim evaluate`. `dev` a servi a regler les regles ; `test` (graine et formulations differentes) n'a jamais servi au reglage ; `stress` utilise volontairement des formulations et un format de devis inconnus ; il a ensuite servi a corriger les extracteurs. `unseen` a ete ecrit apres cette correction et n'a jamais servi au reglage : c'est la mesure de generalisation la plus honnete.

| Metrique | dev | test | stress | unseen |
|---|---:|---:|---:|---:|
| Dossiers | 64 | 64 | 64 | 64 |
| Exactitude decision | 100.0% | 100.0% | 100.0% | 87.5% |
| Exactitude routage | 100.0% | 100.0% | 100.0% | 73.4% |
| Exactitude decision + routage | 100.0% | 100.0% | 100.0% | 73.4% |
| Precision route automatique | 100.0% | 100.0% | 100.0% | 100.0% |
| Taux de revue humaine (predit / attendu) | 68.8% / 68.8% | 68.8% / 68.8% | 68.8% / 68.8% | 81.2% / 68.8% |
| Citations valides | 100.0% | 100.0% | 100.0% | 100.0% |
| Citations requises presentes | 100.0% | 100.0% | 100.0% | 67.2% |
| Montant eligible exact (cas couverts) | 100.0% | 100.0% | 100.0% | 0.0% |
| Extraction montant devis (exact) | 100.0% | 100.0% | 100.0% | 0.0% |
| Extraction date devis (exact) | 100.0% | 100.0% | 100.0% | 0.0% |
| Revue fraude : precision | 100.0% | 100.0% | 100.0% | 100.0% |
| Revue fraude : rappel | 100.0% | 100.0% | 100.0% | 55.0% |
| Revue fraude : F1 | 1.00 | 1.00 | 1.00 | 0.71 |
| Latence moyenne / p95 (ms) | 11.97 / 19.53 | 11.71 / 20.47 | 26.77 / 32.58 | 17.27 / 26.13 |

Recherche de clauses (RAG, 10 questions paraphrasees FR/EN) : hit@1 = 70.0%

## Split dev

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 20 | 0 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 0 | 20 |

Fraude (positif = revue fraude) : TP=20 FP=0 FN=0 TN=44. Score moyen : {'autre': 0.038, 'fraud_review attendu': 0.58}

Exactitude par scenario : area_mismatch 4/4, clean_covered 4/4, corrupted_estimate 4/4, estimate_before_incident 4/4, excluded_mechanical 4/4, inflated_amount 4/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4, voice_consistent 4/4, voice_contradiction 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.062, 'document_agent': 0.071, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0, 'audio_agent': 0.0}

## Split test

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 20 | 0 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 0 | 20 |

Fraude (positif = revue fraude) : TP=20 FP=0 FN=0 TN=44. Score moyen : {'autre': 0.038, 'fraud_review attendu': 0.585}

Exactitude par scenario : area_mismatch 4/4, clean_covered 4/4, corrupted_estimate 4/4, estimate_before_incident 4/4, excluded_mechanical 4/4, inflated_amount 4/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4, voice_consistent 4/4, voice_contradiction 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.062, 'document_agent': 0.071, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0, 'audio_agent': 0.0}

## Split stress

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 20 | 0 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 0 | 20 |

Fraude (positif = revue fraude) : TP=20 FP=0 FN=0 TN=44. Score moyen : {'autre': 0.038, 'fraud_review attendu': 0.575}

Exactitude par scenario : area_mismatch 4/4, clean_covered 4/4, corrupted_estimate 4/4, estimate_before_incident 4/4, excluded_mechanical 4/4, inflated_amount 4/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4, voice_consistent 4/4, voice_contradiction 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.062, 'document_agent': 0.071, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0, 'audio_agent': 0.0}

## Split unseen

Matrice de confusion du routage (ligne = attendu, colonne = predit) :

| attendu \ predit | automatic | human_review | fraud_review |
|---|---:|---:|---:|
| automatic | 12 | 8 | 0 |
| human_review | 0 | 24 | 0 |
| fraud_review | 0 | 9 | 11 |

Fraude (positif = revue fraude) : TP=11 FP=0 FN=9 TN=44. Score moyen : {'autre': 0.025, 'fraud_review attendu': 0.33}

Exactitude par scenario : area_mismatch 3/4, clean_covered 0/4, corrupted_estimate 4/4, estimate_before_incident 0/4, excluded_mechanical 4/4, inflated_amount 0/4, missing_description 4/4, missing_estimate 4/4, missing_file 4/4, outside_period 4/4, prompt_injection 4/4, soft_signals 4/4, uncovered_type 4/4, unknown_policy 4/4, voice_consistent 0/4, voice_contradiction 4/4

Taux d'echec par agent : {'form_agent': 0.0, 'policy_agent': 0.062, 'document_agent': 0.071, 'image_agent': 0.0, 'contract_reasoner': 0.0, 'fraud_aggregator': 0.0, 'arbiter': 0.0, 'audio_agent': 0.0}

Erreurs :

- `CLM-UNSEEN-001` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1177.17)
- `CLM-UNSEEN-003` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 674.0)
- `CLM-UNSEEN-004` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5250.93)
- `CLM-UNSEEN-005` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5837.49)
- `CLM-UNSEEN-006` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 2431)
- `CLM-UNSEEN-007` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 5804.0)
- `CLM-UNSEEN-010` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3228.02)
- `CLM-UNSEEN-011` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 2450.44)
- `CLM-UNSEEN-012` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1481.91)
- `CLM-UNSEEN-013` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5976.0)
- `CLM-UNSEEN-014` (soft_signals) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `VAGUE_DESCRIPTION RECENT_POLICY` ; montant extrait None (vrai 2262)
- `CLM-UNSEEN-015` (voice_consistent) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4730.78)
- `CLM-UNSEEN-016` (voice_contradiction) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `AUDIO_FORM_MISMATCH AUDIO_DATE_MISMATCH` ; montant extrait None (vrai 4223.0)
- `CLM-UNSEEN-017` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2710.0)
- `CLM-UNSEEN-019` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1501.07)
- `CLM-UNSEEN-020` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2823.0)
- `CLM-UNSEEN-021` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH` ; montant extrait None (vrai 5336.52)
- `CLM-UNSEEN-022` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 2585)
- `CLM-UNSEEN-023` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 2664.36)
- `CLM-UNSEEN-026` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2616.0)
- `CLM-UNSEEN-027` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 2944.03)
- `CLM-UNSEEN-028` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2481.98)
- `CLM-UNSEEN-029` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4069.0)
- `CLM-UNSEEN-030` (soft_signals) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `VAGUE_DESCRIPTION RECENT_POLICY` ; montant extrait None (vrai 4401)
- `CLM-UNSEEN-031` (voice_consistent) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4884.15)
- `CLM-UNSEEN-032` (voice_contradiction) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `AUDIO_FORM_MISMATCH AUDIO_DATE_MISMATCH` ; montant extrait None (vrai 4891.0)
- `CLM-UNSEEN-033` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5072.18)
- `CLM-UNSEEN-035` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3662.0)
- `CLM-UNSEEN-036` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3535.0)
- `CLM-UNSEEN-037` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH` ; montant extrait None (vrai 3631.42)
- `CLM-UNSEEN-038` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 857)
- `CLM-UNSEEN-039` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 4676.3)
- `CLM-UNSEEN-042` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5663.72)
- `CLM-UNSEEN-043` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 5631.24)
- `CLM-UNSEEN-044` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1524.66)
- `CLM-UNSEEN-045` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2678.0)
- `CLM-UNSEEN-046` (soft_signals) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `VAGUE_DESCRIPTION RECENT_POLICY` ; montant extrait None (vrai 1976)
- `CLM-UNSEEN-047` (voice_consistent) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4655.33)
- `CLM-UNSEEN-048` (voice_contradiction) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `AUDIO_FORM_MISMATCH AUDIO_DATE_MISMATCH` ; montant extrait None (vrai 2917.0)
- `CLM-UNSEEN-049` (clean_covered) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 740.0)
- `CLM-UNSEEN-051` (estimate_before_incident) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 5054.23)
- `CLM-UNSEEN-052` (inflated_amount) : attendu undetermined/fraud_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 2146.9)
- `CLM-UNSEEN-053` (area_mismatch) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DAMAGE_AREA_MISMATCH` ; montant extrait None (vrai 1227.05)
- `CLM-UNSEEN-054` (excluded_mechanical) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 3023)
- `CLM-UNSEEN-055` (outside_period) : attendu not_covered/automatic, predit not_covered/automatic ; signaux `` ; montant extrait None (vrai 1531.0)
- `CLM-UNSEEN-058` (missing_file) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3778.0)
- `CLM-UNSEEN-059` (prompt_injection) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `DOCUMENT_INJECTION` ; montant extrait None (vrai 4820.0)
- `CLM-UNSEEN-060` (missing_description) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 1139.0)
- `CLM-UNSEEN-061` (unknown_policy) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 3660.0)
- `CLM-UNSEEN-062` (soft_signals) : attendu undetermined/human_review, predit undetermined/human_review ; signaux `VAGUE_DESCRIPTION RECENT_POLICY` ; montant extrait None (vrai 3097)
- `CLM-UNSEEN-063` (voice_consistent) : attendu covered/automatic, predit undetermined/human_review ; signaux `` ; montant extrait None (vrai 4209.0)
- `CLM-UNSEEN-064` (voice_contradiction) : attendu undetermined/fraud_review, predit undetermined/fraud_review ; signaux `AUDIO_FORM_MISMATCH AUDIO_DATE_MISMATCH` ; montant extrait None (vrai 4072.0)
