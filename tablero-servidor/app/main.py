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
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import JSON, Column, DateTime, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./datos.db")
DATA_DIR = Path(os.environ.get("DATA_DIR", "./archivos"))
AUTH_MODE = os.environ.get("AUTH_MODE", "header")  # header | dev
MAX_DOC = 1_000_000        # bytes por documento JSON
MAX_PAGINA = 5_000_000     # bytes por página HTML
MAX_ASSET = 25_000_000     # bytes por archivo adjunto
PAGINAS = ("tablero", "taller")
RUTA_OK = re.compile(r"^[A-Za-z0-9_\-]+(/[A-Za-z0-9_\-.]+)*$")
PDF_OK = re.compile(r"^(documentos|guiones)/[A-Za-z0-9][A-Za-z0-9._\-]*\.pdf$")
PROG_OK = re.compile(r"^[a-z0-9][a-z0-9\-]{1,62}$")
SHIM = (Path(__file__).parent / "static" / "shim.js").read_text(encoding="utf-8")


class Base(DeclarativeBase):
    pass


class Programa(Base):
    __tablename__ = "programas"
    id = Column(String(64), primary_key=True)
    dueno = Column(String(255), nullable=False)
    creado = Column(DateTime(timezone=True), nullable=False)


class Documento(Base):
    __tablename__ = "documentos"
    programa = Column(String(64), primary_key=True)
    ruta = Column(String(255), primary_key=True)
    datos = Column(JSON, nullable=False)
    rev = Column(Integer, nullable=False, default=1)
    actualizado = Column(DateTime(timezone=True), nullable=False)


class Pagina(Base):
    __tablename__ = "paginas"
    programa = Column(String(64), primary_key=True)
    nombre = Column(String(16), primary_key=True)
    html = Column(Text, nullable=False)
    actualizado = Column(DateTime(timezone=True), nullable=False)


class Archivo(Base):
    __tablename__ = "archivos"
    id = Column(String(64), primary_key=True)
    programa = Column(String(64), nullable=False)
    nombre = Column(String(255), nullable=False)
    tipo = Column(String(100), nullable=False)
    bytes = Column(Integer, nullable=False)
    creado = Column(DateTime(timezone=True), nullable=False)


class Publicado(Base):
    """PDF que acompaña a la página (documentos/… y guiones/…): lo que claude.ai publicaba en `files`."""
    __tablename__ = "publicados"
    programa = Column(String(64), primary_key=True)
    ruta = Column(String(255), primary_key=True)
    archivo = Column(String(64), nullable=False)
    actualizado = Column(DateTime(timezone=True), nullable=False)


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Base.metadata.create_all(engine)
DATA_DIR.mkdir(parents=True, exist_ok=True)
app = FastAPI(title="Tablero Agneex Activa", docs_url=None, redoc_url=None)


def ahora():
    return datetime.now(timezone.utc)


def usuario(request: Request) -> str:
    if AUTH_MODE == "dev":
        return "dev@local"
    u = request.headers.get("X-Forwarded-Email") or request.headers.get("X-Forwarded-User")
    if not u:
        raise HTTPException(401, "Sin sesión")
    return u.strip().lower()


def sesion():
    with Session(engine) as s:
        yield s


def programa_del_dueno(s: Session, prog: str, u: str, crear: bool = False) -> Programa:
    if not PROG_OK.match(prog):
        raise HTTPException(400, "Nombre de programa no válido (minúsculas, números y guiones)")
    p = s.get(Programa, prog)
    if p is None:
        if not crear:
            raise HTTPException(404, "El programa no existe")
        p = Programa(id=prog, dueno=u, creado=ahora())
        s.add(p)
        s.flush()
    if p.dueno != u:  # mismas reglas que claude.ai: solo el dueño lee y escribe
        raise HTTPException(403, "Solo el dueño del programa puede entrar")
    return p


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
    programa_del_dueno(s, prog, u, crear=True)
    fila = s.get(Pagina, (prog, nombre))
    html = cuerpo.decode("utf-8")
    if fila is None:
        s.add(Pagina(programa=prog, nombre=nombre, html=html, actualizado=ahora()))
    else:
        fila.html, fila.actualizado = html, ahora()
    s.commit()  # republicar NO toca los documentos: lo marcado se conserva
    return {"ok": True, "url": f"p/{prog}/" if nombre == "tablero" else f"p/{prog}/taller/"}


