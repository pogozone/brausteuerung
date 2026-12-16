"""Dateien prüfen und unabhängig vom HTTP-Transport speichern."""

import base64
import binascii
import logging
import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from flask import current_app
from PIL import Image
from pypdf import PdfReader

from .component_images import png_bytes

MAX_BYTES = 8_000_000
IMAGE_TYPES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
DOCUMENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}
logger = logging.getLogger(__name__)


def document_dir() -> Path:
    """Ermittelt das dauerhafte Verzeichnis für Hardware-Dokumente."""
    configured = os.getenv("HARDWARE_DOCUMENT_DIR")
    path = Path(configured) if configured else Path(current_app.instance_path) / "hardware_documents"
    path.mkdir(parents=True, exist_ok=True)
    return path


def image_bytes(data: bytes | str) -> bytes:
    """Prüft ein hochgeladenes oder erzeugtes Bild und normalisiert es als PNG."""
    if isinstance(data, str):
        prefix = "data:image/png;base64,"
        if not data.startswith(prefix):
            raise ValueError("Komponentenbild muss PNG sein.")
        try:
            data = base64.b64decode(data[len(prefix) :], validate=True)
        except binascii.Error as exc:
            raise ValueError("Ungültige Bilddaten.") from exc
    if not isinstance(data, bytes) or not data or len(data) > MAX_BYTES:
        raise ValueError("Bild fehlt oder ist größer als 8 MB.")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in ("PNG", "JPEG") or image.width * image.height > 25_000_000:
                raise ValueError("Nur JPEG/PNG bis 25 Megapixel erlaubt.")
            return png_bytes(image)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Bild ist beschädigt oder zu groß.") from exc


def verify_document(contents: bytes, suffix: str) -> None:
    if suffix not in DOCUMENT_TYPES:
        raise ValueError("Nur JPEG, PNG oder PDF erlaubt.")
    if not contents or len(contents) > MAX_BYTES:
        raise ValueError("Datei leer oder größer als 8 MB.")
    try:
        if suffix == ".pdf":
            PdfReader(BytesIO(contents))
        else:
            with Image.open(BytesIO(contents)) as image:
                if image.format != IMAGE_TYPES[suffix]:
                    raise ValueError("Bildformat passt nicht zur Dateiendung.")
                image.verify()
    except Exception as exc:
        # Unterschiedliche Parserfehler als gemeinsame Eingabemeldung ausgeben.
        raise ValueError(f"Ungültige Bild- oder PDF-Datei: {exc}") from exc


def discard(name: str | None) -> None:
    """Ein Aufräumfehler darf nie die bestätigte DB-Transaktion umkehren."""
    if name:
        try:
            (document_dir() / name).unlink(missing_ok=True)
        except OSError:
            logger.warning("Datei konnte nicht entfernt werden: %s", name, exc_info=True)


def store(contents: bytes, suffix: str) -> str:
    if suffix not in DOCUMENT_TYPES:
        raise ValueError("Unbekannte Dateiendung.")
    name = uuid4().hex + suffix
    target = (document_dir() / name).open("xb")
    try:
        with target:
            target.write(contents)
    except OSError:
        discard(name)
        raise
    return name
