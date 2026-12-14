import json

import requests
from flask import Response, current_app, request
from flask.views import MethodView
from frontend.app.monitoring_session import monitoring_headers


class BrauknechtView(MethodView):
    def post(self):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        url = (
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + "/rezepte/brauknecht"
        )

        try:
            upstream = requests.post(
                url,
                json=data,
                headers={"Accept": "text/event-stream", **monitoring_headers()},
                stream=True,
                timeout=(10, 150),
            )
        except requests.RequestException:
            return {"error": "Das Backend ist nicht erreichbar."}, 502

        if not upstream.ok:
            try:
                result = upstream.json()
            except ValueError:
                result = {"error": f"Backend-Fehler: HTTP {upstream.status_code}."}
            finally:
                upstream.close()

            return result, upstream.status_code

        def generate():
            try:
                for line in upstream.iter_lines(chunk_size=1):
                    yield line + b"\n"
            except requests.RequestException:
                payload = json.dumps({
                    "error": {"message": "Die Verbindung wurde unterbrochen."}
                })
                yield f"data: {payload}\n\n".encode("utf-8")
            finally:
                upstream.close()

        response = Response(
            generate(),
            content_type="text/event-stream; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
        response.call_on_close(upstream.close)
        return response

class ChatArchiveView(MethodView):
    def post(self):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        url = (
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + "/rezepte/brauknecht/archive"
        )

        try:
            response = requests.post(url, json=data, timeout=(10, 30))
        except requests.RequestException:
            return {"error": "Das Backend ist nicht erreichbar."}, 502

        try:
            return response.json(), response.status_code
        except ValueError:
            return {"error": "Das Backend hat keine JSON-Antwort geliefert."}, 502


class ChatRolesView(MethodView):
    """Lädt die Rollen für die Auswahl im Rezeptchat."""

    def get(self):
        """Reicht die Rollenliste ohne Änderung an den Browser weiter."""
        try:
            response = requests.get(
                current_app.config["BACKEND_API_URL"].rstrip("/")
                + "/rezepte/role-system", timeout=10,
            )
            response.raise_for_status()
            return {"roles": response.json()["roles"]}
        except (requests.RequestException, ValueError, KeyError):
            return {"error": "Die Rollen konnten nicht geladen werden."}, 502


class RecipeCandidatesView(MethodView):
    def post(self):
        data = request.get_json(silent=True)
        try:
            response = requests.post(
                current_app.config["BACKEND_API_URL"].rstrip("/")
                + "/rezepte/brauknecht/recipes", json=data, timeout=(10, 60),
            )
            return response.json(), response.status_code
        except (requests.RequestException, ValueError):
            return {"error": "Rezeptsuche nicht erreichbar."}, 502
