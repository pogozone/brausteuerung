import json
from pathlib import Path

from flask import Blueprint, current_app, request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import SystemRole


role_system_api = Blueprint(
    "role_system_api",
    __name__,
    url_prefix="/role-system",
)


@role_system_api.route("", methods=["GET", "POST"], strict_slashes=False)
def index():
    if request.method == "GET":
        roles = db.session.scalars(
            db.select(SystemRole).order_by(SystemRole.name)
        ).all()

        return {"roles": [role.to_dict() for role in roles]}

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ungültige Daten."}, 400

    action = data.get("action", "save")

    if action not in {"save", "activate", "deactivate", "delete"}:
        return {"error": "Unbekannte Aktion."}, 400

    role_id = data.get("id")

    if role_id is not None and type(role_id) is not int:
        return {"error": "Ungültige ID."}, 400

    role = db.session.get(SystemRole, role_id) if role_id is not None else None

    if role_id is not None and role is None:
        return {"error": "Rolle nicht gefunden."}, 404

    if action != "save" and role is None:
        return {"error": "Eine Rolle muss ausgewählt werden."}, 400

    try:
        if action == "save":
            name = data.get("name")
            content = data.get("content")

            if (
                not isinstance(name, str)
                or not name.strip()
                or len(name.strip()) > 200
                or not isinstance(content, str)
                or not content.strip()
            ):
                return {"error": "Name und Inhalt sind erforderlich."}, 400

            theme = data.get("theme")
            if theme is not None and (
                not isinstance(theme, str) or theme not in current_app.config["BREW_THEMES"]
            ):
                return {"error": "Unbekanntes Design."}, 400

            if role is None:
                role = SystemRole()
                db.session.add(role)

            if "theme" in data:
                role.theme = theme
            role.name = name.strip()
            role.content = content

        elif action == "delete":
            db.session.delete(role)

        else:
            if action == "activate":
                db.session.execute(
                    db.update(SystemRole)
                    .where(SystemRole.active.is_(True))
                    .values(active=False, active_slot=None)
                )
                db.session.flush()

            role.active = action == "activate"
            role.active_slot = 1 if role.active else None

        db.session.commit()

    except IntegrityError:
        db.session.rollback()
        return {
            "error": "Name bereits vorhanden oder Aktivierungskonflikt."
        }, 409

    except SQLAlchemyError:
        db.session.rollback()
        raise

    return {"message": "Änderung gespeichert."}


@role_system_api.get("/themes")
def themes():
    """Only public display settings, no prompt content."""
    rows = db.session.execute(db.select(SystemRole.id, SystemRole.theme, SystemRole.active))
    return {"roles": [dict(row) for row in rows.mappings()]}


@role_system_api.get("/active")
def active():
    role = db.session.scalar(
        db.select(SystemRole).where(SystemRole.active.is_(True))
    )

    if role is not None:
        return {"role": "system", "content": role.content}

    path = Path(current_app.config["SHARED_DIR"]) / "rezepte" / "prompts" / "default_role_system.json"

    with path.open(encoding="utf-8") as file:
        return json.load(file)

def selected_role(role_id):
    """Liefert eine gewählte Rolle oder das aktive Standard-Role-System."""
    if role_id is None:
        return active()
    if type(role_id) is not int:
        raise ValueError("Ungültige Role-System-ID.")
    role = db.session.get(SystemRole, role_id)
    if role is None:
        raise ValueError("Das gewählte Role System existiert nicht mehr.")
    return {"role": "system", "content": role.content}
