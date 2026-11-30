"""Prüft die echte PDF-/Bildaufbereitung mit temporären Dateien."""
from types import SimpleNamespace
from backend.app.modules.hardware.application.component_images import candidates

def test_document_candidates_render_images_and_pdf(tmp_path,png):
    import fitz
    (tmp_path/"image.png").write_bytes(png)
    with fitz.open() as pdf:
        for _ in range(8):pdf.new_page()
        pdf.save(tmp_path/"manual.pdf")
    docs=[SimpleNamespace(storage_name="image.png",filename="Foto",mime_type="image/png"),
          SimpleNamespace(storage_name="manual.pdf",filename="Anleitung",mime_type="application/pdf")]
    result=candidates(docs,tmp_path)
    assert len(result)==7 and "Seite 6" in result[-1][0]

