from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent

DIRECTORIES = ("backend", "frontend", "shared", "tests", "docs")

EXCLUDED = {
    ".git",
    ".venv",
    "venv",
    ".idea",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "instance",
    "reports",
    "dist",
    "build",
    "uploads",
}

EXTENSIONS = {
    ".py", ".html", ".css", ".js", ".ts",
    ".json", ".yaml", ".yml", ".md", ".txt",
    ".toml", ".ini", ".cfg", ".sql",
}

ROOT_FILES = {
    "AGENTS.md",
    "README.md",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-mysql.txt",
    "uv.lock",
    "CHANGELOG.md",
    "pytest.ini",
    "alembic.ini",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
    ".gitignore",
}


def include(path: Path) -> bool:
    relative = path.relative_to(ROOT)

    if any(part in EXCLUDED for part in relative.parts):
        return False

    if path.is_symlink():
        return False

    if path.name.startswith(".env"):
        return False

    return path.is_file() and path.suffix.lower() in EXTENSIONS


def collect_files() -> list[Path]:
    files = set()

    for directory in DIRECTORIES:
        folder = ROOT / directory
        if folder.is_dir():
            files.update(path for path in folder.rglob("*") if include(path))

    # Auch Start-, Initialisierungs- und Testskripte im Projektverzeichnis.
    for path in ROOT.iterdir():
        if (
            path.is_file()
            and not path.is_symlink()
            and (path.name in ROOT_FILES or path.suffix == ".py")
        ):
            files.add(path)

    return sorted(files, key=lambda path: path.relative_to(ROOT).as_posix())


def main() -> None:
    files = collect_files()
    if not files:
        raise SystemExit("Keine Projektdateien gefunden.")

    output = ROOT / f"brausteuerung-kontext-{datetime.now():%Y%m%d-%H%M%S}.zip"
    names = [path.relative_to(ROOT).as_posix() for path in files]

    context = """# Brausteuerung – Projektstand

Dieses Archiv enthält den aktuellen Quelltext als Kontext für die Weiterarbeit.

## Architektur
- Backend: Flask, REST API mit JSON, SQLAlchemy.
- Frontend: Flask mit Jinja-Templates und JavaScript.
- Gemeinsame Definitionen und Prompts liegen unter shared/.
- Das Modul rezepte enthält auch den KI-Chat Brauknecht und dessen Tools.

## Arbeitsweise
- Änderungen Schritt für Schritt erklären.
- Vollständige Dateien mit ihrem Projektpfad liefern.
- Bestehenden Quelltext prüfen, bevor Schnittstellen geändert werden.

## Nicht enthalten
Umgebungsvariablen, API-Schlüssel aus .env, Datenbanken, virtuelle
Umgebungen, Uploads und generierte Testberichte sind ausgeschlossen.
Datenbankinhalte und lokale Konfiguration stehen daher nicht zur Verfügung.

## Nächste Aufgabe
Hier beim Hochladen die gewünschte Weiterarbeit im Chat beschreiben.
"""

    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path, name in zip(files, names):
            archive.write(path, name)

        archive.writestr("KONTEXT.md", context)
        archive.writestr("DATEILISTE.txt", "\n".join(names) + "\n")

    print(f"{len(files)} Dateien gepackt.")
    print(f"ZIP: {output}")
    print(f"Größe: {output.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()