"""App-Factories, Modul-Platzhalter und Initialisierung nur im Testverzeichnis."""
import importlib
import pytest
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import Recipe


@pytest.mark.parametrize("path", ["/steuerung/", "/lagerhaltung/", "/belegungsplanung/", "/protokolle/", "/benutzer/"])
def test_placeholder_pages(front,path):
    assert front.test_client().get(path).status_code==200


def test_backend_root(client):
    assert client.get("/").json["api"]=="/api/v1"


@pytest.mark.parametrize("name", ["create_tables","create_tables_hardware","create_tables_hardware_uploads", "init_chat_archive", "init_role_system", "update_auswertungen", "update_chat_archive", "update_ai_monitoring", "update_ai_tracing", "update_ai_dashboard"])
def test_initialization_preserves_data(app,monkeypatch,name):
    module=importlib.import_module("backend."+name)
    monkeypatch.setattr(module,"create_app",lambda:app)
    monkeypatch.setattr(module,"load_dotenv",lambda *args,**kwargs:False)
    db.session.add(Recipe(name="Behalten"));db.session.commit()
    module.main();module.main()
    assert db.session.scalar(db.select(Recipe)).name=="Behalten"


def test_destructive_init_only_touches_temporary_database(app,monkeypatch):
    from backend import init_db
    monkeypatch.setattr(init_db,"create_app",lambda:app)
    monkeypatch.setattr(init_db,"load_dotenv",lambda *args,**kwargs:False)
    assert "test.db" in str(db.engine.url)
    db.session.add(Recipe(name="Nur temporär"));db.session.commit()
    init_db.main()
    assert db.session.scalar(db.select(Recipe)) is None


def test_repair_script_entrypoint_uses_temporary_database(app,monkeypatch,capsys):
    """Prüft den CLI-Einstieg ohne Anbieteranfragen oder produktive Daten."""
    from backend import repair_ai_usage
    monkeypatch.setattr(repair_ai_usage,"create_app",lambda:app)
    monkeypatch.setattr(repair_ai_usage,"load_dotenv",lambda *args,**kwargs:False)
    monkeypatch.setattr("sys.argv",["repair_ai_usage"])
    repair_ai_usage.main()
    assert "Verbrauch geprüft: 0; ergänzt: 0." in capsys.readouterr().out
    monkeypatch.setattr("sys.argv",["repair_ai_usage","--limit","0"])
    with pytest.raises(SystemExit):repair_ai_usage.main()
