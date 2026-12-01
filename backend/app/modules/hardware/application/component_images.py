"""Bereitet Dokumentseiten auf und erzeugt echte KI-Bildentwürfe."""
import base64
import os
from io import BytesIO
from pathlib import Path

import pymupdf
import requests
from PIL import Image
from backend.app.core.ai_http import post_ai


def png_bytes(image):
    """Begrenzt ein Bild und kodiert es als PNG."""
    image = image.convert("RGB")
    image.thumbnail((1200, 1200))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def candidates(documents, directory):
    """Rendert auch PDF-Vektorgrafiken als ganze Seiten für die Sichtprüfung."""
    found = []
    for document in documents:
        path = Path(directory) / document.storage_name
        if document.mime_type.startswith("image/"):
            with Image.open(path) as image:
                found.append((document.filename, png_bytes(image)))
        elif document.mime_type == "application/pdf":
            with pymupdf.open(path) as pdf:
                for number, page in enumerate(pdf, 1):
                    if len(found) >= 12 or number > 6:
                        break
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
                    with Image.open(BytesIO(pixmap.tobytes("png"))) as image:
                        found.append((f"{document.filename}, Seite {number}", png_bytes(image)))
        if len(found) >= 12:
            break
    return found


def preview_sources(found):
    """Stellt der Bildanalyse nummerierte, verkleinerte Dokumentbilder bereit."""
    return [{"index": index, "source": source,
             "data": "data:image/png;base64," + base64.b64encode(data).decode()}
            for index, (source, data) in enumerate(found)]


def crop(found, index, bbox, confidence):
    """Schneidet nur eine hochsicher zugeordnete Komponente aus."""
    if not isinstance(index, int) or not 0 <= index < len(found):
        return None
    if not isinstance(confidence, (int, float)) or confidence < 0.9:
        return None
    if not isinstance(bbox, list) or len(bbox) != 4 or any(type(n) not in (int, float) or not 0 <= n <= 1000 for n in bbox):
        return None
    left, top, right, bottom = bbox
    if right - left < 80 or bottom - top < 80:
        return None
    with Image.open(BytesIO(found[index][1])) as image:
        return png_bytes(image.crop((round(image.width * left / 1000), round(image.height * top / 1000),
                                     round(image.width * right / 1000), round(image.height * bottom / 1000))))


def generate_image(component, provider):
    """Erstellt ein tatsächliches Bild über die konfigurierte Bild-API."""
    settings = {
        "openai": ("https://api.openai.com/v1/images/generations", "OPENAI_API_KEY", "gpt-image-1-mini"),
        "openrouter": ("https://openrouter.ai/api/v1/images", "OPEN_ROUTER_API_KEY", "black-forest-labs/flux.2-klein-4b"),
    }
    if provider not in settings:
        raise ValueError("Für AI_PROVIDER ist keine Bild-API verfügbar.")
    url, key_name, default_model = settings[provider]
    model = os.getenv("AI_IMAGE_MODEL", default_model)
    key = os.getenv(key_name)
    if not key:
        raise ValueError(f"{key_name} fehlt für die Bildgenerierung.")
    prompt = ("Sachliche schematische Illustration genau eines Brauanlagen-Bauteils, "
              "klar isoliert auf weißem Hintergrund, ohne Text, Maßangaben oder erfundene Anschlüsse. "
              f"Komponente: {component.get('name', '')}. Typ: {component.get('kind', '')}. "
              f"Beschreibung: {str(component.get('description') or '')[:500]}. "
              "Keine fotografische Behauptung, keine technische Zeichnung mit verbindlichen Maßen.")
    try:
        response = post_ai(url, provider=provider, module="hardware", operation="component_image",
                           headers={"Authorization": f"Bearer {key}"},
                           json={"model": model, "prompt": prompt, "n": 1}, timeout=180)
    except requests.HTTPError as error:
        response = error.response
        if response is None:
            raise
    if not response.ok:
        try:
            error = response.json().get("error", {})
            detail = error.get("message", str(error)) if isinstance(error, dict) else str(error)
        except ValueError:
            detail = response.text[:300]
        raise ValueError(f"Bild-API HTTP {response.status_code} ({model}): {detail[:300]}")
    try:
        encoded = response.json()["data"][0]["b64_json"]
        with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as image:
            return png_bytes(image)
    except (KeyError, IndexError, ValueError, OSError) as exc:
        raise ValueError("Bild-API hat keine verwendbaren Bilddaten geliefert.") from exc
