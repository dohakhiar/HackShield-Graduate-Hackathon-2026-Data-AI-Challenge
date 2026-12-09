# VeriClaim - equipe Data Defenders

Prototype de tri de sinistres automobile **explicable et tracable** (HackShield Graduate Hackathon 2026, track Data & AI).
Le systeme recoit un dossier (formulaire + photos + devis), ecrit des preuves structurees dans un **EvidenceStore**,
retrouve les clauses du contrat, calcule un **score de risque de fraude explicable** et decide :
**couvert**, **non couvert**, ou **revue humaine / revue fraude**. Chaque decision cite des preuves verifiees.

| Equipe | Membres |
|---|---|
| Data Defenders | Doha Khiar, Nadya El Abbassi |

> Toutes les donnees sont synthetiques ; l'assureur est fictif. Aucune cle API ni donnee personnelle n'est commitee.
> Le README d'origine du kit est conserve dans [KIT_README.md](KIT_README.md).

## Resultats en bref

| Cas officiel | Attendu | Obtenu |
|---|---|---|
| CLM-SYN-001 | couvert, automatique, risque faible, C-01 + C-05 | couvert, **1 550 EUR** (1 850 - franchise 300), score 0.00, C-01 + C-05 |
| CLM-SYN-002 | revue humaine, C-03 | revue humaine (devis absent), risque `unknown`, C-03 |
| CLM-SYN-003 | revue fraude, contradictions, C-01 + C-04 | revue fraude, score 0.88, 4 signaux cites, C-01 + C-04, sans accusation |
| CLM-SYN-004 | non couvert, C-02 | non couvert (panne mecanique exclue), C-02 |

Evaluation sur 3 jeux generes (56 dossiers chacun, 14 scenarios) - detail dans [results/EVALUATION_RESULTS.md](results/EVALUATION_RESULTS.md) :

| Metrique | dev | test (cache) | stress |
|---|---:|---:|---:|
| Exactitude decision + routage | 100 % | 100 % | 67,9 % |
| Precision de la route automatique | 100 % | 100 % | **100 %** |
| Citations valides | 100 % | 100 % | 100 % |
| Revue fraude : precision / rappel | 100 / 100 % | 100 / 100 % | 60 / 37,5 % |
| Latence moyenne | ~3 ms | ~2 ms | ~2 ms |

