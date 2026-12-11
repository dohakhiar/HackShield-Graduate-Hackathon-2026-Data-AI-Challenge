# Dossiers d'exemple supplementaires

| Dossier | Contenu | Resultat attendu |
|---|---|---|
| `voice-consistent/` | formulaire + photo + devis + declaration orale coherente | couvert, 1 550 EUR |
| `voice-contradiction/` | la declaration orale cite un choc arriere et une autre date | revue fraude |

Les declarations sont fournies deja transcrites (`*.transcript.txt`) pour etre reproductibles.
Un vrai fichier audio (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, `.webm`) est transcrit localement par Whisper
(`pip install faster-whisper`) : il suffit de l'ajouter aux pieces jointes ou de le deposer dans l'interface.

    python -m vericlaim run samples/voice-consistent/claim.json
    python -m vericlaim run samples/voice-contradiction/claim.json
