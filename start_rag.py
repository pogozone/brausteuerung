"""Startet Rezept-RAG mit einem Python-Befehl."""
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from backend.app.core.ai_config import value, endpoint


ROOT = Path(__file__).resolve().parent


def main():
    """Startet Qdrant, richtet Tabellen ein und hält die Indexierung am Laufen."""
    load_dotenv(ROOT / '.env')

    if not value('SQLALCHEMY_DATABASE_URI'):
        raise SystemExit('SQLALCHEMY_DATABASE_URI fehlt in .env.')

    try:
        endpoint('embedding')
    except ValueError as error:
        raise SystemExit(str(error)) from error

    for command, message in (
        (['docker', 'compose', 'up', '-d', 'qdrant'], 'Qdrant starten'),
        ([sys.executable, '-m', 'backend.create_tables'], 'Tabellen einrichten'),
    ):
        print(f'{message} …', flush=True)
        try:
            subprocess.run(command, cwd=ROOT, check=True)
        except FileNotFoundError as error:
            raise SystemExit(
                f'{command[0]} ist nicht verfügbar. Docker Desktop installieren bzw. starten.'
            ) from error
        except subprocess.CalledProcessError as error:
            raise SystemExit(
                f'{message} fehlgeschlagen (Exitcode {error.returncode}).'
            ) from error

    print(
        'Vorhandene Rezepte und Brauanlagen indexieren; danach neue Änderungen laufend übernehmen. '
        'Beenden mit Strg+C.',
        flush=True,
    )

    from backend.index_recipes import backfill, backfill_hardware, index_batch
    from backend.app.modules.rezepte.application.rag import hardware_index_batch
    from backend.app import create_app
    from backend.database import db
    import time

    with create_app().app_context():
        backfill()
        backfill_hardware()
        try:
            while True:
                try:
                    recipe_count = index_batch()
                    hardware_count = hardware_index_batch()
                    count = recipe_count + hardware_count
                    if recipe_count:
                        print(f'{recipe_count} Rezeptversionen indexiert.', flush=True)
                    if hardware_count:
                        print(f'{hardware_count} Brauanlagen indexiert.', flush=True)
                except Exception as error:
                    db.session.rollback()
                    print(
                        f'Indexierung fehlgeschlagen: {error}. '
                        'Neuer Versuch in 10 Sekunden.',
                        flush=True,
                    )
                    time.sleep(10)
                    continue

                if not count:
                    time.sleep(5)
        except KeyboardInterrupt:
            print('\nIndexierung beendet. Gespeicherte Daten bleiben erhalten.', flush=True)


if __name__ == '__main__':
    main()