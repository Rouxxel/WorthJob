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

# Native imports
import os
import sys
from pathlib import Path

# Make the backend package importable (repository layout and Docker image layout)
_HERE = Path(__file__).resolve()
for _candidate in (_HERE.parents[2] / "backend", Path("/app")):
    if (_candidate / "src").is_dir() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))
        break

# Third-party imports
from alembic import context
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, make_url, pool, text

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.base import Base
import src.resources.db.orm  # noqa: F401  (registers every table on Base.metadata)

"""VARIABLES-----------------------------------------------------------"""
settings = get_settings()
SCHEMA = settings.db_schema
target_metadata = Base.metadata
# Offline SQL generation only needs the dialect, not a reachable database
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


# Hosts treated as local throwaway databases: migrations run there without confirmation
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres", "test-db", "db"}
# Alembic commands that never write to the database
_READ_ONLY_COMMANDS = {"current", "check", "history", "heads", "show", "branches"}


def _command_name() -> str:
    """The alembic CLI command being run ("" when invoked programmatically)."""
    cmd = getattr(context.config.cmd_opts, "cmd", None)
    return getattr(cmd[0], "__name__", "") if cmd else ""


def _guard_remote(url: str, connection) -> None:
    """
    Refuse writes to a non-local database unless explicitly confirmed (plan §4.11).

    Confirm with ``WORTHJOB_MIGRATE_TARGET=<database host>``. Downgrades on a
    remote database additionally need ``WORTHJOB_ALLOW_REMOTE_DOWNGRADE=1``
    because they drop data. The plan (host, current → head, pending revisions)
    is always printed first; credentials never are.
    """
    host = (make_url(url).host or "").lower()
    command = _command_name()
    if host in _LOCAL_HOSTS or command in _READ_ONLY_COMMANDS:
        return
    try:
        current = connection.execute(
            text(f'SELECT version_num FROM "{SCHEMA}".alembic_version')  # noqa: S608 (schema from validated settings)
        ).scalar()
    except Exception:  # pylint: disable=broad-exception-caught
        connection.rollback()
        current = None
    script = ScriptDirectory.from_config(context.config)
    head = script.get_current_head()
    pending = (
        [rev.revision for rev in script.iterate_revisions(head, current)] if current != head else []
    )
    print(f"[migrations] target host: {host}")
    print(f"[migrations] command: {command or 'programmatic'}")
    print(f"[migrations] current: {current or 'none'} | head: {head}")
    print(f"[migrations] pending upgrades: {', '.join(reversed(pending)) or 'none'}")
    if command == "upgrade" and not pending:
        print("[migrations] already at head; nothing to apply.")
        return
    confirmed = os.environ.get("WORTHJOB_MIGRATE_TARGET", "").strip().lower()
    if confirmed != host:
        raise SystemExit(
            f"Refusing to change the remote database {host} without confirmation.\n"
            "Review the plan above (and take a backup, RUNBOOK.md section 5), then re-run\n"
            f"with WORTHJOB_MIGRATE_TARGET={host}\n"
            "or use scripts/deploy_local, which asks before applying."
        )
    if command == "downgrade" and os.environ.get("WORTHJOB_ALLOW_REMOTE_DOWNGRADE") != "1":
        raise SystemExit(
            f"Refusing to downgrade the remote database {host}: downgrades drop data.\n"
            "Restore from a backup instead, or set WORTHJOB_ALLOW_REMOTE_DOWNGRADE=1\n"
            "if you really mean it."
        )
    print(f"[migrations] confirmed for {host}; applying.")


def run_migrations_online() -> None:
    """Run migrations against the configured database."""
    url = settings.sqlalchemy_migrations_url
    if url is None:
        raise SystemExit("MIGRATIONS_DATABASE_URL (or DATABASE_URL) is not configured")
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        _guard_remote(url, connection)
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))
        connection.commit()
        context.configure(
            connection=connection, include_object=_include_object, **_CONFIGURE_OPTIONS
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
