"""Erweitert KI-Nutzungsdaten um Monitoring und erstellt Grenzwerttabellen."""
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
from sqlalchemy import inspect, text

from backend.app import create_app
from backend.app.modules.auswertungen.models import AIUsage
from backend.database import db


def main():
    load_dotenv(ROOT_DIR / ".env")
    app = create_app()
    with app.app_context():
        db.create_all()
        columns = {
            column["name"]
            for column in inspect(db.engine).get_columns("ai_usage")
        }
        if "monitor_session_id" not in columns:
            db.session.execute(text(
                "ALTER TABLE ai_usage ADD COLUMN monitor_session_id VARCHAR(32)"
            ))
            db.session.commit()
        next(index for index in AIUsage.__table__.indexes
             if index.name == "ix_ai_usage_monitor_session_id").create(
                 db.engine, checkfirst=True
             )
        print("KI-Monitoringtabellen und Session-Zuordnung eingerichtet.")


if __name__ == "__main__":
    main()
