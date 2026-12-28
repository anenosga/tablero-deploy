"""Clientes, equipo, permisos por perfil y bitácora."""
from itertools import count

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app import permisos
from app.main import app

c = TestClient(app)
CON, OTRO, JEFA, ADMIN, MIRA = ({"X-Forwarded-User": f"{n}@ejemplo.test"}
                                for n in ("usuario", "otra", "jefa", "admin", "mira"))
NADIE = {"X-Forwarded-User": "desconocida@ejemplo.test"}
numeros = count(1)


@pytest.fixture
def prog():
    """Un cliente nuevo con un documento de cada clase, un lector y dos PDF."""
    p = f"cliente-{next(numeros)}"
    r = c.post("/api/clientes", json={"nombre": f"Cliente {p}", "codigo": p, "consultor": "Usuario@ejemplo.test "},
               headers=JEFA)
    assert r.status_code == 201, r.text
    r = c.put(f"/api/clientes/{p}/equipo/mira@ejemplo.test", json={"rol": "lectura"}, headers=JEFA)
    assert r.status_code == 200
    c.put(f"/api/p/{p}/pagina/tablero", content="<script>1</script>", headers=CON)
    for ruta, datos in {
        "estado/contrato": {"tareas": {"contrato-1": {"fecha": "2026-11-05"}, "contrato-2": {"fecha": "2026-11-09"}}},
        "formulario/areas": {"participantes": 1, "porArea": [{"area": "Nómina", "n": 1}], "respuestas": {"7": {}}},
        "solicitudes/s1": {"tipo": "datos"}, "programa/ficha": {"x": 1}, "contactos/gerencia": {"nombre": "X"},
        "programa/inventado": {"x": 1},
    }.items():
        assert c.put(f"/api/p/{p}/doc/{ruta}", json=datos, headers=CON).status_code == 200
    for pdf in ("CT-x-v1", "S1-x-v1", "ZZ-x-v1"):
        c.put(f"/api/p/{p}/publicado/documentos/{pdf}.pdf", content=b"%PDF-1", headers=CON)
    return p


# qué ve cada perfil: avance, confidencial, contrato, restringido
VE = [(CON, 1, 1, 1, 1), (JEFA, 1, 1, 1, 0), (ADMIN, 1, 0, 0, 0), (MIRA, 1, 0, 0, 0), (OTRO, 0, 0, 0, 0),
      (NADIE, 0, 0, 0, 0)]


@pytest.mark.parametrize("quien,avance,confidencial,contrato,restringido", VE)
def test_lo_que_ve_cada_perfil(prog, quien, avance, confidencial, contrato, restringido):
    api = f"/api/p/{prog}"
    for ruta, ok in ((f"{api}/doc/estado/contrato", avance), (f"{api}/doc/solicitudes/s1", confidencial),
                     (f"/p/{prog}/", confidencial), (f"/p/{prog}/documentos/S1-x-v1.pdf", confidencial),
                     (f"/p/{prog}/documentos/CT-x-v1.pdf", contrato),
                     (f"/p/{prog}/documentos/ZZ-x-v1.pdf", restringido),
                     (f"{api}/doc/programa/ficha", restringido), (f"{api}/doc/programa/inventado", restringido)):
        assert c.get(ruta, headers=quien).status_code == (200 if ok else 403), ruta
    r = c.get(f"{api}/col/contactos", headers=quien)
    assert len(r.json().get("docs", [])) == restringido


@pytest.mark.parametrize("quien", [JEFA, ADMIN, MIRA, OTRO, NADIE])
def test_solo_el_consultor_escribe(prog, quien):
    api = f"/api/p/{prog}"
    archivo = {"archivo": ("a.pdf", b"%PDF-", "application/pdf")}
    assert c.put(f"{api}/doc/estado/contrato", json={}, headers=quien).status_code == 403
    assert c.delete(f"{api}/doc/estado/contrato", headers=quien).status_code == 403
    assert c.put(f"{api}/pagina/tablero", content="x", headers=quien).status_code == 403
    assert c.put(f"{api}/publicado/documentos/CT-x-v1.pdf", content=b"%PDF-2", headers=quien).status_code == 403
    assert c.post(f"{api}/assets", files=archivo, headers=quien).status_code == 403


