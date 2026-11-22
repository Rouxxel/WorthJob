# WorthJob database migrations

**Every `.sql` file the project generates lives in this folder** (ADR-014). No `.sql` files anywhere else in the repository; CI enforces this. The database is the WorthJob **Supabase** PostgreSQL project (ADR-015).

## Layout

| Path | What | Committed? |
|---|---|---|
| `alembic/env.py`, `alembic/script.py.mako` | Alembic environment (reads backend ORM metadata and `MIGRATIONS_DATABASE_URL`) | Yes |
| `alembic/versions/NNNN_<slug>.py` | Alembic revisions (source of truth for schema changes) | Yes |
| `NNNN_<slug>.up.sql` | Forward SQL exported from the revision | Yes |
| `NNNN_<slug>.down.sql` | Rollback SQL exported from the revision | Yes |
| `seeds/NNNN_<slug>.sql` | Synthetic seed data for local development and demos only | Yes |
| Database dumps (`pg_dump`) | **Never in this repository.** Dumps contain personal data; keep them outside the repo (for example `~/worthjob-backups/`). | **No** |

`backend/alembic.ini` points Alembic here (`script_location = %(here)s/../migrations/alembic`), so run Alembic commands from the `backend/` folder.

## Rules

1. **Schema:** all tables live in the `worthjob` schema (`DB_SCHEMA`), never in `public`. The environment creates the schema before migrating, and Alembic's version table lives there too.
2. **Row Level Security:** every migration that creates a table runs `ALTER TABLE "worthjob"."<table>" ENABLE ROW LEVEL SECURITY`, with no policies for `anon`/`authenticated`. Revision `0001` must also enable RLS on `worthjob.alembic_version`, because Alembic creates that table without it. CI fails if any table in the schema has RLS disabled.
3. **Sequential ids:** use `--rev-id NNNN` (`0001`, `0002`, …). The history must stay linear (no merge revisions).
4. **SQL in the same PR:** commit the Python revision **and** both exported `.sql` files together. CI regenerates them and fails on any difference.
5. **Append-only:** never edit a merged revision or its SQL files; write a new revision.
6. **No dashboard schema edits:** don't create or alter tables in the Supabase Table Editor. That would bypass the migration history.
7. **Seeds are synthetic:** no real names, emails, phone numbers or CV content.

## Workflow for a schema change

Run these from `backend/` with the virtualenv active (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Unix):

```bash
# 1. Change ORM models in backend/src/resources/db/orm/ (Phase 1+)
# 2. Generate a revision, then review and fix it (autogenerate misses some changes)
alembic revision --autogenerate --rev-id 0002 -m "add_investigation_feedback"
# 3. Export SQL for every revision (from the repository root)
python ../scripts/export_sql_migrations.py          # or ../scripts/export_sql_migrations.ps1 / .sh
# 4. Apply to the database in MIGRATIONS_DATABASE_URL (your Supabase project)
alembic upgrade head
# 5. Commit the revision + migrations/0002_*.up.sql + migrations/0002_*.down.sql, update DATA_MODEL.md
```

Check without writing: `python ../scripts/export_sql_migrations.py --check` (exit code 1 if any file is outdated).

### Applying the SQL files without Python

Apply the `*.up.sql` files in numeric order to an empty database, with `psql` or the Supabase SQL editor:

```bash
psql "$MIGRATIONS_DATABASE_URL" -v ON_ERROR_STOP=1 -f migrations/0001_initial_schema.up.sql
```

The exported files are self-contained: each one creates the schema if missing, and the first one creates Alembic's version table. A database built from the SQL files therefore stays compatible with later `alembic upgrade` runs. Don't mix the two on the same database partway through a revision.

## Connections

| Variable | Use | Supabase string |
|---|---|---|
| `MIGRATIONS_DATABASE_URL` | Alembic, `pg_dump` | **Direct connection** (needs IPv6), or the **session pooler** on IPv4-only networks |
| `DATABASE_URL` | The running API | **Session pooler** recommended |
| `TEST_DATABASE_URL` | Integration tests and CI only | Local container from `backend/docker-compose.test.yml` (`127.0.0.1:54329`) |

URLs are normalized automatically to `postgresql+psycopg://`, with `sslmode=require` added for non-local hosts.

## CI checks (`ci-backend.yml`, job `migrations-sql`)

1. `alembic upgrade head` then `alembic downgrade base` on an empty database.
2. `export_sql_migrations.py --check`: committed SQL matches the revisions.
3. The `*.up.sql` files applied with `psql` to a second empty database give the same schema as Alembic (`pg_dump --schema-only` diff).
4. No `*.sql` file is tracked outside `migrations/`.
5. Every table in the `worthjob` schema has RLS enabled, and nothing lives in `public`.
6. Seed files apply cleanly after the schema.