Le jeu `stress` utilise expres un format de devis et des formulations inconnus : l'extraction echoue, mais le systeme
**echoue en securite** (revue humaine) et ne prend jamais de decision automatique fausse. Voir [Limites](#limites).

## Installation (Windows)

Python 3.10 ou plus recent.

```powershell
git clone https://github.com/dohakhiar/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git
cd HackShield-Graduate-Hackathon-2026-Data-AI-Challenge
git checkout BRANCH_Data-Defenders
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

(macOS / Linux : `source .venv/bin/activate`.)

## Utilisation

```powershell
python -m vericlaim run CLM-SYN-001                 # un dossier synthetique -> decision JSON
python -m vericlaim run CLM-SYN-003 --full          # + EvidenceStore, agents, temps, clauses
python -m vericlaim run CLM-SYN-001 --letter        # + projet de lettre
python -m vericlaim run data/sample-claim/claim.json
python -m vericlaim run-all                         # 4 cas officiels -> results/official/
python -m vericlaim evaluate                        # dev + test + stress -> results/
python -m pytest -q                                 # 22 tests automatises
streamlit run app/streamlit_app.py                  # demo + portail de revue + tableau d'evaluation
```

Explication redigee par un LLM local (optionnel) : installer [Ollama](https://ollama.com), `ollama pull qwen2.5:7b-instruct`,
puis ajouter `--llm` (ou `VERICLAIM_LLM=ollama`). Sans LLM, une explication deterministe est produite.

## Architecture

```text
Dossier (formulaire JSON + photos + devis)
   |
   v
Validation d'entree (loader.py) --- problemes -> etats invalid_input / low_quality
   |
   v
Orchestrateur deterministe (pipeline.py, code Python, pas un LLM) - agents en parallele
   |-- Agent formulaire   -> date, type (classifie si absent), description, montant, inventaire des pieces
   |-- Agent police       -> garanties, periode de validite, franchise
   |-- Agent document     -> montant, date, zones du devis (.txt/.pdf) + detection d'injection
   '-- Agent image        -> vue, zone endommagee, gravite (SVG vectoriel | YOLO VehiDE pour les photos)
   |
   v
EvidenceStore (schema officiel contracts/evidence-store.schema.json, valide a chaque execution)
   |
   |-- Raisonneur contrat (RAG BM25 par clause)  -> clauses ecrites dans le store (ev-contract-c-0x)
   '-- Auditeur de coherence + agregateur fraude -> signaux cites, score 0-1
   |
   v
Arbitre aveugle (arbiter.py) : ne recoit QUE le store, les signaux et les clauses
   |
   v
Validateur de citations -> rejet + 1 regeneration -> sinon citation_invalid + revue humaine
   |
   v
Decision JSON + explication (template ou LLM valide) + projet de lettre
```

| Module | Role |
|---|---|
| `vericlaim/schemas.py` | Modeles Pydantic : Evidence, EvidenceStore, FraudSignal, Decision, etats d'erreur |
| `vericlaim/loader.py` | Lecture des 2 formats de dossier, normalisation, validation d'entree |
| `vericlaim/agents/` | Specialistes formulaire, police, document, image |
| `vericlaim/contract.py` | Decoupage du contrat par clause + recherche BM25 (FR/EN) |
| `vericlaim/fraud.py` | Signaux de fraude, score, bloc `consistency` |
| `vericlaim/arbiter.py` | Decision deterministe et ordonnee |
| `vericlaim/citations.py` | Validateur : toute reference doit exister dans le store |
| `vericlaim/llm.py` | Redaction optionnelle via Ollama, sortie validee |
| `eval/` | Generateur de perturbations et banc d'evaluation |
| `app/streamlit_app.py` | Demo, file de revue humaine, tableau d'evaluation |

### Ordre de decision de l'arbitre

1. Dossier inexploitable (police inconnue, date absente...) -> **revue humaine** (`invalid_input`).
2. Type de sinistre non garanti par la police -> **non couvert** (clause d'exclusion retrouvee, ex. C-02).
3. Sinistre hors periode de validite -> **non couvert** (C-01).
4. Contradiction materielle ou score >= 0,5 -> **revue fraude** (C-01 + C-04), jamais une accusation.
5. Piece manquante ou inexploitable -> **revue humaine** (C-03), jamais une conclusion de fraude.
6. Score entre 0,3 et 0,5 -> **revue humaine**.
7. Sinon -> **couvert**, montant = min(devis, declare) - franchise (C-01 + C-05).

### Signaux de fraude

Score = OU bruite des poids : `1 - prod(1 - w)`. Un signal *materiel* suffit a declencher la revue fraude (clause C-04).

| Signal | Poids | Materiel | Preuves citees |
|---|---:|:---:|---|
| `ESTIMATE_BEFORE_INCIDENT` devis date avant le sinistre | 0,55 | oui | date formulaire + date devis |
| `AMOUNT_MISMATCH` montant declare >= 2x le devis (>= 4x : 0,6) | 0,5 | oui | montant declare + montant devis |
| `DAMAGE_AREA_MISMATCH` zone declaree != zone visible sur photo | 0,5 | oui | description + image |
| `ESTIMATE_ZONE_MISMATCH` zones du devis != photos | 0,5 | oui | devis + image |
| `DOCUMENT_INJECTION` instructions cachees dans un document | 0,5 | oui | document |
| `DECLARED_DAMAGE_NOT_VISIBLE` photo de la zone declaree sans dommage | 0,35 | non | description + image |
| `SEVERITY_MISMATCH` gravite declaree != observee | 0,2 | non | description + image |
| `VAGUE_DESCRIPTION` ("alleged", "overnight"...) | 0,15 | non | description |
| `RECENT_POLICY` sinistre < 30 jours apres le debut de la police | 0,15 | non | date + periode |

Pour un sinistre **non couvert**, aucun paiement n'est possible : le score (risque de paiement injustifie) vaut 0 et les
signaux observes sont conserves a titre d'information (cas CLM-SYN-004, dont le devis est anterieur au sinistre).

## Tracabilite

- L'arbitre ne recoit jamais de fichier : `tests/test_blind_arbiter.py` le fait tourner avec `open()` et la lecture de fichiers desactives.
- Les clauses du contrat entrent dans le store (`ev-contract-c-01`...) : citer une clause non retrouvee est refuse.
- Toute citation inexistante (`ev-...` ou `C-xx`), dans la decision, l'explication ou un signal, fait rejeter la sortie ;
  elle est regeneree une fois, puis le dossier part en revue humaine avec l'etat `citation_invalid` (`tests/test_citations.py`).
- L'EvidenceStore est valide contre le schema JSON officiel a chaque execution (`schema_errors` dans la sortie `--full`).

Etats d'erreur geres : `invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`.
Chaque agent est isole : une panne devient un etat, et la chaine va toujours jusqu'a la decision.

## Evaluation

- **dev** (graine 7) : formulations et format de devis utilises pendant le developpement.
- **test** (graine 2026) : formulations FR/EN et format de devis differents (`Total TTC : 2 340,50 EUR`, dates `jj/mm/aaaa`), jamais utilise pour regler les regles.
- **stress** (graine 99) : format de devis anglo-saxon (`Amount due: EUR 2,340.50`, `Issued on Nov 18, 2026`) et vocabulaire inconnu, pour mesurer les limites.

14 scenarios x 4 par jeu : dossier propre, devis manquant, devis anterieur, montant gonfle, zone incoherente, panne exclue,
hors periode, garantie absente, devis corrompu, fichier introuvable, injection de prompt, description vide, police inconnue,
signaux faibles. Les labels sont fixes **par construction** a partir du contrat, jamais en executant le pipeline.

Limite importante : sur `dev` et `test`, les labels decoulent des memes clauses que les regles ; 100 % y mesure la
conformite de l'implementation au contrat, pas une performance de detection de fraude reelle.

## Limites

- Extraction par expressions regulieres : un format de devis inconnu n'est pas lu (jeu `stress`). Le dossier part alors en revue humaine.
- Mots-cles de zones : "when I came **back**" est lu comme "arriere" et cree un faux positif (`CLM-STRESS-014`).
- Images du kit : ce sont des dessins vectoriels ; la vue (avant / arriere / cote) vient des metadonnees du fichier.
  Les vraies photos demandent le modele YOLO entraine sur VehiDE ; sans lui, une photo part en revue humaine (`extraction_failed`).
- RAG : 70 % de hit@1 sur 10 questions paraphrasees (les questions du pipeline, elles, retrouvent la bonne clause).
- Les poids des signaux sont fixes a la main, pas appris : aucun jeu etiquete de fraude reelle n'a ete utilise.

## Cout et latence

Sans LLM : ~2-3 ms par dossier sur un portable, 0 EUR (tout est local). Avec Ollama (Qwen2.5 7B, local) : quelques
secondes par dossier, 0 EUR d'API ; les jetons sont comptes dans `llm_usage`.

## Questions de soutenance

- **Deterministe ou probabiliste ?** Orchestration, validation, regles de couverture, calcul du montant, signaux et
  decision sont deterministes. Seules la redaction (LLM optionnel) et la detection sur vraies photos (YOLO) sont probabilistes.
- **Comment l'arbitre est-il aveugle ?** Sa signature ne recoit que le store ; un test le fait tourner sans acces aux fichiers.
- **Comment detecter une citation inventee ?** `citations.py` compare chaque reference aux identifiants du store.
- **Quels cas vont obligatoirement a un humain ?** Piece manquante ou illisible, police inconnue, type non reconnu,
  contradiction materielle (revue fraude), signaux faibles cumules, citation invalide.
- **Qu'est-ce qui n'est pas mesure ?** La performance sur de vraies photos tant que YOLO/VehiDE n'est pas branche,
  et la fraude reelle (pas de labels reels).

## Donnees et licences

| Donnee | Source | Licence |
|---|---|---|
| Cas, polices, contrat, sample-claim | Kit HackShield | synthetique, fourni |
| Jeux dev/test/stress | `eval/generate_cases.py` | synthetique, genere |
| VehiDE (vision) | [Kaggle](https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection) | Apache 2.0 (non commite) |

## Modifications apportees au kit

Ajout de `vericlaim/`, `eval/`, `tests/`, `app/`, `results/`, `requirements.txt` ; README d'origine renomme en
`KIT_README.md` ; `.gitignore` et `.env.example` completes. Les fichiers de donnees et contrats du kit sont inchanges.
