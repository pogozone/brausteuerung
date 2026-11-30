"""Anlagenverwaltung, echte Datei-Uploads und Bilder gegen temporäre Datenbank."""
import base64
from io import BytesIO
import pytest
from sqlalchemy.exc import SQLAlchemyError
from backend.database import db
from backend.app.modules.hardware.api import routes

BASE="/api/v1/hardware"


@pytest.fixture
def system(client):
    response=client.post(BASE+"/systems",json={"name":"Testanlage"})
    assert response.status_code==201
    return response.json


@pytest.fixture
def component(client,system):
    response=client.post(BASE+f"/systems/{system['id']}/components",json={"name":"Pumpe","kind":"pump"})
    assert response.status_code==201
    return response.json


def test_system_and_component_crud(client,system,component):
    assert client.get(BASE+"/systems").json["systems"][0]["components"][0]["id"]==component["id"]
    assert client.put(BASE+f"/systems/{system['id']}",json={"name":"Neu"}).json["name"]=="Neu"
    assert client.put(BASE+f"/components/{component['id']}",json={"name":"Neue Pumpe"}).json["name"]=="Neue Pumpe"
    assert client.post(BASE+"/systems",json={}).status_code==400


@pytest.mark.parametrize("method,path", [("PUT","/systems/999"),("POST","/systems/999/components"),
    ("PUT","/components/999"),("POST","/components/999/image"),("GET","/component-images/999"),
    ("POST","/systems/999/documents"),("GET","/documents/999")])
def test_missing_hardware(client,method,path):
    assert client.open(BASE+path,method=method,json={"name":"x"}).status_code==404


def test_component_image_upload_replace_and_download(client,component,png,app):
    path=BASE+f"/components/{component['id']}/image"
    first=client.post(path,data={"file":(BytesIO(png),"pumpe.png")})
    assert first.status_code==200
    identifier=first.json["image"]["id"]
    old_paths=set(routes.document_dir().iterdir())
    second=client.post(path,data={"file":(BytesIO(png),"pumpe.png")})
    assert second.status_code==200
    assert not old_paths.intersection(set(routes.document_dir().iterdir()))
    image=client.get(BASE+f"/component-images/{identifier}")
    assert image.status_code==200 and image.data.startswith(b"\x89PNG")
    image.close()
    assert client.post(path).status_code==400
    assert client.post(path,data={"file":(BytesIO(b"bad"),"bad.txt")}).status_code==400


def test_inline_component_picture(client,system,png):
    result=client.post(BASE+f"/systems/{system['id']}/components",json={"name":"Ventil",
        "image_data":"data:image/png;base64,"+base64.b64encode(png).decode()})
    assert result.status_code==201 and result.json["image"]["origin"]=="Upload"


def test_document_upload_download_and_pdf(client,system,png):
    from pypdf import PdfWriter
    url=BASE+f"/systems/{system['id']}/documents"
    first=client.post(url,data={"file":(BytesIO(png),"foto.png")})
    assert first.status_code==201
    result=client.get(BASE+f"/documents/{first.json['id']}")
    assert result.data==png and result.mimetype=="image/png"
    result.close()
    pdf=BytesIO();writer=PdfWriter();writer.add_blank_page(100,100);writer.write(pdf)
    assert client.post(url,data={"file":(BytesIO(pdf.getvalue()),"manual.pdf")}).status_code==201
    assert len(client.get(BASE+"/systems").json["systems"][0]["documents"])==2


@pytest.mark.parametrize("filename,data", [("bad.exe",b"x"),("bad.png",b"not an image"),("bad.pdf",b"bad"),("empty.png",b"")])
def test_document_upload_rejects_invalid(client,system,filename,data):
    assert client.post(BASE+f"/systems/{system['id']}/documents",data={"file":(BytesIO(data),filename)}).status_code==400


def test_save_rolls_back_file_on_commit_failure(app,png,monkeypatch):
    from backend.app.modules.hardware.infrastructure.persistence.models import HardwareComponent
    item=HardwareComponent(name="test",system_id=1)
    def fail():raise SQLAlchemyError("simulated database failure")
    monkeypatch.setattr(db.session,"commit",fail)
    result=routes.save(item,{"name":"test","image_data":"data:image/png;base64,"+base64.b64encode(png).decode()},True)
    assert result[1]==400
    assert list(routes.document_dir().iterdir())==[]


def test_research_route_with_documents(client,system,monkeypatch):
    calls=[]
    monkeypatch.setattr(routes,"research",lambda data,documents,directory: calls.append((data,documents,directory)) or {"name":"Entwurf"})
    assert client.post(BASE+"/research",json={"name":"x","system_id":system["id"]}).json["draft"]["name"]=="Entwurf"
    assert calls[0][0]["system_id"]==system["id"]
    assert client.post(BASE+"/research",json={"name":"x","system_id":99999}).status_code==404
    def fail(*args):raise ValueError("bad input")
    monkeypatch.setattr(routes,"research",fail)
    assert client.post(BASE+"/research",json={"name":"x"}).status_code==400


def test_explicit_image_route(client,png,monkeypatch):
    monkeypatch.setattr(routes,"generate_image",lambda *args:png)
    result=client.post(BASE+"/generate-component-image",json={"name":"Pumpe"})
    assert base64.b64decode(result.json["image_data"].split(",",1)[1])==png
    assert client.post(BASE+"/generate-component-image",json={}).status_code==400
    def fail(*args):raise ValueError("provider failure")
    monkeypatch.setattr(routes,"generate_image",fail)
    assert client.post(BASE+"/generate-component-image",json={"name":"Pumpe"}).status_code==502
