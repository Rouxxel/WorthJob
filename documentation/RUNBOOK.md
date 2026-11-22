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
| Many 429 responses | Rate limits or daily quota | Expected abuse protection; adjust `config_file.json` limits or `ANALYZE_DAILY_QUOTA_PER_USER` |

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

## 6. Rollback

`scripts/deploy_local --version <previous tag>` deploys the previous release image. Migrations are backward compatible within a minor version. When downgrading across a migration, run `alembic downgrade <rev>` first (each revision has a tested downgrade).
