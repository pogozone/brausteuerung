# Lokale Installation

Die Befehle gelten ab dem Projektstamm. Für die erste Erkundung eine eigene Testdatenbank verwenden. Vor einem Start gegen eine bestehende Datenbank eine Sicherung anlegen. Die App-Factory und die Tabelleneinrichtung können Schemaänderungen ausführen.

## 1. Python-Umgebung einrichten

Die gemeinsame `pyproject.toml` im Projektstamm definiert Python ab 3.12 und alle direkten Paketabhängigkeiten. Die folgenden Beispiele nutzen Python 3.12. Bei einer anderen installierten Version ab 3.12 den Aufruf entsprechend ändern. Für ein bestehendes Projekt eine separate virtuelle Umgebung verwenden, wenn weitere Anwendungen dieselben Pakete nutzen.

### Mit pip

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements.txt
python -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

**Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
python -m pip check
test -e .env || cp .env.example .env
```

Für Tests einschließlich Laufzeitpaketen `requirements-dev.txt` verwenden. Für eine vorhandene MySQL-Datenbank mit dem Treiber `mysql+pymysql` enthält `requirements-mysql.txt` zusätzlich PyMySQL mit RSA-Unterstützung. Bei anderen Datenbanktreibern den bestehenden Treiber beibehalten. Die Beispiele verwenden SQLite.

### Alternativ mit uv

`uv sync --locked --no-dev` erstellt die Laufzeitumgebung. Für die Entwicklung `uv sync --locked` verwenden, bei Bedarf ergänzt um `--extra mysql`. Der Abgleich kann zusätzliche Pakete in der Projektumgebung entfernen. Nur eine projektspezifische Umgebung verwenden. Dann die Umgebung aktivieren und die Konfiguration wie oben kopieren. Für die Pflege der Lockdatei siehe [Entwicklung](entwicklung.md).

## 2. Oberfläche und API ohne externe Dienste

Für eine neue Installation im Projektstamm die Datei `.env` anlegen. Bei einer vorhandenen Konfiguration die Werte gezielt ergänzen. Das Beispiel nutzt einen relativen SQLite-Pfad im Flask-Instance-Verzeichnis des Backends.

```dotenv
SQLALCHEMY_DATABASE_URI=sqlite:///brausteuerung-demo.sqlite3
BACKEND_API_URL=http://127.0.0.1:5001/api/v1
```

**Schnellstart** mit `python start_app.py --local`. Dieser Modus richtet Tabellen ein und startet beide Flask-Prozesse ohne Docker und Indexer. Strg+C beendet beide Prozesse. Bereits konfigurierte externe Anbieter bleiben bei manuellen KI-Anfragen erreichbar. Für einen rein lokalen Rundgang die unveränderte Beispielkonfiguration verwenden.

**Manueller Start** als Alternative für die Fehlersuche. Im ersten Terminal die Tabellen anlegen und das Backend starten.

```sh
python -m backend.create_tables
python -m flask --app backend.app:create_app run --no-reload --port 5001
```

Im zweiten Terminal die Umgebung aktivieren und das Frontend starten.

```sh
python -m flask --app frontend.app:create_app run --no-reload --port 5000
```

[Backend](http://127.0.0.1:5001/) sollte JSON mit dem Namen der Anwendung und dem API-Pfad liefern. Anschließend die [Oberfläche](http://127.0.0.1:5000/) öffnen und die Anlagenliste prüfen. Eine leere Datenbank enthält keine Beispielrezepte. KI-Aufrufe und Vektorsuche benötigen zusätzliche Konfiguration.

## 3. Gesamtstart mit Rezeptsuche

1. Den lokalen Starter oder beide einzeln gestarteten Prozesse mit Strg+C beenden. Docker mit Compose starten und `docker compose version` prüfen.
2. Die [KI-Konfiguration](ki-integration.md) ergänzen. Der Gesamtstart benötigt eine gültige Embedding-Konfiguration, auch wenn die Suche im Chat deaktiviert ist.
3. `python start_app.py` ausführen. Docker Compose startet Qdrant. Das Skript startet danach Backend, Frontend und `start_rag.py`. Der Indexer richtet Tabellen ein und verarbeitet Indexaufträge.
4. Im Adminbereich „Rezeptsuche (RAG)“ den Indexstand prüfen. Bei vorhandenen Daten eine Testsuche ausführen. Das [Qdrant-Dashboard](http://127.0.0.1:6333/dashboard) zeigt die Collections.

Strg+C beendet die Python-Dienste. Qdrant separat mit `docker compose stop qdrant` anhalten. Die Daten bleiben im Volume `qdrant_data`. Bei bereits laufenden Flask-Diensten genügt `python start_rag.py` für den Indexer.

## Häufige Startprobleme

| Beobachtung | Prüfung |
| --- | --- |
| Frontend meldet fehlende API-URL | `BACKEND_API_URL` explizit setzen, einschließlich `/api/v1` und ohne abschließenden Schrägstrich. |
| Indexer beendet sich sofort | Die im Terminal genannte URL, den Schlüssel oder `EMBEDDING_MODEL` ergänzen. |
| Qdrant wird nicht bereit | `docker compose ps` und `docker compose logs qdrant` prüfen. Der Starter prüft lokal Port 6333. |
| Änderungen erscheinen nicht | Die Prozesse laufen mit `--no-reload`. Nach Code- oder Konfigurationsänderungen neu starten. |

Die Flask-Entwicklungsserver sind für den lokalen Betrieb vorgesehen. Zugangsdaten ausschließlich lokal verwalten.