def test_gerencia_abre_el_contrato_firmado_y_no_otras_pruebas(prog):
    ids = [c.post(f"/api/p/{prog}/assets", files={"archivo": ("a.pdf", b"%PDF-", "application/pdf")},
                  headers=CON).json()["id"] for _ in range(2)]
    c.put(f"/api/p/{prog}/doc/pruebas/contrato-4", json={"assetId": ids[0]}, headers=CON)
    assert [c.get(f"/api/p/{prog}/assets/{i}", headers=JEFA).status_code for i in ids] == [200, 403]


def test_las_areas_se_ven_completas_solo_en_el_equipo(prog):
    ruta = f"/api/p/{prog}/doc/formulario/areas"
    assert c.get(ruta, headers=CON).json()["data"]["porArea"]
    for quien in (JEFA, ADMIN, MIRA):
        assert c.get(ruta, headers=quien).json()["data"] == {"participantes": 1}
        assert c.get(f"/api/p/{prog}/col/formulario", headers=quien).json()["docs"][0]["data"] == {"participantes": 1}


def test_lista_de_clientes(prog):
    def fila(quien):
        return next((x for x in c.get("/api/clientes", headers=quien).json()["clientes"] if x["codigo"] == prog), None)
    assert fila(CON)["avance"] == [{"actividad": "contrato", "tareas": 2, "ultima": "2026-11-09"}]
    assert "equipo" not in fila(CON) and len(fila(ADMIN)["equipo"]) == 2
    assert fila(JEFA)["paginas"] == ["tablero"] and fila(MIRA)["paginas"] == []
    assert fila(OTRO) is None and fila(NADIE) is None


def test_crear_cliente_valida():
    base = {"nombre": "Uno", "codigo": "uno-co", "consultor": "usuario@ejemplo.test"}
    for quien in (CON, MIRA, NADIE):
        assert c.post("/api/clientes", json=base, headers=quien).status_code == 403
    for cambio in ({"codigo": "Uno Co"}, {"codigo": "../x"}, {"nombre": "  "}, {"consultor": "mira@ejemplo.test"},
                   {"consultor": "nadie@ejemplo.test"}):
        assert c.post("/api/clientes", json={**base, **cambio}, headers=ADMIN).status_code == 400, cambio
    assert c.post("/api/clientes", json=base, headers=ADMIN).status_code == 201
    assert c.post("/api/clientes", json=base, headers=ADMIN).status_code == 409
    # publicar ya no crea clientes, y no se sabe si un cliente ajeno existe
    assert c.put("/api/p/no-existe/pagina/tablero", content="x", headers=CON).status_code == 403
    assert c.get("/api/p/no-existe/doc/estado/a", headers=OTRO).json() == \
        c.get("/api/p/uno-co/doc/estado/a", headers=OTRO).json()


def test_equipo(prog):
    eq = f"/api/clientes/{prog}/equipo"
    assert c.put(f"{eq}/otra@ejemplo.test", json={"rol": "consultor"}, headers=CON).status_code == 403
    assert c.put(f"{eq}/otra@ejemplo.test", json={"rol": "gerencia"}, headers=JEFA).status_code == 400
    assert c.put(f"{eq}/mira@ejemplo.test", json={"rol": "consultor"}, headers=JEFA).status_code == 400
    assert c.delete(f"{eq}/usuario@ejemplo.test", headers=JEFA).status_code == 409  # el único consultor
    assert c.put(f"{eq}/otra@ejemplo.test", json={"rol": "consultor"}, headers=ADMIN).status_code == 200
    assert c.get(f"/api/p/{prog}/doc/programa/ficha", headers=OTRO).status_code == 200
    assert c.delete(f"{eq}/usuario@ejemplo.test", headers=JEFA).status_code == 200
    assert c.get(f"/api/p/{prog}/doc/estado/contrato", headers=CON).status_code == 403
    assert c.delete(f"{eq}/usuario@ejemplo.test", headers=JEFA).status_code == 404


