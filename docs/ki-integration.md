# KI-Integration

## Anbieter auswählen

`backend/app/core/ai_config.py` liest die Werte aus der Umgebung. `endpoint()` prüft URL, Schlüssel und gegebenenfalls Modell für die jeweilige Aufrufart. Unterstützte Anbieterkennungen sind `openrouter` und `openai`.

| Aufgabe | Anbieterwahl | Modell | URL-Beispiel als Variablenname |
| --- | --- | --- | --- |
| Chat und Umwandlung | `AI_PROVIDER` | `AI_MODEL` | `AI_OPENROUTER_CHAT_URL` |
| Bilder | `AI_IMAGE_PROVIDER` | `AI_IMAGE_MODEL` | `AI_OPENAI_IMAGE_URL` |
| Embeddings | `AI_EMBEDDING_PROVIDER` | `EMBEDDING_MODEL` | `AI_OPENROUTER_EMBEDDING_URL` |
| Generationsdetails | Anbieter des Aufrufs | keines | `AI_OPENROUTER_GENERATION_URL` |

Der Variablenname folgt `AI_<ANBIETER>_<AUFRUFART>_URL`. Den vollständigen Endpunkt des gewählten Anbieters eintragen. Bilder übernehmen ohne eigene Auswahl den allgemeinen Anbieter. Embeddings fallen unabhängig davon auf OpenRouter zurück. Für OpenAI heißt der Schlüssel `OPENAI_API_KEY`.

Beispiel für die lokale `.env` zusätzlich zu den [Grundwerten](installation.md). Die Platzhalter durch eigene Werte ersetzen.

```dotenv
AI_PROVIDER=openrouter
OPEN_ROUTER_API_KEY=<persönlicher Schlüssel>
AI_MODEL=<Chatmodell>
AI_OPENROUTER_CHAT_URL=<vollständige Chat-URL>
AI_EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL=<Embeddingmodell>
AI_OPENROUTER_EMBEDDING_URL=<vollständige Embedding-URL>
```

## Konversation und Umwandlung

Die Rolle, die Systemnachrichten und die Sampling-Einstellungen beeinflussen die Antwort. Für Chat, Zusammenfassung und Umwandlung können unterschiedliche Vorgaben gelten. `backend/create_tables.py` legt die anfänglichen Systemnachrichten an. Bei bestehenden Installationen auch die im Adminbereich gespeicherten Texte prüfen.

Beim Umwandeln dient die Zusammenfassung als Eingabe für den strukturierten Entwurf. `recipe_conversion.py` verwendet JSON-Schema-Validierung und bindet Bierstilkatalog und Kochzeitlogik ein. Ein formal gültiger Entwurf kann fachliche Fehler enthalten. Vor der Übernahme insbesondere Einheiten, Zugaben und Rastzeiten prüfen.

## Suche und Werkzeuge

Die semantische Suche ergänzt den Prompt um ähnliche Inhalte. Werkzeuge beantworten gezielte Fragen anhand von Fachdaten. Im Chat lassen sich die Suche und einzelne Werkzeuge steuern.

| Einstellung | Vorgabe | Inhalt |
| --- | --- | --- |
| `QDRANT_URL` | `http://localhost:6333` | Vektordatenbank |
| `RAG_COLLECTION` | `recipe_versions` | Rezeptversionen |
| `HARDWARE_RAG_COLLECTION` | `hardware_assets` | Anlagen, Profile, Komponenten und auslesbarer PDF-Text |

Gescannte PDFs ohne Textschicht erfordern eine separate Texterkennung. Nach einem Modellwechsel neue Collections verwenden und die Daten erneut indexieren, wenn die Vektoren inkompatibel sind.

Im Rezeptchat sind nur die freigegebenen Rezepttreffer und deren Details als Werkzeuge verfügbar. Der Hardwareindex bleibt separat über die administrative Testsuche erreichbar. Das Brauwasserwerkzeug gehört zur Anlagenprüfung und berücksichtigt Anlagen mit bekannter und ausreichender Wassergrenze. Auch eine 2.000-l-Anlage kann für 80 l als Treffer erscheinen. Eine Mindestfüllmenge lässt sich aus dieser Obergrenze nicht ableiten.

## Daten und Kosten

Schon die Indexierung kann Inhalte an den Embedding-Anbieter übertragen und Kosten erzeugen. Vor dem Import vertraulicher Unterlagen klären, welche Daten extern verarbeitet werden dürfen. Für Vorführungen eigene Beispieldaten verwenden.

`AI_USD_TO_EUR` setzt einen optionalen Umrechnungskurs. Für die optionale Langfuse-Anbindung prüft die Anwendung `LANGFUSE_PUBLIC_KEY` und `LANGFUSE_SECRET_KEY`. Vor Weitergabe von Traces und Protokollen enthaltene Eingaben prüfen.
