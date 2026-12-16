"""Entfernt nur bekannte Altdateien nach dem Einspielen des zentralen Designs."""
import hashlib
from pathlib import Path

APP = Path(__file__).resolve().parent / "frontend" / "app"
OLD = APP / "modules" / "rezepte" / "static" / "css"
KNOWN = {'recipe_switches.css': ['111d2eac0482758965a2fcf9aa0459f36769d5c81ea653e13a02e6031385556c', '75eb58e3f4525e793153221fdbaa0d086075e2be5fb5c03310303216e3158db0'], 'recipe_validation.css': ['be7351b3a015cb150874adaab25a0c954a73e2f8c13264ca2853d780d9686136'], 'README.md': ['5a10330cc190c4c5784212f84874e306fdb238dc6c22ea31afd1ab72d84bfc26'], 'json_editor.css': ['07749ed71ef221386f8e15c21ee8b43902fab0f88cd064d7b407a4d5ef04c7b9', '8a4ea4d606b456474fdf2c1a500ffd83ad05bbabc72c0af0973df06b91eec83a']}


def main():
    if OLD.resolve() != OLD or not OLD.exists():
        return
    for name in ("theme.css", "utilities.css", "switch.css", "json_editor.css", "recipe_validation.css"):
        if not (APP / "static" / "css" / name).is_file():
            raise SystemExit("Zuerst das vollständige Designpaket entpacken.")
    if "rezepte.static', filename='css/" in (APP / "modules/rezepte/templates/rezepte/develop.html").read_text(encoding="utf-8"):
        raise SystemExit("Die Rezeptseite verwendet noch die alten Styles.")
    for name, known in KNOWN.items():
        path = OLD / name
        if not path.is_file() or path.is_symlink():
            continue
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() not in known:
            print("Lokal geändert, bleibt erhalten", path)
            continue
        path.unlink()
        print("Entfernt", path)
    if not any(OLD.iterdir()):
        OLD.rmdir()


if __name__ == "__main__":
    main()
