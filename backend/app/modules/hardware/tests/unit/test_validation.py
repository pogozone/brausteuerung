"""Eingaben, Bildzuschnitte und öffentliche Quellen ohne Netzwerk prüfen."""
from io import BytesIO
from types import SimpleNamespace
import base64
import socket
import pytest
from PIL import Image
from backend.app.modules.hardware.api.routes import validate, image_bytes
from backend.app.modules.hardware.application.research import TextExtractor, public_url, fetch_source, research
from backend.app.modules.hardware.application.component_images import png_bytes, preview_sources, crop, candidates, generate_image


@pytest.mark.parametrize("data", [None, [], {}, {"name":" "}, {"name":5},
    {"name":"x","specifications":[]},{"name":"x","sources":{}},
    {"name":"x","manufacturer":5}])
def test_invalid_hardware_input(data):
    with pytest.raises(ValueError):validate(data)


def test_hardware_whitelist_and_trim():
    assert validate({"name":"  Pumpe ","kind":"pump","unknown":True},True)=={"name":"Pumpe","kind":"pump"}
    assert validate({"name":"x","kind":"pump"})=={"name":"x"}


@pytest.mark.parametrize("data", [None,b"",b"broken",b"x"*8_000_001,
    "data:image/jpeg;base64,abc","data:image/png;base64,***"])
def test_invalid_image(data):
    with pytest.raises(ValueError):image_bytes(data)


def test_image_normalization_and_preview(png):
    encoded="data:image/png;base64,"+base64.b64encode(png).decode()
    assert image_bytes(encoded).startswith(b"\x89PNG")
    assert image_bytes(png).startswith(b"\x89PNG")
    image=Image.new("RGBA",(2400,1600))
    with Image.open(BytesIO(png_bytes(image))) as normalized:
        assert normalized.mode=="RGB" and normalized.width==1200
    preview=preview_sources([("Quelle",png)])[0]
    assert preview["index"]==0 and preview["data"].startswith("data:image/png;base64,")


@pytest.mark.parametrize("index,bbox,confidence", [(None,[0,0,500,500],1),
    (2,[0,0,500,500],1),(0,[0,0,500,500],0.5),(0,None,1),
    (0,[0,0,10,10],1),(0,[-1,0,500,500],1),(0,[0,0,500],1)])
def test_crop_rejects_uncertain_or_invalid(png,index,bbox,confidence):
    assert crop([("quelle",png)],index,bbox,confidence) is None


def test_crop_real_pixels(png):
    picture=crop([("quelle",png)],0,[0,0,500,500],0.95)
    with Image.open(BytesIO(picture)) as image:assert image.size==(100,100)




def test_html_extractor():
    parser=TextExtractor();parser.feed("<p>Pumpe</p><script>hidden</script><style>hidden</style><p>Ventil</p>")
    assert " ".join(parser.parts)=="Pumpe Ventil"


@pytest.mark.parametrize("url", [None,"file:///etc/passwd","ftp://example.org","http://u:p@example.org", "https://"])
def test_source_rejects_invalid_url(url):
    with pytest.raises(ValueError):public_url(url)


@pytest.mark.parametrize("address", ["127.0.0.1","10.0.0.1","169.254.169.254","::1"])
def test_source_rejects_private_dns(monkeypatch,address):
    monkeypatch.setattr(socket,"getaddrinfo",lambda *args:[(2,1,6,"",(address,80))])
    with pytest.raises(ValueError):public_url("https://example.org")


def test_source_public_dns_and_unresolvable(monkeypatch):
    monkeypatch.setattr(socket,"getaddrinfo",lambda *args:[(2,1,6,"",("8.8.8.8",443))])
    assert public_url("https://example.org")=="https://example.org"
    def fail(*args):raise OSError("DNS error")
    monkeypatch.setattr(socket,"getaddrinfo",fail)
    with pytest.raises(ValueError):public_url("https://example.org")


@pytest.mark.parametrize("data", [{}, {"name":"x","sources":"wrong"}, {"name":"x","sources":["x"]*6},
                                    {"name":"x","specifications":[]}])
def test_research_invalid_input(data):
    with pytest.raises(ValueError):research(data)


@pytest.mark.parametrize("provider", ["unknown","openai"])
def test_image_provider_validation(monkeypatch,provider):
    monkeypatch.delenv("OPENAI_API_KEY",raising=False)
    with pytest.raises(ValueError):generate_image({"name":"Pumpe"},provider)
