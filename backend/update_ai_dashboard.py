"""Erweitert die bestehende KI-Verbrauchstabelle ohne Datenverlust."""
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import inspect, text
from backend.app.modules.auswertungen.models import AIUsage
from backend.app import create_app
from backend.database import db

COLUMNS = {
    'call_id': 'VARCHAR(32)', 'environment': 'VARCHAR(40)',
    'prompt_version': 'VARCHAR(100)', 'error_type': 'VARCHAR(100)',
    'attempts': 'INTEGER', 'latency_ms': 'INTEGER', 'http_status': 'INTEGER',
}


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    app = create_app()
    with app.app_context():
        db.create_all()
        existing = {column['name'] for column in inspect(db.engine).get_columns('ai_usage')}
        for name, column_type in COLUMNS.items():
            if name not in existing:
                db.session.execute(text(f'ALTER TABLE ai_usage ADD COLUMN {name} {column_type}'))
                db.session.commit()
        next(index for index in AIUsage.__table__.indexes if index.name == 'ix_ai_usage_call_id').create(db.engine, checkfirst=True)
        print('KI-Dashboard-Spalten eingerichtet.')


if __name__ == '__main__':
    main()
