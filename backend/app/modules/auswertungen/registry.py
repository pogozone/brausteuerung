"""Explizit registrierte Statistikquellen; um weitere Funktionen erweiterbar."""
from backend.app.modules.rezepte.statistics import get_statistics as recipes
from backend.app.modules.hardware.statistics import get_statistics as hardware

STATISTICS = {"rezepte": recipes, "hardware": hardware}
