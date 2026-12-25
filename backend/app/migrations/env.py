from alembic import context

from app.core.db import Base, engine
from app.domain import models  # noqa: F401  (registers every table)

# v1 kept its own alembic_version table; a different name keeps the two apart.
OPTIONS = {
    "target_metadata": Base.metadata,
    "version_table": "fp_schema_version",
    "compare_type": True,
    "include_object": lambda obj, name, type_, reflected, compare_to: (
        not (type_ == "table" and reflected and compare_to is None)
    ),
}

connection = context.config.attributes.get("connection")
if connection is not None:
    context.configure(connection=connection, render_as_batch=connection.dialect.name == "sqlite", **OPTIONS)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as conn:
        context.configure(connection=conn, render_as_batch=conn.dialect.name == "sqlite", **OPTIONS)
        with context.begin_transaction():
            context.run_migrations()
