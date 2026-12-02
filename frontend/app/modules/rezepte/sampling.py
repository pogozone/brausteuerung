"""Admin-Maske für die Sampling-Parameter der Rezeptentwicklung."""

import requests
from flask import current_app, redirect, render_template, request, url_for
from flask.views import MethodView


class SamplingView(MethodView):
    """Zeigt und speichert die beiden Profile über die Backend-API."""

    @staticmethod
    def api_url():
        """Ermittelt die URL der Sampling-API."""
        return current_app.config["BACKEND_API_URL"].rstrip("/") + "/rezepte/admin/sampling"

    def get(self):
        """Lädt die gespeicherten Werte und rendert die Admin-Seite."""
        try:
            response = requests.get(self.api_url(), timeout=10)
            response.raise_for_status()
            return render_template("rezepte/sampling.html", **response.json())
        except (requests.RequestException, ValueError, TypeError):
            return "Sampling-Einstellungen nicht verfügbar.", 502

    def post(self):
        """Übergibt nur ausgewählte Parameterwerte an das Backend."""
        profiles = {
            name: {key: request.form.get(f"{name}_{key}") for key in ("temperature", "top_p")}
            for name in ("chat", "conversion")
        }
        try:
            response = requests.put(self.api_url(), json=profiles, timeout=10)
            if response.ok:
                return redirect(url_for("rezepte.sampling", saved=1), code=303)
            error = response.json().get("error", "Speichern fehlgeschlagen.")
        except (requests.RequestException, ValueError, TypeError):
            error = "Sampling-Einstellungen konnten nicht gespeichert werden."
        return render_template("rezepte/sampling.html", profiles=profiles,
                               options=[f"{i / 10:.1f}" for i in range(11)], error=error), 400
