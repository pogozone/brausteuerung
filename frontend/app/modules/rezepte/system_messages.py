"""Adminseite für Systemnachrichten je Rezeptentwicklungsschritt."""
import requests
from flask import current_app, redirect, render_template, request, url_for
from flask.views import MethodView


class SystemMessagesView(MethodView):
    """Listet und bearbeitet die für KI-Aufrufe gespeicherten Anweisungen."""

    @staticmethod
    def api_url(path=""):
        """Ermittelt den Backend-Endpunkt für die Konfiguration."""
        return current_app.config["BACKEND_API_URL"].rstrip("/") + "/rezepte/admin/system-messages" + path

    def get(self):
        """Zeigt alle Schritte und Nachrichten samt tatsächlicher Request-Vorschau."""
        try:
            result = requests.get(self.api_url(), timeout=10)
            result.raise_for_status()
            previews = {}
            for step in ("chat", "summary", "conversion"):
                response = requests.get(self.api_url("/preview"), params={"step": step}, timeout=10)
                response.raise_for_status()
                previews[step] = response.json()["messages"]
            return render_template("rezepte/system_messages.html", entries=result.json()["messages"], previews=previews,
                                   saved=request.args.get("saved") == "1")
        except (requests.RequestException, ValueError, KeyError):
            return "Systemnachrichten nicht verfügbar. Bitte zuerst die Datenbanktabellen anlegen.", 502

    def post(self):
        """Speichert oder löscht genau einen Admin-Eintrag."""
        action = request.form.get("action")
        message_id = request.form.get("id", type=int)
        if action not in ("save", "delete") or (action == "delete" and message_id is None):
            return "Ungültige Aktion.", 400
        path = f"/{message_id}" if message_id is not None else ""
        payload = {
            "step": request.form.get("step"), "source": request.form.get("source"),
            "title": request.form.get("title"), "content": request.form.get("content", ""),
            "position": request.form.get("position", type=int),
            "enabled": request.form.get("enabled") == "on",
        }
        try:
            response = requests.request("DELETE" if action == "delete" else "PUT" if message_id else "POST",
                                        self.api_url(path), json=payload if action == "save" else None, timeout=10)
            if response.ok:
                return redirect(url_for("rezepte.system_messages", saved=1), code=303)
            error = response.json().get("error", "Speichern fehlgeschlagen.")
        except (requests.RequestException, ValueError):
            error = "Systemnachrichten konnten nicht gespeichert werden."
        return render_template("rezepte/system_messages.html", entries=[], previews={}, error=error), 400