def test_quitar_el_perfil_quita_el_acceso(prog, monkeypatch):
    monkeypatch.setitem(permisos.ROLES, "usuario@ejemplo.test", frozenset({"lectura"}))
    assert c.get(f"/api/p/{prog}/doc/estado/contrato", headers=CON).status_code == 403


def test_bitacora(prog):
    url = f"/api/clientes/{prog}/bitacora"
    for _ in range(3):
        c.get(f"/api/p/{prog}/doc/programa/ficha", headers=CON)
        c.get(f"/api/p/{prog}/doc/programa/ficha", headers=ADMIN)
    c.get(f"/api/p/{prog}/doc/estado/contrato", headers=CON)
    filas = c.get(url, headers=ADMIN).json()["filas"]
    ficha = [(f["persona"].split("@")[0], f["accion"]) for f in filas if f["ruta"] == "programa/ficha"]
    assert sorted(ficha) == [("admin", "negado"), ("usuario", "escribir"), ("usuario", "leer")]  # una vez por hora
    assert not [f for f in filas if f["ruta"] == "estado/contrato" and f["accion"] == "leer"]
    assert {"crear cliente", "asignar consultor", "asignar lectura", "publicar"} <= {f["accion"] for f in filas}
    assert c.get(url, headers=CON).status_code == 403
    for metodo in ("delete", "put", "post"):
        assert getattr(c, metodo)(url, headers=ADMIN).status_code == 405


def test_otro_sitio_no_puede_cambiar_nada(prog):
    ruta = f"/api/p/{prog}/doc/estado/contrato"
    for origen, espera in (("http://otro.test", 403), ("null", 403), ("http://testserver", 200)):
        assert c.put(ruta, json={}, headers={**CON, "Origin": origen}).status_code == espera


def test_la_pagina_solo_habla_con_su_cliente(prog):
    csp = c.get(f"/p/{prog}/", headers=CON).headers["content-security-policy"]
    assert f"connect-src testserver/tablero/api/p/{prog}/ testserver/tablero/p/{prog}/ " in csp
    assert c.get("/", headers=CON).headers["x-frame-options"] == "DENY"
    assert c.get("/panel/panel.js").status_code == 200 and c.get("/panel/otro.js").status_code == 404


def test_perfil_mal_escrito_no_arranca():
    assert permisos.leer_roles("A@x.test=gerencia+consultor")["a@x.test"] == {"gerencia", "consultor"}
    for malo in ("a@x.test=jefe", "a@x.test", "=consultor"):
        with pytest.raises(SystemExit):
            permisos.leer_roles(malo)


def test_migra_una_base_de_la_version_0_1(tmp_path):
    """La base que ya está en el servidor no tiene historia de migraciones."""
    motor = sa.create_engine(f"sqlite:///{tmp_path}/vieja.db")
    cfg = Config()
    cfg.set_main_option("script_location", "app/migraciones")
    with motor.begin() as con:
        cfg.attributes["connection"] = con
        con.execute(sa.text("CREATE TABLE programas (id VARCHAR(64) PRIMARY KEY, dueno VARCHAR(255) NOT NULL, "
                            "creado TIMESTAMP NOT NULL)"))
        con.execute(sa.text("INSERT INTO programas VALUES ('demo-co', 'ana', '2026-11-01 00:00:00')"))
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        miembros = con.execute(sa.text("SELECT programa, persona, rol FROM miembros")).all()
        assert miembros == [("demo-co", "ana", "consultor")]
        assert con.execute(sa.text("SELECT nombre, dueno FROM programas")).all() == [("demo-co", "ana")]
        # la versión 0.1 sigue pudiendo escribir sobre la base migrada
        con.execute(sa.text("INSERT INTO programas (id, dueno, creado) VALUES ('b', 'ana', '2026-11-01 00:00:00')"))
