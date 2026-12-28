"""Tablas de la versión 0.1. En un servidor que ya existe no hace nada: esas tablas se crearon sin migraciones."""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def fecha(nombre):
    return sa.Column(nombre, sa.DateTime(timezone=True), nullable=False)


def upgrade():
    hay = set(sa.inspect(op.get_bind()).get_table_names())
    tablas = {
        "programas": [sa.Column("id", sa.String(64), primary_key=True),
                      sa.Column("dueno", sa.String(255), nullable=False), fecha("creado")],
        "documentos": [sa.Column("programa", sa.String(64), primary_key=True),
                       sa.Column("ruta", sa.String(255), primary_key=True), sa.Column("datos", sa.JSON, nullable=False),
                       sa.Column("rev", sa.Integer, nullable=False), fecha("actualizado")],
        "paginas": [sa.Column("programa", sa.String(64), primary_key=True),
                    sa.Column("nombre", sa.String(16), primary_key=True), sa.Column("html", sa.Text, nullable=False),
                    fecha("actualizado")],
        "archivos": [sa.Column("id", sa.String(64), primary_key=True),
                     sa.Column("programa", sa.String(64), nullable=False),
                     sa.Column("nombre", sa.String(255), nullable=False),
                     sa.Column("tipo", sa.String(100), nullable=False),
                     sa.Column("bytes", sa.Integer, nullable=False), fecha("creado")],
        "publicados": [sa.Column("programa", sa.String(64), primary_key=True),
                       sa.Column("ruta", sa.String(255), primary_key=True),
                       sa.Column("archivo", sa.String(64), nullable=False), fecha("actualizado")],
    }
    for nombre, columnas in tablas.items():
        if nombre not in hay:
            op.create_table(nombre, *columnas)
