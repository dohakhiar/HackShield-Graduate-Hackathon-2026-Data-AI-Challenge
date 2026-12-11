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

Evaluation sur 4 jeux generes (64 dossiers chacun, 16 scenarios dont 2 avec declaration orale) - detail dans
[results/EVALUATION_RESULTS.md](results/EVALUATION_RESULTS.md) :

| Metrique | dev | test | stress | unseen |
|---|---:|---:|---:|---:|
| Exactitude decision + routage | 100 % | 100 % | 100 % (67,9 % avant correction) | 73,4 % |
| Precision de la route automatique | 100 % | 100 % | 100 % | **100 %** |
| Citations valides | 100 % | 100 % | 100 % | 100 % |
| Revue fraude : precision / rappel | 100 / 100 % | 100 / 100 % | 100 / 100 % | 100 / 55 % |
| Latence p95 (PC portable) | < 35 ms | < 35 ms | < 35 ms | < 35 ms |

- `dev` a servi au reglage ; `test` utilise d'autres formulations et un autre format de devis.
- `stress` (format anglo-saxon, vocabulaire inconnu) a d'abord donne 67,9 %, puis a servi a corriger les extracteurs.
- `unseen` a ete ecrit **apres** cette correction et n'a jamais servi au reglage : c'est la mesure de generalisation
  la plus honnete. Ses erreurs viennent toutes de l'extraction du devis (titre "ESTIMATION", date `16.06.2026`,
  zones abregees `AVG`). Le systeme **echoue en securite** : aucun dossier n'est accepte ou refuse a tort,
  les cas douteux partent en revue humaine.

## Modalites prises en charge

| Modalite | Formats | Traitement (100 % local, sans cle API) |
|---|---|---|
| Formulaire | JSON (format `claims.json` ou `sample-claim`) | champs, zones, gravite et termes vagues ; type classifie si absent |
| Police / contrat | `policies.json`, contrat `.md` | garanties, periode, franchise ; clauses par BM25 |
| Devis / documents | `.txt`, `.pdf`, `.md` | montant, date, zones, reference (FR/EN, plusieurs formats) ; detection d'injection |
| Images du kit | `.svg` | analyse geometrique : regions de dommage, surface relative, zone |
| Photos reelles | `.jpg`, `.png`, `.webp`, `.bmp` | controle de nettete, puis modele vision local Ollama (`qwen2.5vl:3b`) en sortie JSON stricte, ou YOLO entraine sur VehiDE |
| Declaration orale | `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, `.webm`, ou `*.transcript.txt` | transcription Whisper locale (`faster-whisper`), puis comparaison avec le formulaire et les photos |

Activer les modeles locaux (optionnel) :

```powershell
ollama pull qwen2.5vl:3b        # photos reelles
pip install faster-whisper      # declarations orales
```

Sans ces modeles, la piece concernee est signalee (`extraction_failed`) et le dossier part en revue humaine.
Exemples : `python -m vericlaim run samples/voice-contradiction/claim.json` (voir [samples/README.md](samples/README.md)).

## Guide d'installation et d'execution pas a pas

### Prerequis
- **Python 3.10 ou plus recent** (`python --version`) et **Git** (`git --version`).
- Optionnel : [Ollama](https://ollama.com) pour les photos reelles et l'explication par LLM.

### 1. Recuperer le projet
```powershell
git clone https://github.com/dohakhiar/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge.git
cd HackShield-Graduate-Hackathon-2026-Data-AI-Challenge
git checkout BRANCH_Data-Defenders
```

### 2. Creer l'environnement Python
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass   # PowerShell uniquement
.venv\Scripts\Activate.ps1                                  # cmd : .venv\Scripts\activate.bat
pip install -r requirements.txt
```
macOS / Linux : `source .venv/bin/activate`. La ligne du terminal doit commencer par `(.venv)`.

### 3. Verifier que tout fonctionne
```powershell
python -m pytest -q            # attendu : 43 passed
python -m vericlaim run-all    # attendu : 4/4 cas officiels conformes
```
Les decisions des 4 cas sont ecrites dans `results/official/` et resumees dans `results/official-summary.json`.

