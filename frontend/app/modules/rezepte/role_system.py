import requests

from flask import (
    current_app,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.views import MethodView


class RoleSystemView(MethodView):
    def get(self):
        editing_id = request.args.get("edit", type=int)
        return self.render_page(editing_id=editing_id)

    def post(self):
        editing_id = request.form.get("id", type=int)
        values = {
            "name": request.form.get("name", ""),
            "content": request.form.get("content", ""),
            **({"theme": request.form.get("theme") or None} if "theme" in request.form else {}),
        }

        try:
            response = requests.post(
                self.api_url(),
                json={
                    **values,
                    "id": editing_id,
                    "action": request.form.get("action", "save"),
                },
                timeout=10,
            )

            if response.ok:
                return redirect(
                    url_for("rezepte.role_system"),
                    code=303,
                )

            result = response.json()
            error = result.get("error", "Änderung fehlgeschlagen.")

        except (requests.RequestException, ValueError):
            error = "Die Änderung konnte nicht bestätigt werden."

        return self.render_page(
            editing_id=editing_id,
            values=values,
            error=error,
        )

    @staticmethod
    def api_url():
        return (
            f"{current_app.config['BACKEND_API_URL'].rstrip('/')}"
            "/rezepte/role-system"
        )

    def render_page(self, editing_id=None, values=None, error=None):
        try:
            response = requests.get(self.api_url(), timeout=5)
            response.raise_for_status()
            roles = response.json()["roles"]

        except (requests.RequestException, ValueError, KeyError):
            return render_template("rezepte/error.html", error="Die Role-System-API ist nicht verfügbar."), 502

        if values is None:
            values = {"name": "", "content": ""}

            if editing_id is not None:
                values = next(
                    (role for role in roles if role["id"] == editing_id),
                    None,
                )

                if values is None:
                    return "Rolle nicht gefunden.", 404

        return render_template(
            "rezepte/role_system.html",
            roles=roles,
            values=values,
            editing_id=editing_id,
            error=error,
        )

def theme_map():
    try:
        response = requests.get(RoleSystemView.api_url() + "/themes", timeout=4)
        response.raise_for_status()
        return response.json(), 200, {"Cache-Control": "no-store"}
    except (requests.RequestException, ValueError):
        return {"error": "Designzuordnungen sind nicht verfügbar."}, 502
