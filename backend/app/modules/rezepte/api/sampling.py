"""Admin-API für Sampling-Parameter."""

from flask import Blueprint, request
from ..application.sampling import (
    SamplingValidationError,
    settings,
    save,
    VALUES,
)

sampling_api = Blueprint("sampling_api", __name__, url_prefix="/admin/sampling")


@sampling_api.route("", methods=["GET", "PUT"], strict_slashes=False)
def sampling():
    """Liefert oder speichert die beiden gültigen Parameterprofile."""
    if request.method == "GET":
        return {"profiles": settings(), "options": VALUES}
    try:
        return {"profiles": save(request.get_json(silent=True))}
    except SamplingValidationError as exc:
        return {"error": str(exc), "fields": exc.fields}, 400
    except ValueError as exc:
        return {"error": str(exc)}, 400
