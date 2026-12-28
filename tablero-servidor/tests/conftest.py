"""El entorno se fija antes de importar la app."""
import os
import tempfile

d = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{d}/t.db")  # en CI llega la de Postgres
os.environ["DATA_DIR"] = f"{d}/archivos"
os.environ["PREFIJO"] = "/tablero"
os.environ["TABLERO_ROLES"] = ("usuario@ejemplo.test=consultor, otra@ejemplo.test=consultor, "
                               "jefa@ejemplo.test=gerencia, admin@ejemplo.test=administrador, "
                               "mira@ejemplo.test=lectura")
