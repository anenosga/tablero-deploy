"""Servidor del tablero de Agneex Activa.

Reemplaza lo que claude.ai da a un artifact: hosting de las páginas, base de
datos por documentos (solo para el dueño), archivos adjuntos y descarga.

Autenticación: el servidor NO guarda contraseñas. Confía en la cabecera
X-Forwarded-User que pone el proxy de delante (Caddy con basicauth, u
oauth2-proxy con Microsoft Entra ID). Por eso el puerto de la app no se publica.
"""
import json
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clientes
from app.modelos import Archivo, Documento, Pagina, Publicado, ahora, migrar, sesion
from app.permisos import (
    AUTH_MODE,
    AVANCE,
    CONFIDENCIAL,
    PROG_OK,
    RESTRINGIDO,
    Acceso,
    E,
    L,
    acceso,
    anotar,
    clase_archivo,
    clase_doc,
    clase_pdf,
    usuario,
)

DATA_DIR = Path(os.environ.get("DATA_DIR", "./archivos"))
PREFIJO = os.environ.get("PREFIJO", "" if AUTH_MODE == "dev" else "falta")  # la ruta que quita el proxy: /tablero
if not re.fullmatch(r"(/[A-Za-z0-9_\-]+)*", PREFIJO):
    # con un prefijo equivocado, la política de seguridad dejaría a las páginas sin conexión
    raise SystemExit("PREFIJO: ponga la ruta del proxy, por ejemplo /tablero (o vacío). Está en compose.yaml.")
MAX_DOC = 1_000_000        # bytes por documento JSON
MAX_PAGINA = 5_000_000     # bytes por página HTML
MAX_ASSET = 25_000_000     # bytes por archivo adjunto
PAGINAS = ("tablero", "taller")
RUTA_OK = re.compile(r"^[A-Za-z0-9_\-]+(/[A-Za-z0-9_\-.]+)*$")
PDF_OK = re.compile(r"^(documentos|guiones)/[A-Za-z0-9][A-Za-z0-9._\-]*\.pdf$")
HOST_OK = re.compile(r"^[A-Za-z0-9.\-]+(:\d+)?$")
SHIM = (Path(__file__).parent / "static" / "shim.js").read_text(encoding="utf-8")

migrar()
DATA_DIR.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Tablero Agneex Activa", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(clientes.router)


@app.middleware("http")
async def mismo_origen(request: Request, seguir):
    """Otra página web no puede hacer cambios con la sesión de quien la abre. Los scripts no mandan Origin."""
    origen = request.headers.get("origin")
    if origen and request.method not in ("GET", "HEAD", "OPTIONS") and \
            urlsplit(origen).netloc != request.headers.get("host"):
        return JSONResponse({"error": "Petición de otro sitio", "code": "unavailable"}, status_code=403)
    return await seguir(request)


def ruta_valida(ruta: str) -> str:
    if not RUTA_OK.match(ruta) or ".." in ruta or len(ruta) > 255:
        raise HTTPException(400, "Ruta no válida")
    return ruta


@app.get("/health")
def health():
    return {"ok": True}


# ---------------------------------------------------------------- páginas
@app.put("/api/p/{prog}/pagina/{nombre}")
async def publicar(prog: str, nombre: str, request: Request,
                   u: str = Depends(usuario), s: Session = Depends(sesion)):
    """Sustituye a «publicar con Artifact»: sube el tablero.html o el taller.html."""
    if nombre not in PAGINAS:
        raise HTTPException(400, "La página es tablero o taller")
    cuerpo = await request.body()
    if not cuerpo or len(cuerpo) > MAX_PAGINA:
        raise HTTPException(413, "Página vacía o demasiado grande")
    acceso(s, prog, u).exigir(E, CONFIDENCIAL, f"pagina/{nombre}")
    fila = s.get(Pagina, (prog, nombre))
    html = cuerpo.decode("utf-8")
    if fila is None:
        s.add(Pagina(programa=prog, nombre=nombre, html=html, actualizado=ahora()))
    else:
        fila.html, fila.actualizado = html, ahora()
    anotar(s, u, "publicar", prog, f"pagina/{nombre}")
    s.commit()  # republicar NO toca los documentos: lo marcado se conserva
    return {"ok": True, "url": f"p/{prog}/" if nombre == "tablero" else f"p/{prog}/taller/"}