def servir(prog: str, nombre: str, u: str, s: Session):
    programa_del_dueno(s, prog, u)
    fila = s.get(Pagina, (prog, nombre))
    if fila is None:
        raise HTTPException(404, "Esa página no se ha publicado")
    inyeccion = f"<script>\n{SHIM}\n</script>"
    html = fila.html
    i = html.find("<script")
    html = html[:i] + inyeccion + html[i:] if i >= 0 else html + inyeccion
    return HTMLResponse(html, headers={"Cache-Control": "no-store",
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
def ver_tablero(prog: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    return servir(prog, "tablero", u, s)


@app.get("/p/{prog}/taller", response_class=HTMLResponse)
@app.get("/p/{prog}/taller/", response_class=HTMLResponse)
def ver_taller(prog: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    return servir(prog, "taller", u, s)


# ------------------------------------------------------------- documentos
def fila_doc(f: Documento) -> dict:
    return {"id": f.ruta.rsplit("/", 1)[-1], "ruta": f.ruta, "data": f.datos, "rev": f.rev}


@app.get("/api/p/{prog}/doc/{ruta:path}")
def leer_doc(prog: str, ruta: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    f = s.get(Documento, (prog, ruta_valida(ruta)))
    return {"exists": f is not None, "id": ruta.rsplit("/", 1)[-1],
            "data": f.datos if f else None, "rev": f.rev if f else 0}


@app.put("/api/p/{prog}/doc/{ruta:path}")
async def escribir_doc(prog: str, ruta: str, request: Request,
                       u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    ruta_valida(ruta)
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
    s.commit()
    return {"ok": True}


@app.delete("/api/p/{prog}/doc/{ruta:path}")
def borrar_doc(prog: str, ruta: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    f = s.get(Documento, (prog, ruta_valida(ruta)))
    if f:
        s.delete(f)
        s.commit()
    return {"ok": True}


@app.get("/api/p/{prog}/col/{col}")
def leer_col(prog: str, col: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    ruta_valida(col)
    filas = s.scalars(select(Documento).where(
        Documento.programa == prog,
        Documento.ruta.startswith(col + "/", autoescape=True)).order_by(Documento.ruta)).all()
    # SQLite no distingue mayúsculas al comparar: aquí se exige el prefijo exacto
    docs = [fila_doc(f) for f in filas if f.ruta.startswith(col + "/") and "/" not in f.ruta[len(col) + 1:]]
    return {"docs": docs}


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
    programa_del_dueno(s, prog, u)
    contenido = await archivo.read(MAX_ASSET + 1)
    if len(contenido) > MAX_ASSET:
        raise HTTPException(413, "Archivo demasiado grande")
    aid = guardar_archivo(s, prog, archivo.filename or "archivo", archivo.content_type, contenido)
    s.commit()
    return {"id": aid}


@app.get("/api/p/{prog}/assets/{aid}")
def bajar(prog: str, aid: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    f = s.get(Archivo, aid)
    if f is None or f.programa != prog or not re.fullmatch(r"[0-9a-f]{32}", aid):
        raise HTTPException(404, "No existe")
    return entregar(f)


@app.put("/api/p/{prog}/publicado/{ruta:path}")
async def publicar_pdf(prog: str, ruta: str, request: Request,
                       u: str = Depends(usuario), s: Session = Depends(sesion)):
    """Sube un PDF con la ruta con que lo enlaza la página (línea PUBLICAR_ARCHIVO del plugin)."""
    programa_del_dueno(s, prog, u)
    if not PDF_OK.match(ruta) or len(ruta) > 255:
        raise HTTPException(400, "La ruta es documentos/<nombre>.pdf o guiones/<nombre>.pdf")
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
    s.commit()
    if viejo:  # el archivo se borra después de confirmar: si algo falla antes, el anterior sigue sirviendo
        (DATA_DIR / prog / viejo.id).unlink(missing_ok=True)
    return {"ok": True, "url": f"p/{prog}/{ruta}"}


@app.get("/p/{prog}/{carpeta}/{nombre}")
def ver_pdf(prog: str, carpeta: str, nombre: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    programa_del_dueno(s, prog, u)
    fila = s.get(Publicado, (prog, f"{carpeta}/{nombre}"))
    f = s.get(Archivo, fila.archivo) if fila else None
    if f is None:
        raise HTTPException(404, "Ese archivo no se ha publicado")
    return entregar(f)


@app.exception_handler(HTTPException)
async def errores(_: Request, e: HTTPException):
    return JSONResponse({"error": e.detail, "code": {401: "unauthenticated", 403: "revoked",
                         404: "not-found"}.get(e.status_code, "unavailable")}, status_code=e.status_code)
