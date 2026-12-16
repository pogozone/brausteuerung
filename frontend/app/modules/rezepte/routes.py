from pathlib import Path
import yaml
import requests

from flask import abort, current_app, render_template, request, redirect, url_for

from . import blueprint

@blueprint.get("/")
def index():
    try:
        response = requests.get(
            f"{current_app.config['BACKEND_API_URL']}/rezepte",
            timeout=5,
        )
        response.raise_for_status()

    except requests.RequestException:
        return render_template("rezepte/error.html", error="Die Rezept-API ist nicht erreichbar."), 502

    return render_template(
        "rezepte/list.html",
        recipes=response.json()["recipes"]
    )

@blueprint.get("/<int:recipe_id>/")
def detail(recipe_id):
    response = requests.get(
        f"{current_app.config['BACKEND_API_URL'].rstrip('/')}/rezepte/{recipe_id}",
        timeout=5,
    )

    if response.status_code == 404:
        abort(404)

    response.raise_for_status()

    recipe = response.json()
    for version in recipe["versions"]:
        draft = version.get("draft")
        if draft is None:
            continue
        for key in ("description", "beer_style", "author_name", "change_note", "mash_water_l",
                    "sparge_water_l", "target_original_extract_plato", "target_final_extract_plato",
                    "target_abv_percent", "target_bitterness_ibu", "target_color_ebc",
                    "assumed_brewhouse_efficiency_percent"):
            version[key] = draft.get(key)
        version["ingredients"] = [
            {"name": "Unbenannte Zutat", "unit": "", "alpha_acid_percent": None,
             **item, "ingredient_type": str(item.get("ingredient_type") or "Ohne Kategorie")}
            for item in draft.get("ingredients") or []
        ]
        version["steps"] = [
            {"name": "Unbenannter Brauschritt", "duration_minutes": None, "temperature_c": None,
             **step, "step_type": str(step.get("step_type") or ""),
             "completion_type": str(step.get("completion_type") or ""),
             "additions": [{"addition_after_minutes": None, **item} for item in step.get("additions") or []]}
            for step in draft.get("steps") or []
        ]

    return render_template(
        "rezepte/detail.html",
        recipe=recipe,
    )


@blueprint.get("/<int:recipe_id>/bearbeiten/")
def edit(recipe_id):
    return redirect(
        url_for("rezepte.develop", recipe_id=recipe_id, view="editor")
    )

@blueprint.route("/<int:recipe_id>/archivieren/", methods=["GET", "POST"])
def archive(recipe_id):
    base = current_app.config["BACKEND_API_URL"].rstrip("/") + "/rezepte"
    try:
        if request.method == "POST":
            if request.form.get("confirm") != "yes":
                return render_template("rezepte/error.html", error="Bestätigung fehlt."), 400
            response = requests.post(f"{base}/delete/{recipe_id}", timeout=10)
        else:
            response = requests.get(f"{base}/{recipe_id}", timeout=10)
        if response.status_code == 404:
            return render_template("rezepte/error.html", error="Rezept nicht gefunden."), 404
        response.raise_for_status()
        if request.method == "POST":
            if response.json().get("archived") is not True:
                raise ValueError("Keine Bestätigung")
            return redirect(url_for("rezepte.index"), code=303)
        return render_template("rezepte/archive.html", name=response.json()["name"])
    except (requests.RequestException, ValueError, KeyError):
        return render_template("rezepte/error.html", error="Archivierung nicht bestätigt. Bitte die Rezeptliste prüfen."), 502

@blueprint.get("/develop/")
def develop():
    return render_template("rezepte/develop.html")

@blueprint.post("/develop/save/")
def save_recipe():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ungültige Rezeptdaten."}, 400

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        return {"error": "Bitte einen Rezeptnamen eingeben."}, 400

    try:
        response = requests.post(
            f"{current_app.config['BACKEND_API_URL'].rstrip('/')}/rezepte/add",
            json=data,
            timeout=10,
        )
    except requests.RequestException:
        return {"error": "Das Backend ist nicht erreichbar."}, 502

    try:
        result = response.json()
    except ValueError:
        current_app.logger.error(
            "Backend-Antwort: HTTP %s\n%s",
            response.status_code,
            response.text,
        )

        return {
            "error": (
                f"Backend-Fehler: HTTP {response.status_code}. "
                "Die genaue Antwort steht im Frontend-Terminal."
            )
        }, 502

    return result, response.status_code

@blueprint.post("/develop/update/<int:recipe_id>/")
def update_recipe(recipe_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ungültige Rezeptdaten."}, 400

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        return {"error": "Bitte einen Rezeptnamen eingeben."}, 400

    try:
        response = requests.post(
            f"{current_app.config['BACKEND_API_URL'].rstrip('/')}/rezepte/update/{recipe_id}",
            json=data,
            timeout=10,
        )
    except requests.RequestException:
        return {"error": "Das Backend ist nicht erreichbar."}, 502

    try:
        result = response.json()
    except ValueError:
        current_app.logger.error(
            "Backend-Antwort: HTTP %s\n%s",
            response.status_code,
            response.text,
        )

        return {
            "error": (
                f"Backend-Fehler: HTTP {response.status_code}. "
                "Die genaue Antwort steht im Frontend-Terminal."
            )
        }, 502

    return result, response.status_code

@blueprint.get("/form-schema/")
def form_schema():
    schema_path = (
            Path(current_app.config["SHARED_DIR"])
            / "rezepte"
            / "schemas"
            / "recipe.form.schema.yaml"
    )

    with schema_path.open(encoding="utf-8") as file:
        schema = yaml.safe_load(file)

    return schema


@blueprint.post("/develop/check/<int:recipe_id>/")
def check_recipe(recipe_id):
    base = current_app.config["BACKEND_API_URL"].rstrip("/")
    try:
        response = requests.post(
            f"{base}/rezepte/{recipe_id}/check", json=request.get_json(silent=True), timeout=10,
        )
        return response.json(), response.status_code
    except (ValueError, requests.RequestException):
        return {"error": "Die Rezeptprüfung ist momentan nicht erreichbar."}, 502

@blueprint.get('/<int:recipe_id>/anpassen/')
def adapt_page(recipe_id):
    """Zeigt den Rechner und gespeicherte Anpassungsentwürfe."""
    base = current_app.config['BACKEND_API_URL'].rstrip('/')
    try:
        recipe_response = requests.get(f'{base}/rezepte/{recipe_id}', timeout=10)
        systems_response = requests.get(f'{base}/hardware/systems', timeout=10)
        recipe_response.raise_for_status()
        systems_response.raise_for_status()
    except requests.RequestException:
        abort(502)
    return render_template('rezepte/adapt.html', recipe=recipe_response.json(), systems=systems_response.json()['systems'])


@blueprint.route('/<int:recipe_id>/adaptations/<path:action>', methods=['GET', 'POST'])
def adapt_proxy(recipe_id, action):
    """Leitet Vorschau und Speicherung an die Rezept-API weiter."""
    if action not in ('preview', 'versions', 'list'):
        abort(404)
    path = f"{current_app.config['BACKEND_API_URL'].rstrip('/')}/rezepte/{recipe_id}/adaptations"
    if action == 'preview':
        path += '/preview'
    elif action == 'versions':
        path += '/versions'
    try:
        response = requests.post(path, json=request.get_json(silent=True), timeout=30) if action != 'list' else requests.get(path, timeout=10)
        return response.json(), response.status_code
    except (requests.RequestException, ValueError):
        return {'error': 'Rezept-API nicht erreichbar.'}, 502