def politica(prog: str, host: str) -> str:
    """La página de un cliente solo puede pedir datos de ese cliente, aunque quien la abre tenga acceso a otros."""
    propio = f"{host}{PREFIJO}" if HOST_OK.match(host) else "'none'"
    cdn = "https://cdnjs.cloudflare.com"  # de ahí cargan las páginas PDF.js y el lector de Excel
    return (f"connect-src {propio}/api/p/{prog}/ {propio}/p/{prog}/ {cdn} blob: data:; "
            f"script-src 'unsafe-inline' {cdn} blob:; worker-src blob: {cdn}; "
            "frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def servir(prog: str, nombre: str, request: Request, u: str, s: Session):
    acceso(s, prog, u).exigir(L, CONFIDENCIAL, f"pagina/{nombre}")
    fila = s.get(Pagina, (prog, nombre))
    if fila is None:
        raise HTTPException(404, "Esa página no se ha publicado")
    inyeccion = f"<script>\n{SHIM}\n</script>"
    html = fila.html
    i = html.find("<script")
    html = html[:i] + inyeccion + html[i:] if i >= 0 else html + inyeccion
    return HTMLResponse(html, headers={"Content-Security-Policy": politica(prog, request.headers.get("host", "")),
                                       "Cache-Control": "no-store",
                                       "X-Content-Type-Options": "nosniff",
                                       "Referrer-Policy": "no-referrer"})


@app.get("/p/{prog}")
def con_barra(prog: str):
    """Sin la barra final, los enlaces relativos de la página (documentos/…) apuntarían a otra parte.
    La dirección es relativa porque el prefijo (/tablero) solo lo conoce el proxy."""
    if not PROG_OK.match(prog):
        raise HTTPException(400, "Nombre de programa no válido (minúsculas, números y guiones)")
    return RedirectResponse(f"{prog}/")


@app.get("/p/{prog}/", response_class=HTMLResponse)
def ver_tablero(prog: str, request: Request, u: str = Depends(usuario), s: Session = Depends(sesion)):
    return servir(prog, "tablero", request, u, s)


@app.get("/p/{prog}/taller", response_class=HTMLResponse)
@app.get("/p/{prog}/taller/", response_class=HTMLResponse)
def ver_taller(prog: str, request: Request, u: str = Depends(usuario), s: Session = Depends(sesion)):
    return servir(prog, "taller", request, u, s)


# ------------------------------------------------------------- documentos
def datos_para(a: Acceso, f: Documento) -> dict:
    """Un área de una o dos personas las delata: fuera del equipo del cliente se ve solo el total."""
    if f.ruta == "formulario/areas" and not a.puede(E, AVANCE):
        return {k: f.datos[k] for k in ("esquema", "actualizado", "participantes") if k in f.datos}
    return f.datos


def fila_doc(a: Acceso, f: Documento) -> dict:
    return {"id": f.ruta.rsplit("/", 1)[-1], "ruta": f.ruta, "data": datos_para(a, f), "rev": f.rev}


@app.get("/api/p/{prog}/permisos")
def permisos(prog: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    a = acceso(s, prog, u)
    return {"escribe": a.puede(E, CONFIDENCIAL), "personas": a.puede(L, RESTRINGIDO)}


@app.get("/api/p/{prog}/doc/{ruta:path}")
def leer_doc(prog: str, ruta: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    a = acceso(s, prog, u)
    a.exigir(L, clase_doc(ruta_valida(ruta)), ruta)
    f = s.get(Documento, (prog, ruta))
    return {"exists": f is not None, "id": ruta.rsplit("/", 1)[-1],
            "data": datos_para(a, f) if f else None, "rev": f.rev if f else 0}


@app.put("/api/p/{prog}/doc/{ruta:path}")
async def escribir_doc(prog: str, ruta: str, request: Request,
                       u: str = Depends(usuario), s: Session = Depends(sesion)):
    acceso(s, prog, u).exigir(E, clase_doc(ruta_valida(ruta)), ruta)
    crudo = await request.body()
    if len(crudo) > MAX_DOC:
        raise HTTPException(413, "Documento demasiado grande")
    try:
        datos = json.loads(crudo)
    except ValueError:
        raise HTTPException(400, "JSON no válido") from None
    if not isinstance(datos, dict):
        raise HTTPException(400, "El documento debe ser un objeto JSON")
    f = s.get(Documento, (prog, ruta))
    if f is None:
        s.add(Documento(programa=prog, ruta=ruta, datos=datos, rev=1, actualizado=ahora()))
    else:
        f.datos, f.rev, f.actualizado = datos, f.rev + 1, ahora()
    anotar(s, u, E, prog, ruta)
    s.commit()
    return {"ok": True}


@app.delete("/api/p/{prog}/doc/{ruta:path}")
def borrar_doc(prog: str, ruta: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    acceso(s, prog, u).exigir(E, clase_doc(ruta_valida(ruta)), ruta)
    f = s.get(Documento, (prog, ruta))
    if f:
        s.delete(f)
        anotar(s, u, "borrar", prog, ruta)
        s.commit()
    return {"ok": True}


@app.get("/api/p/{prog}/col/{col}")
def leer_col(prog: str, col: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    a = acceso(s, prog, u)
    ruta_valida(col)
    filas = s.scalars(select(Documento).where(
        Documento.programa == prog,
        Documento.ruta.startswith(col + "/", autoescape=True)).order_by(Documento.ruta)).all()
    # SQLite no distingue mayúsculas al comparar: aquí se exige el prefijo exacto
    filas = [f for f in filas if f.ruta.startswith(col + "/") and "/" not in f.ruta[len(col) + 1:]]
    # el permiso se mira en cada fila, no en el nombre de la colección
    visibles = [f for f in filas if a.puede(L, clase_doc(f.ruta))]
    if any(clase_doc(f.ruta) == RESTRINGIDO for f in visibles):
        a.exigir(L, RESTRINGIDO, f"{col}/*")
    return {"docs": [fila_doc(a, f) for f in visibles]}


# --------------------------------------------------------------- archivos
def guardar_archivo(s: Session, prog: str, nombre: str, tipo: str | None, contenido: bytes) -> str:
    aid = uuid.uuid4().hex
    destino = DATA_DIR / prog
    destino.mkdir(parents=True, exist_ok=True)
    (destino / aid).write_bytes(contenido)
    s.add(Archivo(id=aid, programa=prog, nombre=nombre[:255], tipo=(tipo or "application/octet-stream")[:100],
                  bytes=len(contenido), creado=ahora()))
    return aid


def entregar(f: Archivo) -> FileResponse:
    """Solo un PDF de verdad se abre en el navegador; lo demás se descarga, para que un archivo subido no corra
    como página con la sesión de quien lo abre."""
    ruta = DATA_DIR / f.programa / f.id
    if not ruta.is_file():
        raise HTTPException(404, "El archivo no está en el servidor")
    with ruta.open("rb") as h:
        pdf = h.read(5) == b"%PDF-"
    return FileResponse(ruta, media_type="application/pdf" if pdf else "application/octet-stream", filename=f.nombre,
                        content_disposition_type="inline" if pdf else "attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@app.post("/api/p/{prog}/assets")
async def subir(prog: str, archivo: UploadFile, u: str = Depends(usuario),
                s: Session = Depends(sesion)):
    acceso(s, prog, u).exigir(E, RESTRINGIDO, "archivos")
    contenido = await archivo.read(MAX_ASSET + 1)
    if len(contenido) > MAX_ASSET:
        raise HTTPException(413, "Archivo demasiado grande")
    aid = guardar_archivo(s, prog, archivo.filename or "archivo", archivo.content_type, contenido)
    anotar(s, u, "subir", prog, f"archivos/{aid}")
    s.commit()
    return {"id": aid}


@app.get("/api/p/{prog}/assets/{aid}")
def bajar(prog: str, aid: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    a = acceso(s, prog, u)
    f = s.get(Archivo, aid)
    if f is None or f.programa != prog or not re.fullmatch(r"[0-9a-f]{32}", aid):
        raise HTTPException(404, "No existe")
    a.exigir(L, clase_archivo(s, f), f"archivos/{aid}")
    return entregar(f)


@app.put("/api/p/{prog}/publicado/{ruta:path}")
async def publicar_pdf(prog: str, ruta: str, request: Request,
                       u: str = Depends(usuario), s: Session = Depends(sesion)):
    """Sube un PDF con la ruta con que lo enlaza la página (línea PUBLICAR_ARCHIVO del plugin)."""
    a = acceso(s, prog, u)
    if not PDF_OK.match(ruta) or len(ruta) > 255:
        raise HTTPException(400, "La ruta es documentos/<nombre>.pdf o guiones/<nombre>.pdf")
    a.exigir(E, clase_pdf(ruta), ruta)
    contenido = await request.body()
    if len(contenido) > MAX_ASSET:
        raise HTTPException(413, "Archivo demasiado grande")
    if not contenido.startswith(b"%PDF-"):
        raise HTTPException(400, "El archivo no es un PDF")
    aid = guardar_archivo(s, prog, ruta.rsplit("/", 1)[-1], "application/pdf", contenido)
    fila, viejo = s.get(Publicado, (prog, ruta)), None
    if fila is None:
        s.add(Publicado(programa=prog, ruta=ruta, archivo=aid, actualizado=ahora()))
    else:
        viejo = s.get(Archivo, fila.archivo)
        fila.archivo, fila.actualizado = aid, ahora()
        if viejo:
            s.delete(viejo)
    anotar(s, u, "publicar", prog, ruta)
    s.commit()
    if viejo:  # el archivo se borra después de confirmar: si algo falla antes, el anterior sigue sirviendo
        (DATA_DIR / prog / viejo.id).unlink(missing_ok=True)
    return {"ok": True, "url": f"p/{prog}/{ruta}"}


@app.get("/p/{prog}/{carpeta}/{nombre}")
def ver_pdf(prog: str, carpeta: str, nombre: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    ruta = f"{carpeta}/{nombre}"
    a = acceso(s, prog, u)
    if not PDF_OK.match(ruta):
        raise HTTPException(404, "No existe")
    a.exigir(L, clase_pdf(ruta), ruta)
    fila = s.get(Publicado, (prog, ruta))
    f = s.get(Archivo, fila.archivo) if fila else None
    if f is None:
        raise HTTPException(404, "Ese archivo no se ha publicado")
    return entregar(f)


@app.exception_handler(HTTPException)
async def errores(_: Request, e: HTTPException):
    codigo = getattr(e, "codigo", {401: "unauthenticated", 404: "not-found"}.get(e.status_code, "unavailable"))
    return JSONResponse({"error": e.detail, "code": codigo}, status_code=e.status_code)
