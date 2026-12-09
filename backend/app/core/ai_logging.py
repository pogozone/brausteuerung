"""Datensparsame Ereignisprotokolle für ausgehende KI-Anfragen."""
import logging
import os
from time import monotonic
from uuid import uuid4

logger = logging.getLogger('backend.ai')


class AIEvent:
    """Korreliert Anfang und Ende eines Aufrufs ohne Nutzdaten oder Zugangsdaten."""

    def __init__(self, *, kind, module, operation, provider=None, model=None,
                 prompt_version=None, attempts=1):
        self.id = uuid4().hex
        self.started = monotonic()
        self.finished = False
        self.usage_id = None
        self.attempts = attempts
        self.environment = os.getenv('APP_ENV') or os.getenv('FLASK_ENV') or 'local'
        self.prompt_version = prompt_version or os.getenv('AI_PROMPT_VERSION') or 'unversioned'
        self.fields = dict(request_id=self.id, feature=f'{module}/{operation}',
                           environment=self.environment, model=model or 'unbekannt',
                           prompt_version=self.prompt_version,
                           kind=kind, provider=provider or 'unbekannt')
        self._emit(logging.INFO, 'started')

    def _emit(self, level, state, **details):
        # Alle Werte stammen aus kontrollierten Feldern, nie aus Prompt, URL,
        # HTTP-Antwort, Exception-Text oder Headern.
        fields = dict(self.fields, state=state, **details)
        logger.log(level, 'ai_call %s', ' '.join(
            f'{key}={str(value).replace(chr(10), ' ').replace(chr(13), ' ')}'
            for key, value in fields.items()))

    def bind(self, usage_id):
        """Verknüpft das Logereignis mit dem bestehenden Verbrauchsdatensatz."""
        self.usage_id = usage_id
        try:
            from backend.app.core.tracing import current_trace_id
            from backend.app.modules.auswertungen.models import AIUsage
            from backend.database import db
            from sqlalchemy.orm import Session
            with Session(db.engine) as session:
                session.execute(db.update(AIUsage).where(AIUsage.id == usage_id).values(
                    call_id=self.id, environment=self.environment,
                    prompt_version=self.prompt_version, attempts=self.attempts))
                session.commit()
            trace_id = current_trace_id()
            if trace_id:
                try:
                    with Session(db.engine) as session:
                        session.execute(db.update(AIUsage).where(
                            AIUsage.id == usage_id
                        ).values(trace_id=trace_id))
                        session.commit()
                except Exception:
                    logger.exception(
                        'KI-Verbrauch konnte nicht mit Trace verknüpft werden: request_id=%s',
                        self.id,
                    )
                try:
                    from backend.app.core.tracing import current_span_id
                    from backend.app.modules.auswertungen.models import AITraceSpan
                    with Session(db.engine) as session:
                        span_id = current_span_id()
                        if span_id:
                            session.execute(db.update(AITraceSpan).where(
                                AITraceSpan.span_id == span_id
                            ).values(call_id=self.id))
                        session.commit()
                except Exception:
                    logger.exception(
                        'KI-Aufruf konnte nicht mit Trace-Span verknüpft werden: request_id=%s',
                        self.id,
                    )
        except Exception:
            logger.exception('KI-Anfrage konnte nicht mit Trace verknüpft werden: request_id=%s', self.id)

    def finish(self, state, *, status_code=None, error_type=None):
        if self.finished:
            return
        self.finished = True
        details = {'duration_ms': round((monotonic() - self.started) * 1000)}
        details['attempts'] = self.attempts
        details['error_type'] = error_type or 'none'
        if status_code is not None:
            details['http_status'] = status_code
        if error_type is not None:
            details['error_type'] = error_type
        usage_saved = False
        if self.usage_id is not None:
            try:
                from backend.app.modules.auswertungen.models import AIUsage
                from backend.database import db
                from sqlalchemy.orm import Session
                with Session(db.engine) as session:
                    session.execute(db.update(AIUsage).where(AIUsage.id == self.usage_id).values(
                        status=state, latency_ms=details['duration_ms'],
                        error_type=details['error_type'], http_status=status_code))
                    session.commit()
                    row = session.get(AIUsage, self.usage_id)
                    details.update(input_tokens=row.input_tokens, output_tokens=row.output_tokens,
                                   cost_usd=(row.cost_original if row.currency == 'USD' else None))
                    usage_saved = True
            except Exception:
                logger.exception('KI-Metadaten konnten nicht gespeichert werden: request_id=%s', self.id)
        if usage_saved:
            try:
                from backend.app.modules.auswertungen.monitoring import evaluate_usage
                evaluate_usage(self.usage_id)
            except Exception:
                logger.exception(
                    'KI-Monitoring konnte nicht ausgewertet werden: request_id=%s',
                    self.id,
                )
        self._emit(logging.INFO if state == 'success' else logging.WARNING,
                   state, **details)



def configure_ai_logging(instance_path):
    """Schreibt KI-Ereignisse rotierend ins Instance-Verzeichnis."""
    from logging.handlers import RotatingFileHandler
    from pathlib import Path

    directory = Path(instance_path) / 'logs'
    directory.mkdir(parents=True, exist_ok=True)
    filename = directory / 'ai.log'
    if any(getattr(handler, 'baseFilename', None) == str(filename) for handler in logger.handlers):
        return
    handler = RotatingFileHandler(filename, maxBytes=5_000_000, backupCount=5,
                                  encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
