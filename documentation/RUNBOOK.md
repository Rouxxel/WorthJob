# WorthJob — Runbook

**Version:** 1 (Phase 10). For the locally deployed API (`scripts/deploy_local`) connected to Supabase.

## 1. Quick checks

| Check | How | Healthy |
|---|---|---|
| API up | `curl http://localhost:8000/health` | `{"status": "ok", "db": "ok", …}` |
| Logs | `backend/logs/` (container: `docker compose logs api`) | No repeated `ERROR` lines |
| Storage | Startup log line `CV storage reachable (supabase)` | Present |
| Stuck investigations | Startup log `Marked N interrupted investigation(s) as failed` | Expected after a restart |

## 2. Incidents

| Symptom | Likely cause | Action |
|---|---|---|
| Reports say "AI normalization was unavailable" | Gemini quota, key or model id | Check the `PROVIDER_*` codes in the logs. For `PROVIDER_QUOTA_EXCEEDED`, wait or raise the quota; for `PROVIDER_AUTH`, rotate the key (§3); for `PROVIDER_BAD_REQUEST`, check `GEMINI_MODEL`. Reports still complete (degraded) |
| "Independent research was unavailable" | Tavily outage, credits or key | Check the Tavily dashboard and rotate the key if needed. Reports still complete with lower confidence |
| CV uploads return 503 `STORAGE_UNAVAILABLE` | Bucket missing, S3 keys or endpoint wrong | Verify the `cv-documents` bucket and `SUPABASE_STORAGE_S3_*`, then restart; the startup check logs the result |
| `/health` shows `db: unavailable` | Pooler URL, password, IPv6-only direct host, or the Supabase project paused | Use the session pooler URL with `sslmode=require` and resume the project in the dashboard |
| Investigation stuck in a running state | API restarted mid-run | It's marked `failed` / `INTERRUPTED` at the next start; the user retries |
| CV stuck "analysing" | Restart during parsing (gap G-073) | The user re-uploads the CV |
| Many 429 responses | Rate limits or the plan's daily limit | Expected. Adjust `config_file.json` → `endpoints.*` rate limits or `plans.free.daily_analyses`. To give someone unlimited analyses (no payments yet): `UPDATE worthjob.users SET plan = 'plus' WHERE email = '…';` |

## 3. Key rotation

1. Create the new key in the provider dashboard: Gemini (AI Studio), Tavily, or Supabase (database password or S3 key).
2. Update `backend/.env`, then run `scripts/deploy_local` (or `docker compose up -d --force-recreate api`).
3. Check `/health` and run one analysis (or `pytest -m live`).
4. Revoke the old key.

Rotating `JWT_SECRET` signs everyone out, which is expected.

## 4. Data subject requests

| Request | Action |
|---|---|
| Deletion | The user deletes the account themselves (Settings → Delete my account). If asked by email, verify the requester owns the account email, then call `DELETE /users/me` with their session, or delete the user row (cascades) **and** their `cv/{user_id}/` objects in the bucket |
| Access or export | Provide `GET /profile`, `GET /reports` and the report JSONs (one-click export is gap G-100) |
| Correction | Self-service in Settings |

Reply within one month (GDPR art. 12).

## 5. Backups and restore

- **Back up (outside the repository):**
  - `pg_dump "$MIGRATIONS_DATABASE_URL" -n worthjob -Fc -f ~/worthjob-backups/worthjob-$(date +%F).dump` (strip `+psycopg` from the URL for `pg_dump`).
  - Download the `cv-documents` bucket with an S3 client.
- **Restore:** `pg_restore -d <target> --clean --if-exists ~/worthjob-backups/<file>.dump`, then upload the bucket objects, then run `alembic upgrade head`.
- **Retention:** dumps contain personal data. Keep them encrypted and delete them after 30 days.

## 5b. Migration guard (changes to Supabase)

Every Alembic run goes through `migrations/alembic/env.py`, which protects any **non-local** database (anything other than `localhost`, `127.0.0.1` or the Docker test hosts):

| Command | Behaviour |
|---|---|
| `alembic current`, `check`, `history`, `heads` | Allowed (read-only) |
| `alembic upgrade head` with nothing pending | Prints the plan, then does nothing |
| `alembic upgrade …` with pending revisions | Prints the **plan** (target host, current → head, pending revisions), then **refuses** unless `WORTHJOB_MIGRATE_TARGET=<that host>` is set |
| `alembic downgrade …` | Refused unless both `WORTHJOB_MIGRATE_TARGET=<host>` **and** `WORTHJOB_ALLOW_REMOTE_DOWNGRADE=1` are set (downgrades drop data; restore from a backup instead) |

**Normal flow:**
1. Run `scripts/deploy_local` (`.ps1` or `.sh`). It shows the plan and asks `Apply the pending migrations to <host>? [y/N]`.
2. Answer `y` to apply; `--yes` / `-Yes` skips the question for scripted upgrades.
3. Take a backup first (§5) when the plan includes anything other than additive changes.

**Manual alternative:** apply the exported `migrations/NNNN_*.up.sql` files in the Supabase SQL editor, in order. Every migration's SQL is committed and reviewed.

Tests and CI only ever migrate the local throwaway database, so the guard never blocks them.

## 6. Rollback

`scripts/deploy_local --version <previous tag>` deploys the previous release image. Migrations are backward compatible within a minor version. When downgrading across a migration, run `alembic downgrade <rev>` first (each revision has a tested downgrade).
