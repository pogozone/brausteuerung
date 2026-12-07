"""Startet Rezept-RAG mit einem Python-Befehl."""
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent


def main():
    """Startet Qdrant, richtet Tabellen ein und hält die Indexierung am Laufen."""
    load_dotenv(ROOT / '.env')
    if not os.getenv('SQLALCHEMY_DATABASE_URI'):
        raise SystemExit('SQLALCHEMY_DATABASE_URI fehlt in .env.')
    if not os.getenv('OPEN_ROUTER_API_KEY'):
        raise SystemExit('OPEN_ROUTER_API_KEY fehlt in .env.')
    for command, message in (
        (['docker', 'compose', 'up', '-d', 'qdrant'], 'Qdrant starten'),
        ([sys.executable, '-m', 'backend.create_tables'], 'Tabellen einrichten'),
    ):
        print(f'{message} …', flush=True)
        try:
            subprocess.run(command, cwd=ROOT, check=True)
        except FileNotFoundError as error:
            raise SystemExit(f'{command[0]} ist nicht verfügbar. Docker Desktop installieren bzw. starten.') from error
        except subprocess.CalledProcessError as error:
            raise SystemExit(f'{message} fehlgeschlagen (Exitcode {error.returncode}).') from error
    print('Vorhandene Rezepte indexieren; danach neue Änderungen laufend übernehmen. Beenden mit Strg+C.', flush=True)
    from backend.index_recipes import backfill, index_batch
    from backend.app import create_app
    from backend.database import db
    import time
    with create_app().app_context():
        backfill()
        try:
            while True:
                try:
                    count = index_batch()
                    if count:
                        print(f'{count} Rezeptversionen indexiert.', flush=True)
                except Exception as error:
                    db.session.rollback()
                    print(f'Indexierung fehlgeschlagen: {error}. Neuer Versuch in 10 Sekunden.', flush=True)
                    time.sleep(10)
                    continue
                if not count:
                    time.sleep(5)
        except KeyboardInterrupt:
            print('\nIndexierung beendet. Gespeicherte Daten bleiben erhalten.', flush=True)


if __name__ == '__main__':
    main()
