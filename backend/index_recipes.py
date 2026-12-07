"""Start: python -m backend.index_recipes --backfill --watch."""
import argparse
import time
from pathlib import Path
from dotenv import load_dotenv
from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import RecipeVersion, RecipeIndexJob
from backend.app.modules.rezepte.application.rag import index_batch


def backfill():
    """Trägt fehlende Rezeptversionen seitenweise in die Warteschlange ein."""
    last_id = 0
    while True:
        ids = db.session.scalars(db.select(RecipeVersion.id).where(RecipeVersion.id > last_id)
                                 .order_by(RecipeVersion.id).limit(500)).all()
        if not ids:
            return
        existing = set(db.session.scalars(db.select(RecipeIndexJob.version_id).where(RecipeIndexJob.version_id.in_(ids))).all())
        db.session.add_all(RecipeIndexJob(version_id=version_id, revision=1, processed_revision=0)
                           for version_id in ids if version_id not in existing)
        db.session.commit()
        last_id = ids[-1]


def main():
    """Indexiert ausstehende Versionen und wartet optional auf neue Einträge."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--backfill', action='store_true')
    parser.add_argument('--watch', action='store_true')
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    with create_app().app_context():
        if args.backfill:
            backfill()
        while True:
            try:
                count = index_batch()
                if count:
                    print(f'{count} Rezeptversionen indexiert.', flush=True)
            except Exception as error:
                db.session.rollback()
                print(f'Indexierung fehlgeschlagen: {error}', flush=True)
                if not args.watch:
                    raise
                count = 0
            if not args.watch:
                break
            if not count:
                time.sleep(5)


if __name__ == '__main__':
    main()
