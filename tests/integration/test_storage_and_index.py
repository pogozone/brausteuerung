"""Prüft Dateikonsistenz und die Zuordnung mehrerer Indexaufträge."""

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from backend.app.modules.hardware.application import media, persistence
from backend.app.modules.rezepte.application import rag
from backend.database import db

BASE = "/api/v1/hardware"


@pytest.fixture
def pump(client):
    system = client.post(BASE + "/systems", json={"name": "Sudhaus"}).json
    component = client.post(f"{BASE}/systems/{system['id']}/components", json={"name": "Pumpe"}).json
    return f"{BASE}/components/{component['id']}/image"


def upload(client, path, png):
    return client.post(path, data={"file": (BytesIO(png), "pumpe.png")})


def test_cleanup_failure_keeps_new_picture(client, pump, png, monkeypatch, caplog):
    assert upload(client, pump, png).status_code == 200
    directory = media.document_dir()
    (old,) = directory.glob("*.png")
    original = Path.unlink

    def locked(path, *args, **kwargs):
        if path == old:
            raise PermissionError("Datei gesperrt")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", locked)
    response = upload(client, pump, png)
    assert response.status_code == 200
    assert old.name in caplog.text
    (new,) = set(directory.glob("*.png")) - {old}
    image_id = response.json["image"]["id"]
    db.session.expire_all()
    assert db.session.get(persistence.ComponentImage, image_id).storage_name == new.name
    with client.get(f"{BASE}/component-images/{image_id}") as picture:
        assert picture.status_code == 200 and picture.data == new.read_bytes()


def test_failed_replacement_preserves_old_picture(client, pump, png, monkeypatch):
    image_id = upload(client, pump, png).json["image"]["id"]
    directory = media.document_dir()
    (old,) = directory.glob("*.png")
    failure = Mock(side_effect=SQLAlchemyError("Test"))
    monkeypatch.setattr(db.session, "commit", failure)
    assert upload(client, pump, png).status_code == 400
    failure.assert_called_once()
    assert list(directory.glob("*.png")) == [old]
    assert db.session.get(persistence.ComponentImage, image_id).storage_name == old.name


def test_storage_failure_leaves_no_partial_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HARDWARE_DOCUMENT_DIR", str(tmp_path))
    real_open = Path.open

    class Interrupted:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.file.close()

        def write(self, data):
            self.file.write(data[:2])
            raise OSError("Kein Speicherplatz")

    def interrupted(path, mode):
        target = Interrupted()
        target.file = real_open(path, mode)
        return target

    monkeypatch.setattr(Path, "open", interrupted)
    with pytest.raises(OSError, match="Speicherplatz"):
        media.store(b"contents", ".pdf")
    assert not list(tmp_path.iterdir())


def test_independent_hardware_jobs(client, monkeypatch):
    names = {}
    for name in ("Nord", "Süd"):
        system = client.post(BASE + "/systems", json={"name": name}).json
        names[system["id"]] = name
        response = client.post(
            f"{BASE}/systems/{system['id']}/components",
            json={"name": "Pumpe " + name, "specifications": {"Modell": name}},
        )
        assert response.status_code == 201
    calls = []
    monkeypatch.setattr(rag, "embedding", lambda text: [0.1])
    monkeypatch.setattr(rag, "ensure_collection", lambda *args: None)

    def write(method, path, data, collection):
        assert method == "PUT" and collection == rag.hardware_collection()
        calls.append(data["points"][0]["payload"])

    monkeypatch.setattr(rag, "qdrant", write)
    assert rag.hardware_index_batch(limit=1) == 1
    assert rag.hardware_index_batch() == 1
    assert rag.hardware_index_batch() == 0
    assert {row["system_id"]: row["name"] for row in calls} == names
    for row in calls:
        assert "Pumpe " + row["name"] in row["text"]
        assert row["text"].count("Pumpe") == 1
