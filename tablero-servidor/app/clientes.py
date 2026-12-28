"""Clientes, equipo y bitácora: lo que usa el panel."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modelos import Bitacora, Documento, Miembro, Pagina, Programa, ahora, sesion
from app.permisos import (
    CONFIDENCIAL,
    GESTIONAN,
    PERMISOS,
    POR_CLIENTE,
    PROG_OK,
    ROLES,
    Acceso,
    L,
    acceso,
    anotar,
    exigir_gestion,
    roles_de,
    roles_en,
    usuario,
)

router = APIRouter()
PANEL = Path(__file__).parent / "static" / "panel"
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; img-src 'self'; "
                               "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",
    "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


class NuevoCliente(BaseModel):
    nombre: str
    codigo: str
    consultor: str


class Rol(BaseModel):
    rol: str


# ------------------------------------------------------------------ panel
@router.get("/")
def panel():
    return FileResponse(PANEL / "index.html", headers=CABECERAS)


@router.get("/panel/{nombre}")
def panel_archivo(nombre: str):
    if nombre not in ("panel.js", "panel.css", "marca.css", "logo.png", "cubo.png"):
        raise HTTPException(404, "No existe")
    return FileResponse(PANEL / nombre, headers=CABECERAS)


# --------------------------------------------------------------- consultas
@router.get("/api/yo")
def yo(u: str = Depends(usuario)):
    roles = roles_de(u)
    return {"persona": u, "roles": [r for r in PERMISOS if r in roles], "gestiona": bool(roles & GESTIONAN)}


@router.get("/api/personas")
def personas(u: str = Depends(usuario)):
    """A quién se puede asignar, y como qué."""
    exigir_gestion(u)
    return {"personas": [{"persona": p, "roles": sorted(r & POR_CLIENTE)} for p, r in sorted(ROLES.items())
                         if r & POR_CLIENTE]}


def resumen_avance(s: Session, prog: str) -> list[dict]:
    out = []
    for ruta, datos in s.execute(select(Documento.ruta, Documento.datos).where(
            Documento.programa == prog, Documento.ruta.startswith("estado/")).order_by(Documento.ruta)):
        tareas = datos.get("tareas")
        tareas = list(tareas.values()) if isinstance(tareas, dict) else []
        fechas = [t["fecha"] for t in tareas if isinstance(t, dict) and isinstance(t.get("fecha"), str)]
        if tareas:
            out.append({"actividad": ruta.removeprefix("estado/"), "tareas": len(tareas),
                        "ultima": max(fechas, default=None)})
    return out


@router.get("/api/clientes")
def clientes(u: str = Depends(usuario), s: Session = Depends(sesion)):
    gestiona = bool(roles_de(u) & GESTIONAN)
    out = []
    for p in s.scalars(select(Programa).order_by(Programa.nombre, Programa.id)):
        roles = roles_en(s, p.id, u)
        if not roles:
            continue
        a = Acceso(s, u, p, roles)
        paginas = set(s.scalars(select(Pagina.nombre).where(Pagina.programa == p.id)))
        fila = {"codigo": p.id, "nombre": p.nombre or p.id, "creado": p.creado, "avance": resumen_avance(s, p.id),
                "paginas": sorted(paginas) if a.puede(L, CONFIDENCIAL) else []}
        if gestiona:
            fila["equipo"] = [{"persona": m.persona, "rol": m.rol, "vigente": m.rol in roles_de(m.persona)}
                              for m in s.scalars(select(Miembro).where(Miembro.programa == p.id)
                                                 .order_by(Miembro.rol, Miembro.persona))]
        out.append(fila)
    return {"clientes": out}


@router.get("/api/clientes/{prog}/bitacora")
def bitacora(prog: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    exigir_gestion(u)
    acceso(s, prog, u)
    filas = s.scalars(select(Bitacora).where(Bitacora.programa == prog).order_by(Bitacora.id.desc()).limit(200))
    return {"filas": [{"fecha": f.fecha, "persona": f.persona, "accion": f.accion, "ruta": f.ruta} for f in filas]}


# ----------------------------------------------------------------- cambios
def exigir_perfil(persona: str, rol: str) -> str:
    persona = persona.strip().lower()
    if rol not in POR_CLIENTE:
        raise HTTPException(400, "En un cliente se asigna como consultor o lectura")
    if rol not in roles_de(persona):
        raise HTTPException(400, f"Esa cuenta no tiene el perfil «{rol}»")
    return persona


def consultores(s: Session, prog: str) -> list[str]:
    return list(s.scalars(select(Miembro.persona).where(Miembro.programa == prog, Miembro.rol == "consultor")
                          .order_by(Miembro.fecha, Miembro.persona)))


@router.post("/api/clientes", status_code=201)
def crear(c: NuevoCliente, u: str = Depends(usuario), s: Session = Depends(sesion)):
    exigir_gestion(u)
    nombre, codigo = " ".join(c.nombre.split()), c.codigo.strip()
    if not nombre or len(nombre) > 120:
        raise HTTPException(400, "Escriba el nombre del cliente (hasta 120 letras)")
    if not PROG_OK.match(codigo):
        raise HTTPException(400, "El código lleva minúsculas, números y guiones (de 2 a 63)")
    consultor = exigir_perfil(c.consultor, "consultor")
    s.add(Programa(id=codigo, nombre=nombre, dueno=consultor, creado=ahora()))
    try:
        s.flush()
    except IntegrityError:
        raise HTTPException(409, "Ya hay un cliente con ese código") from None
    s.add(Miembro(programa=codigo, persona=consultor, rol="consultor", asignado_por=u, fecha=ahora()))
    anotar(s, u, "crear cliente", codigo, "")
    anotar(s, u, "asignar consultor", codigo, f"equipo/{consultor}")
    s.commit()
    return {"ok": True, "codigo": codigo}


def cambiar_equipo(s: Session, prog: str, u: str, persona: str, rol: str | None) -> dict:
    exigir_gestion(u)
    p = acceso(s, prog, u).programa
    s.refresh(p, with_for_update=True)  # dos cambios a la vez no pueden dejar al cliente sin consultor
    m = s.get(Miembro, (prog, persona))
    if rol is None and m is None:
        raise HTTPException(404, "Esa persona no está en el equipo")
    if m and m.rol == "consultor" and rol != "consultor" and consultores(s, prog) == [persona]:
        raise HTTPException(409, "Es el único consultor: asigne otro antes")
    if rol is None:
        s.delete(m)
    elif m is None:
        s.add(Miembro(programa=prog, persona=persona, rol=rol, asignado_por=u, fecha=ahora()))
    else:
        m.rol, m.asignado_por, m.fecha = rol, u, ahora()
    anotar(s, u, f"asignar {rol}" if rol else "retirar", prog, f"equipo/{persona}")
    s.flush()
    quedan = consultores(s, prog)
    if p.dueno not in quedan:
        p.dueno = quedan[0]
    s.commit()
    return {"ok": True}


@router.put("/api/clientes/{prog}/equipo/{persona}")
def asignar(prog: str, persona: str, r: Rol, u: str = Depends(usuario), s: Session = Depends(sesion)):
    exigir_gestion(u)
    return cambiar_equipo(s, prog, u, exigir_perfil(persona, r.rol), r.rol)


@router.delete("/api/clientes/{prog}/equipo/{persona}")
def retirar(prog: str, persona: str, u: str = Depends(usuario), s: Session = Depends(sesion)):
    return cambiar_equipo(s, prog, u, persona.strip().lower(), None)