### 4. Lancer l'interface web
Double-cliquer sur `start_demo.bat` (Windows), ou :
```powershell
streamlit run app/streamlit_app.py
```
Le navigateur s'ouvre sur http://localhost:8501. Si le port est occupe : `streamlit run app/streamlit_app.py --server.port 8502`.

### 5. Traiter un dossier en ligne de commande
```powershell
python -m vericlaim run CLM-SYN-003 --full      # decision + EvidenceStore + agents
python -m vericlaim run CLM-SYN-001 --letter    # decision + projet de lettre
python -m vericlaim run samples/voice-contradiction/claim.json
```

### 6. Relancer l'evaluation complete
```powershell
python eval/generate_cases.py      # regenere les 4 jeux (dev, test, stress, unseen)
python -m vericlaim evaluate       # metriques -> results/EVALUATION_RESULTS.md
```

### 7. Activer les modeles locaux (optionnel, sans cle API)
```powershell
ollama pull qwen2.5vl:3b           # analyse des photos reelles
pip install faster-whisper         # transcription des declarations orales
ollama pull qwen2.5:7b-instruct    # explication redigee par LLM
$env:VERICLAIM_LLM = "ollama"      # ou "litellm" (pip install litellm ; LLM_MODEL=ollama/qwen2.5:7b-instruct)
python -m vericlaim run CLM-SYN-001
```
Sans ces modeles, le projet fonctionne entierement : la piece concernee part simplement en revue humaine.

### Depannage
| Probleme | Solution |
|---|---|
| `Activate.ps1` bloque | lancer d'abord `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `python` introuvable | utiliser `py` a la place de `python`, ou reinstaller Python en cochant "Add to PATH" |
| `ModuleNotFoundError` | verifier que `(.venv)` est actif, puis `pip install -r requirements.txt` |
| La page web ne s'ouvre pas | ouvrir http://localhost:8501 manuellement |

## Utilisation

| Onglet | Usage |
|---|---|
| Traiter un dossier | les 4 cas officiels, avec un menu **Simuler un probleme** (devis supprime, date modifiee, fichier illisible, injection, police inconnue) |
| Nouveau dossier | formulaire de saisie + depot de photos, devis et audio, ou enregistrement au micro |
| File de revue | dossiers transmis a un gestionnaire ; accepter / refuser / demander des pieces (journalise) |
| Evaluation | metriques des 4 jeux, matrices de confusion, liste des erreurs |
| Architecture | schema de la chaine de traitement |

**Ligne de commande** :

```powershell
python -m vericlaim run CLM-SYN-001                 # un dossier synthetique -> decision JSON
python -m vericlaim run CLM-SYN-003 --full          # + EvidenceStore, agents, temps, clauses
python -m vericlaim run CLM-SYN-001 --letter        # + projet de lettre
python -m vericlaim run data/sample-claim/claim.json
python -m vericlaim run-all                         # 4 cas officiels -> results/official/
python -m vericlaim evaluate                        # dev, test, stress, unseen -> results/
python -m pytest -q                                 # tests automatises
```

