"""Anlagenseiten und Dateiproxys mit echter Backendverarbeitung."""
from io import BytesIO
import pytest


@pytest.fixture
def hardware(client):
    system=client.post("/api/v1/hardware/systems",json={"name":"G30"}).json
    component=client.post(f"/api/v1/hardware/systems/{system['id']}/components",json={"name":"Pumpe"}).json
    return system,component


@pytest.mark.parametrize("path", ["/hardware/", "/hardware/erstellen/", "/hardware/admin/"])
def test_hardware_pages(front,http_backend,path):
    assert front.test_client().get(path).status_code==200


def test_hardware_detail_edit_and_json_proxy(front,http_backend,hardware):
    system,_=hardware;client=front.test_client()
    assert client.get(f"/hardware/{system['id']}/").status_code==200
    assert client.get(f"/hardware/{system['id']}/bearbeiten/").status_code==200
    assert client.get("/hardware/99999/").status_code==404
    assert client.get("/hardware/99999/bearbeiten/").status_code==404
    assert client.put(f"/hardware/api/systems/{system['id']}",json={"name":"G40"}).json["name"]=="G40"


def test_hardware_upload_proxies_and_downloads(front,http_backend,hardware,png):
    system,component=hardware;client=front.test_client()
    document=client.post(f"/hardware/api/systems/{system['id']}/documents",data={"file":(BytesIO(png),"foto.png")})
    assert document.status_code==201
    result=client.get(f"/hardware/documents/{document.json['id']}")
    assert result.data==png
    image=client.post(f"/hardware/api/components/{component['id']}/image",data={"file":(BytesIO(png),"foto.png")})
    assert image.status_code==200
    assert client.get(f"/hardware/component-images/{image.json['image']['id']}").status_code==200
    assert client.get("/hardware/documents/99999").status_code==404
    assert client.get("/hardware/component-images/99999").status_code==404


@pytest.mark.parametrize("path", ["/hardware/api/systems/1/documents", "/hardware/api/components/1/image"])
def test_upload_requires_file(front,path):
    assert front.test_client().post(path).status_code==400


@pytest.mark.parametrize("path", ["/hardware/", "/hardware/1/", "/hardware/documents/1", "/hardware/component-images/1"])
def test_hardware_backend_failure(front,monkeypatch,path):
    import requests
    def fail(*args,**kwargs):raise requests.Timeout("offline")
    monkeypatch.setattr(requests.sessions.Session,"request",fail)
    assert front.test_client().get(path).status_code==502
