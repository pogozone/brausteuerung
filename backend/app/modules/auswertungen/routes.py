"""Stellt die Auswertungen als schreibgeschützte REST-API bereit."""
from flask import Blueprint, request
from .service import overview, usage

blueprint = Blueprint("auswertungen_api", __name__, url_prefix="/api/v1/auswertungen")


@blueprint.get("/overview")
def get_overview():
    """Liefert Modul- und Bestandszahlen."""
    return overview()


@blueprint.get("/usage")
def get_usage():
    """Liefert gefilterte Verbrauchssummen und paginierte Gruppen."""
    try:
        return usage(request.args)
    except ValueError as error:
        return {"error": str(error)}, 400
