"""Prüft fehlende OpenRouter-Abrechnungen im Hintergrund nach."""
import threading
import time

from flask import current_app

_lock = threading.Lock()
_last_run = 0.0
_running = False


def schedule(delay=0):
    """Startet höchstens alle fünf Minuten einen nicht blockierenden Nachlauf."""
    global _last_run, _running
    app = current_app._get_current_object()
    if app.testing:
        return False
    with _lock:
        if _running or time.monotonic() - _last_run < 300:
            return False
        _running = True
        _last_run = time.monotonic()
    def work():
        """Ergänzt bekannte Werte in einer eigenen App- und DB-Session."""
        global _running
        try:
            from backend.repair_ai_usage import repair
            with app.app_context():
                result = repair(limit=200)
                if result["changed"]:
                    app.logger.info("KI-Verbrauch automatisch ergänzt: %s Einträge", result["changed"])
        except Exception:
            app.logger.exception("Automatische Nachprüfung des KI-Verbrauchs fehlgeschlagen.")
        finally:
            with _lock:
                _running = False

    timer = threading.Timer(delay, work)
    timer.daemon = True
    timer.name = "ai-usage-repair"
    timer.start()
    return True