Explication redigee par un LLM local (optionnel) : installer [Ollama](https://ollama.com), `ollama pull qwen2.5:7b-instruct`,
puis ajouter `--llm` (ou `VERICLAIM_LLM=ollama`). Sans LLM, une explication deterministe est produite.

Via **LiteLLM** (n'importe quel fournisseur, meme code) : `pip install litellm`, puis `VERICLAIM_LLM=litellm` et
`LLM_MODEL=ollama/qwen2.5:7b-instruct` (local) ou un modele heberge avec sa cle dans `.env`. Quel que soit le
fournisseur, l'explication est validee (citations existantes) et la decision ne depend jamais du LLM.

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
   |-- Agent image        -> vue, zone endommagee, gravite (SVG vectoriel | vision Ollama | YOLO VehiDE)
   '-- Agent audio        -> transcription Whisper locale, zones, dates, termes vagues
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
| `vericlaim/agents/` | Specialistes formulaire, police, document, image, audio |
| `vericlaim/contract.py` | Decoupage du contrat par clause + recherche BM25 (FR/EN) |
| `vericlaim/fraud.py` | Signaux de fraude, score, bloc `consistency` |
| `vericlaim/arbiter.py` | Decision deterministe et ordonnee |
| `vericlaim/citations.py` | Validateur : toute reference doit exister dans le store |
| `vericlaim/llm.py` | Redaction optionnelle via Ollama ou LiteLLM, sortie validee |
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
| `DOCUMENT_INJECTION` instructions cachees dans un document ou a l'oral | 0,5 | oui | document / audio |
| `AUDIO_FORM_MISMATCH` zone citee a l'oral != formulaire | 0,5 | oui | audio + description |
| `AUDIO_PHOTO_MISMATCH` zone citee a l'oral != photos | 0,5 | oui | audio + image |
| `AUDIO_DATE_MISMATCH` date citee a l'oral != date declaree | 0,55 | oui | audio + date |
| `VAGUE_AUDIO_STATEMENT` declaration orale vague | 0,1 | non | audio |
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

| Jeu | Graine | Role |
|---|---:|---|
| dev | 7 | reglage des regles |
| test | 2026 | formulations FR/EN et devis differents (`Total TTC : 2 340,50 EUR`, `jj/mm/aaaa`) |
| stress | 99 | devis anglo-saxon (`Amount due: EUR 2,340.50`, `Issued on Nov 18, 2026`) ; utilise ensuite pour corriger |
| unseen | 31337 | ecrit apres la correction, jamais utilise pour regler (`TOTAL A PAYER 1.177,17 EUR`, `16.06.2026`) |

16 scenarios x 4 par jeu : dossier propre, devis manquant, devis anterieur, montant gonfle, zone incoherente, panne exclue,
hors periode, garantie absente, devis corrompu, fichier introuvable, injection de prompt, description vide, police inconnue,
signaux faibles, declaration orale coherente, declaration orale contradictoire. Les labels sont fixes **par construction** a partir du contrat, jamais en executant le pipeline.

Limite importante : les labels decoulent des memes clauses que les regles ; 100 % sur `dev`/`test` mesure la
conformite de l'implementation au contrat, pas une performance de detection de fraude reelle.

## Limites

- Extraction par regles : un format jamais vu peut ne pas etre lu (jeu `unseen` : titre "ESTIMATION",
  date `16.06.2026`, abreviations `AVG`). Le dossier part alors en revue humaine ; aucune decision automatique fausse.
- Les zones du vehicule sont reconnues par mots-cles FR/EN ; une formulation inhabituelle peut masquer une incoherence.
- Images du kit : dessins vectoriels ; la vue vient des metadonnees du fichier. Photos reelles : le modele vision
  Ollama est utilise sans entrainement (zero-shot) et sa confiance est plafonnee a 0,75 ; il n'a pas ete evalue sur
  VehiDE faute de temps (prevu : mAP du detecteur YOLO sur le split de validation).
- Audio : la transcription Whisper n'a pas ete mesuree (WER) ; les jeux d'evaluation utilisent des transcriptions.
- RAG : 70 % de hit@1 sur 10 questions paraphrasees ; les questions du pipeline retrouvent la bonne clause.
- Poids des signaux fixes a la main : aucun jeu etiquete de fraude reelle n'a ete utilise.

## Pistes d'amelioration

1. Extraction de secours par LLM local (sortie JSON validee) quand les regles ne trouvent pas montant ou date.
2. Detecteur de dommages YOLO entraine sur VehiDE, evalue par mAP sur son split de validation.
3. Recherche hybride (BM25 + embeddings) et re-classement pour les contrats longs avec avenants.
4. Calibrage des poids de fraude sur un jeu etiquete (gradient boosting + explications SHAP).

## Cout et latence

Sans LLM : 2 a 30 ms par dossier selon la machine, 0 EUR (tout est local). Avec Ollama (Qwen2.5 7B, local) : quelques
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
| Jeux dev/test/stress/unseen | `eval/generate_cases.py` | synthetique, genere |
| VehiDE (vision) | [Kaggle](https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection) | Apache 2.0 (non commite) |

## Modifications apportees au kit

Ajout de `vericlaim/`, `eval/`, `tests/`, `app/`, `results/`, `samples/`, `docs/`, `requirements.txt`, `start_demo.bat` ; README d'origine renomme en
`KIT_README.md` ; `.gitignore` et `.env.example` completes. Les fichiers de donnees et contrats du kit sont inchanges.
