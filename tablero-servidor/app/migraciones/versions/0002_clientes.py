"""Equipo por cliente y bitácora. Solo agrega: la versión 0.1 sigue funcionando sobre esta base."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("programas", sa.Column("nombre", sa.String(120), nullable=False, server_default=""))
    op.create_table(
        "miembros",
        sa.Column("programa", sa.String(64), primary_key=True),
        sa.Column("persona", sa.String(255), primary_key=True),
        sa.Column("rol", sa.String(16), nullable=False),
        sa.Column("asignado_por", sa.String(255), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False))
    op.create_table(
        "bitacora",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("fecha", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persona", sa.String(255), nullable=False),
        sa.Column("accion", sa.String(32), nullable=False),
        sa.Column("programa", sa.String(64), nullable=False),
        sa.Column("ruta", sa.String(320), nullable=False))
    op.create_index("ix_bitacora_consulta", "bitacora", ["programa", "persona", "accion", "ruta", "fecha"])
    # quien era dueño queda como consultor de su cliente
    op.execute("UPDATE programas SET nombre = id")
    op.execute("INSERT INTO miembros (programa, persona, rol, asignado_por, fecha) "
               "SELECT id, dueno, 'consultor', 'migracion', creado FROM programas")
