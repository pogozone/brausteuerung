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
            result = response.json()
            error = result.get("error", "Speichern fehlgeschlagen.")
            error_fields = result.get("fields", [])
        except (requests.RequestException, ValueError, TypeError):
            error = "Sampling-Einstellungen konnten nicht gespeichert werden."
            error_fields = []
        return render_template("rezepte/sampling.html", profiles=profiles,
                               options=[f"{i / 10:.1f}" for i in range(11)],
                               error=error, error_fields=error_fields), 400


class SamplingValuesView(MethodView):
    """Liefert die Sampling-Einstellungen an die Live-Konsole."""

    def get(self):
        """Liest die aktuellen Profile ohne Admin-HTML."""
        try:
            response = requests.get(SamplingView.api_url(), timeout=10)
            response.raise_for_status()
            base_url = current_app.config["BACKEND_API_URL"].rstrip("/")
            role_id = request.args.get("role_id", type=int)
            if request.args.get("role_id") and role_id is None:
                return {"error": "Ungültige Rollen-ID."}, 400
            if role_id is None:
                roles = requests.get(base_url + "/rezepte/role-system/active", timeout=10)
                roles.raise_for_status()
                content = roles.json()["content"]
            else:
                roles = requests.get(base_url + "/rezepte/role-system", timeout=10)
                roles.raise_for_status()
                role = next((item for item in roles.json()["roles"] if item["id"] == role_id), None)
                if role is None:
                    return {"error": "Rolle nicht gefunden."}, 404
                content = role["content"]
            return {"profiles": response.json()["profiles"], "role_system": content}
        except (requests.RequestException, ValueError, KeyError):
            return {"error": "Sampling-Einstellungen nicht verfügbar."}, 502
