"""
#############################################################################
### Alembic environment
###
### @file env.py
### @author WorthJob team
### @date 2026
#############################################################################

Alembic environment for WorthJob (ADR-014, ADR-015).

* Lives in the root ``migrations/`` folder; ``backend/alembic.ini`` points here.
* Reads ORM metadata from the backend and the connection string from
  ``MIGRATIONS_DATABASE_URL`` (falls back to ``DATABASE_URL``).
* The version table lives in the WorthJob schema, which is created first.
* Offline mode (``--sql``) is used by ``scripts/export_sql_migrations`` to
  write ``migrations/NNNN_<slug>.up.sql`` / ``.down.sql``.
"""

#Native imports
import sys
from pathlib import Path

#Make the backend package importable (repository layout and Docker image layout)
_HERE = Path(__file__).resolve()
for _candidate in (_HERE.parents[2] / "backend", Path("/app")):
    if (_candidate / "src").is_dir() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))
        break

#Third-party imports
from alembic import context
from sqlalchemy import create_engine, pool, text

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.base import Base
import src.resources.db.orm  # noqa: F401  (registers every table on Base.metadata)

"""VARIABLES-----------------------------------------------------------"""
settings = get_settings()
SCHEMA = settings.db_schema
target_metadata = Base.metadata
#Offline SQL generation only needs the dialect, not a reachable database
OFFLINE_URL = "postgresql+psycopg://offline/worthjob"

_CONFIGURE_OPTIONS = {
    "target_metadata": target_metadata,
    "version_table_schema": SCHEMA,
    "include_schemas": True,
    "compare_type": True,
    "compare_server_default": True,
}


def _include_object(obj, _name, type_, _reflected, _compare_to):
    """Only manage objects in the WorthJob schema (never Supabase's own schemas)."""
    if type_ == "table":
        return obj.schema == SCHEMA
    return True


def run_migrations_offline() -> None:
    """Emit SQL to the output buffer instead of executing it."""
    context.configure(
        url=settings.sqlalchemy_migrations_url or OFFLINE_URL,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=_include_object,
        **_CONFIGURE_OPTIONS,
    )
    with context.begin_transaction():
        context.execute(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the configured database."""
    url = settings.sqlalchemy_migrations_url
    if url is None:
        raise SystemExit("MIGRATIONS_DATABASE_URL (or DATABASE_URL) is not configured")
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))
        connection.commit()
        context.configure(connection=connection, include_object=_include_object, **_CONFIGURE_OPTIONS)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
