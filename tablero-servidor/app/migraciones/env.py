"""Lo llama modelos.migrar() al arrancar, con la conexión ya abierta."""
from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None)
with context.begin_transaction():
    context.run_migrations()
