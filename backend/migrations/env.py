from alembic import context
from app.core.db import engine
from app.core.registry import metadata
with engine.connect() as conn:
    context.configure(connection=conn,target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
