"""Tablas, conexión y migraciones."""
import os
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import JSON, Column, DateTime, Index, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./datos.db")


class Base(DeclarativeBase):
    pass


class Programa(Base):
    __tablename__ = "programas"
    id = Column(String(64), primary_key=True)
    nombre = Column(String(120), nullable=False, server_default="")
    # La versión 0.1 permitía entrar solo al dueño. Se mantiene al día para poder volver a ella; ya no da permisos.
    dueno = Column(String(255), nullable=False)
    creado = Column(DateTime(timezone=True), nullable=False)


class Miembro(Base):
    __tablename__ = "miembros"
    programa = Column(String(64), primary_key=True)
    persona = Column(String(255), primary_key=True)
    rol = Column(String(16), nullable=False)
    asignado_por = Column(String(255), nullable=False)
    fecha = Column(DateTime(timezone=True), nullable=False)


class Bitacora(Base):
    """Quién hizo qué y cuándo. Nunca lleva el contenido, y la aplicación solo agrega filas."""
    __tablename__ = "bitacora"
    id = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(DateTime(timezone=True), nullable=False)
    persona = Column(String(255), nullable=False)
    accion = Column(String(32), nullable=False)
    programa = Column(String(64), nullable=False)
    ruta = Column(String(320), nullable=False)
    __table_args__ = (Index("ix_bitacora_consulta", "programa", "persona", "accion", "ruta", "fecha"),)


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


def migrar() -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migraciones"))
    with engine.begin() as conexion:
        cfg.attributes["connection"] = conexion
        command.upgrade(cfg, "head")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def sesion():
    with Session(engine) as s:
        yield s
