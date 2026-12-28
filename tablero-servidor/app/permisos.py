"""Quién puede hacer qué. Para cambiar un perfil se cambia PERMISOS; nada más decide permisos.

El perfil de cada persona viene de TABLERO_ROLES (provisional: en la etapa 3 lo dará Microsoft Entra ID). En qué
clientes trabaja un consultor o un lector lo dice la tabla `miembros`.
"""
import os
import re
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import Archivo, Bitacora, Documento, Miembro, Programa, Publicado, ahora

AUTH_MODE = os.environ.get("AUTH_MODE", "header")  # header | dev
PROG_OK = re.compile(r"^[a-z0-9][a-z0-9\-]{1,62}$")

L, E = "leer", "escribir"
AVANCE, CONFIDENCIAL, CONTRATO, RESTRINGIDO = "avance", "confidencial", "contrato", "restringido"
PERMISOS = {
    "consultor": {AVANCE: {L, E}, CONFIDENCIAL: {L, E}, CONTRATO: {L, E}, RESTRINGIDO: {L, E}},
    "gerencia": {AVANCE: {L}, CONFIDENCIAL: {L}, CONTRATO: {L}},
    "administrador": {AVANCE: {L}},
    "lectura": {AVANCE: {L}},
}
POR_CLIENTE = {"consultor", "lectura"}       # valen solo en los clientes donde la persona es miembro
GESTIONAN = {"gerencia", "administrador"}    # ven todos los clientes, los crean y asignan el equipo


def leer_roles(texto: str) -> dict[str, frozenset[str]]:
    """«ana@x.co=consultor,luis@x.co=gerencia+consultor». Un perfil mal escrito impide arrancar."""
    out = {}
    for parte in filter(None, (p.strip() for p in texto.split(","))):
        persona, _, lista = parte.partition("=")
        roles = frozenset(r.strip().lower() for r in lista.split("+"))
        if not persona.strip() or not roles <= PERMISOS.keys():
            raise SystemExit(f"TABLERO_ROLES: no se entiende «{parte}». Perfiles: {', '.join(PERMISOS)}.")
        out[persona.strip().lower()] = roles
    return out


ROLES = leer_roles(os.environ.get("TABLERO_ROLES", ""))
if AUTH_MODE == "dev":
    ROLES["dev@local"] = frozenset(PERMISOS)
if not ROLES:
    raise SystemExit("TABLERO_ROLES está vacío y nadie podría entrar: póngalo en .env (vea .env.example).")


class Negado(HTTPException):
    def __init__(self, detalle: str, codigo: str = "revoked"):
        super().__init__(403, detalle)
        self.codigo = codigo


# ------------------------------------------------------------- identidad
def usuario(request: Request) -> str:
    if AUTH_MODE == "dev":
        return "dev@local"
    u = request.headers.get("X-Forwarded-Email") or request.headers.get("X-Forwarded-User")
    if not u or not u.strip():
        raise HTTPException(401, "Sin sesión")
    return u.strip().lower()


def roles_de(u: str) -> frozenset[str]:
    return ROLES.get(u, frozenset())


def exigir_gestion(u: str) -> None:
    if not roles_de(u) & GESTIONAN:
        raise Negado("Solo gerencia o administración pueden hacerlo")


# ----------------------------------------------------------------- clases
def clase_doc(ruta: str) -> str:
    """Lo que no se reconoce es restringido."""
    if ruta.startswith("estado/") or ruta in ("programa/cargos", "programa/semilla", "formulario/areas"):
        return AVANCE
    if ruta.startswith(("solicitudes/", "pruebas/")) or ruta == "taller/decisiones":
        return CONFIDENCIAL
    return RESTRINGIDO


def clase_pdf(ruta: str) -> str:
    if ruta.startswith("documentos/CT-"):
        return CONTRATO
    if ruta.startswith(("documentos/S1-", "documentos/R1-", "guiones/G1-")):
        return CONFIDENCIAL
    return RESTRINGIDO


def clase_archivo(s: Session, f: Archivo) -> str:
    ruta = s.scalar(select(Publicado.ruta).where(Publicado.programa == f.programa, Publicado.archivo == f.id))
    if ruta:
        return clase_pdf(ruta)
    firmado = s.get(Documento, (f.programa, "pruebas/contrato-4"))
    return CONTRATO if firmado and firmado.datos.get("assetId") == f.id else RESTRINGIDO


# --------------------------------------------------------------- bitácora
def anotar(s: Session, u: str, accion: str, prog: str, ruta: str, cada: timedelta | None = None) -> None:
    """`cada` evita repetir la misma fila: la página abierta lee cada 3 segundos."""
    if cada and s.scalar(select(Bitacora.id).where(
            Bitacora.programa == prog, Bitacora.persona == u, Bitacora.accion == accion, Bitacora.ruta == ruta[:320],
            Bitacora.fecha > ahora() - cada).limit(1)):
        return
    s.add(Bitacora(fecha=ahora(), persona=u, accion=accion, programa=prog, ruta=ruta[:320]))


# ----------------------------------------------------------------- acceso
class Acceso:
    """Lo que una persona puede hacer en un cliente."""

    def __init__(self, s: Session, u: str, programa: Programa, roles: set[str]):
        self.s, self.u, self.programa, self.roles = s, u, programa, roles

    def puede(self, accion: str, clase: str) -> bool:
        return any(accion in PERMISOS[r].get(clase, ()) for r in self.roles)

    def exigir(self, accion: str, clase: str, ruta: str) -> None:
        """Comprueba el permiso. Anota los rechazos y las lecturas de lo que lleva datos de personas."""
        una_hora = timedelta(hours=1)
        if not self.puede(accion, clase):
            anotar(self.s, self.u, "negado", self.programa.id, ruta, una_hora)
            self.s.commit()
            raise Negado("Su perfil no permite ver esto" if accion == L else "Su perfil es de solo lectura",
                         "reservado")
        if accion == L and clase in (CONTRATO, RESTRINGIDO):
            anotar(self.s, self.u, L, self.programa.id, ruta, una_hora)
            self.s.commit()


def roles_en(s: Session, prog: str, u: str) -> set[str]:
    suyos = roles_de(u)
    m = s.get(Miembro, (prog, u))
    return set(suyos & GESTIONAN) | ({m.rol} if m and m.rol in suyos else set())


def acceso(s: Session, prog: str, u: str) -> Acceso:
    if not PROG_OK.match(prog):
        raise HTTPException(400, "Nombre de programa no válido (minúsculas, números y guiones)")
    p, roles = s.get(Programa, prog), roles_en(s, prog, u)
    if not roles:  # la misma respuesta exista o no: los nombres de los clientes no se adivinan
        raise Negado("Ese cliente no existe o usted no está en su equipo")
    if p is None:
        raise HTTPException(404, "El cliente no existe: créelo en el panel")
    return Acceso(s, u, p, roles)
