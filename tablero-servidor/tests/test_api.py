import os
import tempfile

d = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{d}/t.db")  # en CI llega la de Postgres
os.environ["DATA_DIR"] = f"{d}/archivos"
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)
ENR = {"X-Forwarded-User": "usuario@ejemplo.test"}
OTRO = {"X-Forwarded-User": "otra@ejemplo.test"}
HTML = "<html><body><script>var x=1</script></body></html>"


def publicar(h=ENR, prog="demo-co"):
    return c.put(f"/api/p/{prog}/pagina/tablero", content=HTML, headers=h)


def test_sin_sesion_es_401():
    assert c.get("/p/demo-co/").status_code == 401
    assert publicar({}).status_code == 401


def test_publicar_y_ver_inyecta_shim():
    assert publicar().json()["ok"]
    r = c.get("/p/demo-co/", headers=ENR)
    assert r.status_code == 200
    assert "window.claude.use" in r.text and r.text.index("window.claude") < r.text.index("var x=1")
    assert c.get("/p/demo-co", headers=ENR).status_code == 200  # sin barra final
    assert c.get("/p/demo-co/taller/", headers=ENR).status_code == 404  # no publicado


def test_solo_el_dueno():
    publicar()
    for m, u in (("get", "/p/demo-co/"), ("get", "/api/p/demo-co/doc/estado/a"),
                 ("get", "/api/p/demo-co/col/estado")):
        r = getattr(c, m)(u, headers=OTRO)
        assert r.status_code == 403 and r.json()["code"] == "revoked"
    assert c.put("/api/p/demo-co/doc/estado/a", json={"x": 1}, headers=OTRO).status_code == 403
    assert publicar(OTRO).status_code == 403  # no se puede pisar el programa de otro


def test_documentos_y_colecciones():
    publicar()
    u = "/api/p/demo-co/doc/"
    assert c.get(u + "estado/a1", headers=ENR).json()["exists"] is False
    assert c.put(u + "estado/a1", json={"ok": True}, headers=ENR).status_code == 200
    assert c.put(u + "estado/a1", json={"ok": False}, headers=ENR).status_code == 200
    c.put(u + "estado/a2", json={"n": 2}, headers=ENR)
    c.put(u + "programa/ficha", json={"k": 1}, headers=ENR)
    g = c.get(u + "estado/a1", headers=ENR).json()
    assert g == {"exists": True, "id": "a1", "data": {"ok": False}, "rev": 2}
    col = c.get("/api/p/demo-co/col/estado", headers=ENR).json()["docs"]
    assert [d["id"] for d in col] == ["a1", "a2"]  # no mezcla programa/ficha
    assert c.delete(u + "estado/a2", headers=ENR).status_code == 200
    assert len(c.get("/api/p/demo-co/col/estado", headers=ENR).json()["docs"]) == 1


def test_republicar_conserva_lo_marcado():
    publicar()
    c.put("/api/p/demo-co/doc/estado/x", json={"v": 1}, headers=ENR)
    publicar()
    assert c.get("/api/p/demo-co/doc/estado/x", headers=ENR).json()["data"] == {"v": 1}


def test_validaciones():
    publicar()
    h = ENR
    assert c.put("/api/p/demo-co/doc/estado/a", content="no json", headers=h).status_code == 400
    assert c.put("/api/p/demo-co/doc/estado/a", json=[1], headers=h).status_code == 400
    assert c.get("/api/p/demo-co/doc/estado/..%2f..%2fx", headers=h).status_code in (400, 404)
    assert c.put("/api/p/Mal_Nombre/pagina/tablero", content=HTML, headers=h).status_code == 400
    assert c.put("/api/p/demo-co/pagina/otra", content=HTML, headers=h).status_code == 400
    assert c.put("/api/p/demo-co/doc/estado/a", content=b"{" + b"1" * 2_000_000, headers=h).status_code == 413


def test_archivos():
    publicar()
    r = c.post("/api/p/demo-co/assets", files={"archivo": ("prueba.pdf", b"%PDF-1", "application/pdf")}, headers=ENR)
    aid = r.json()["id"]
    g = c.get(f"/api/p/demo-co/assets/{aid}", headers=ENR)
    assert g.status_code == 200 and g.content == b"%PDF-1"
    assert c.get(f"/api/p/demo-co/assets/{aid}", headers=OTRO).status_code == 403
    assert c.get("/api/p/demo-co/assets/../../etc/passwd", headers=ENR).status_code in (404, 400)


def test_sin_barra_final_redirige_con_ruta_relativa():
    r = c.get("/p/demo-co", headers=ENR, follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "demo-co/"  # sirve con cualquier prefijo del proxy


def test_coleccion_no_acepta_comodines():
    publicar()
    c.put("/api/p/demo-co/doc/contactos/gerencia", json={"nombre": "X"}, headers=ENR)
    for col in ("contacto_", "_________", "CONTACTOS"):
        assert c.get(f"/api/p/demo-co/col/{col}", headers=ENR).json()["docs"] == [], col
    assert len(c.get("/api/p/demo-co/col/contactos", headers=ENR).json()["docs"]) == 1


def test_solo_un_pdf_se_abre_en_el_navegador():
    publicar()
    for nombre, tipo, cuerpo, modo in (("a.pdf", "application/pdf", b"%PDF-1.7", "inline"),
                                       ("a.pdf", "application/pdf", b"<script>1</script>", "attachment"),
                                       ("a.html", "text/html", b"<html>", "attachment")):
        aid = c.post("/api/p/demo-co/assets", files={"archivo": (nombre, cuerpo, tipo)}, headers=ENR).json()["id"]
        r = c.get(f"/api/p/demo-co/assets/{aid}", headers=ENR)
        assert r.headers["content-disposition"].startswith(modo) and r.headers["x-content-type-options"] == "nosniff"
        assert ("pdf" in r.headers["content-type"]) == (modo == "inline")


def test_pdf_publicado_junto_a_la_pagina():
    publicar()
    sube, ve = "/api/p/demo-co/publicado/documentos/CT-demo-co-v1.pdf", "/p/demo-co/documentos/CT-demo-co-v1.pdf"
    assert c.get(ve, headers=ENR).status_code == 404
    assert c.put(sube, content=b"%PDF-uno", headers=ENR).json()["url"] == ve[1:]
    assert c.put(sube, content=b"%PDF-dos", headers=ENR).status_code == 200  # la misma ruta se reemplaza
    r = c.get(ve, headers=ENR)
    assert r.content == b"%PDF-dos" and r.headers["content-disposition"].startswith("inline")
    assert c.get(ve, headers=OTRO).status_code == 403
    assert c.put(sube, content=b"%PDF-x", headers=OTRO).status_code == 403
    assert c.put(sube, content=b"<html>", headers=ENR).status_code == 400
    for mala in ("otra/x.pdf", "documentos/x.docx", "documentos/a/b.pdf", "documentos/.pdf"):
        assert c.put(f"/api/p/demo-co/publicado/{mala}", content=b"%PDF-1", headers=ENR).status_code == 400, mala
    assert c.get("/p/demo-co/taller/", headers=ENR).status_code == 404  # la ruta del taller no cambia
