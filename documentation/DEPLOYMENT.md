# WorthJob — Deployment (local)

**Current target: local deployment** (ADR-012). The API runs on your machine and the extension is loaded unpacked. The database (and, from Phase 6, CV storage) is your **Supabase** project (ADR-015). Cloud hosting of the API (Railway) arrives in Phase 11, and this guide gains a cloud section then.

## 1. One-time Supabase setup

1. **Region:** the project is in `eu-west-1` (Ireland), an EU region as preferred for GDPR.
2. **Database password:** use a long random password (Database Settings → *Reset database password* if needed). Percent-encode special characters when putting it in URLs.
3. **Connection strings:** in the dashboard, click **Connect**.
   - **Session pooler** → `DATABASE_URL` (the API). Works from Docker and IPv4-only networks.
   - **Direct connection** → `MIGRATIONS_DATABASE_URL` (Alembic, `pg_dump`). Needs IPv6. If unsure, use the session pooler string here too.
4. **Data API exposure:** in Project Settings → *Data API*, make sure `worthjob` is **not** among the exposed schemas. WorthJob tables must never be reachable with the anon key.
5. **Storage (Phase 6):** create a **private** bucket `cv-documents`. Under Storage → *S3 configuration*, copy the endpoint and region, and create an access key (server-side only).
6. **Plan limits:** free projects pause after a period of inactivity, and connections are limited. Keep the pool small (`DB_POOL_SIZE=5`), and upgrade before public launch.

Keys you do **not** need: anon/publishable, service_role/secret, Supabase JWT secret.

## 2. Configure `backend/.env`

Copy `backend/.env.example` to `backend/.env` and fill in the values ([DEVELOPMENT.md §2.1](DEVELOPMENT.md#21-fill-in-backendenv)). At minimum: `JWT_SECRET`, `DATABASE_URL`, `MIGRATIONS_DATABASE_URL`, `SUPABASE_PROJECT_REF`, and `ALLOWED_ORIGINS` including your extension ID.

## 3. Deploy

```powershell
scripts\deploy_local.ps1            # Windows
scripts\deploy_local.ps1 -Seed      # also load migrations\seeds\*.sql (synthetic data)
```

```bash
scripts/deploy_local.sh [--seed] [--no-migrate]
```

The script:

1. Checks that `backend/.env` exists, has `JWT_SECRET` and `DATABASE_URL`, and has no `<placeholders>` (values are never printed).
2. Builds and starts the API container (`backend/docker-compose.yml`; build context = repository root).
3. Runs `alembic upgrade head` against Supabase (`MIGRATIONS_DATABASE_URL`). This creates the `worthjob` schema on first run.
4. Optionally applies seed files.
5. Waits for `GET /health` and warns if `db` isn't `ok`.

Without Docker: `cd backend && python main.py` (and `alembic upgrade head` for migrations).

## 3a. Live deployment

| Part | URL |
|---|---|
| API (Render, Docker) | `https://worthjob.onrender.com` (health: `/health`) |
| Landing page (Vercel, `frontend/`) | `https://worth-job.vercel.app` |

The extension zip offered on the landing page (`frontend/public/downloads/worthjob-extension.zip`) is built with the Render URL as its default backend, and still allows `localhost:8000` for admins' Developer mode:

```bash
cd extension
EXTRA_HOST_PERMISSIONS=https://worthjob.onrender.com/* npm run package -- --backend https://worthjob.onrender.com
cp dist/worthjob-extension-*.zip ../frontend/public/downloads/worthjob-extension.zip
```

## 3b. Running the backend: Docker or plain Python

Both use the same entry point, `python main.py`: the Docker image's `CMD` runs it too. It listens on `$PORT` when the host sets one (Render, Railway), otherwise on 8000. On a host, configuration comes from environment variables; locally it comes from `backend/.env`.

| Mode | Locally | On Render |
|---|---|---|
| **Docker** (recommended: the tested release image) | `scripts/deploy_local` or `docker compose -f backend/docker-compose.yml up -d` | Runtime **Docker**, Dockerfile `backend/DOCKERFILE`, context `.`, start command empty (or `python main.py`), health check `/health`; `render.yaml` sets all of this |
| **Python** | `cd backend`, `.venv\Scripts\activate`, `python main.py` (or `start.bat` / `start.sh`) | Runtime **Python**, Root Directory `backend`, Build Command `pip install -r requirements.txt`, Start Command `python main.py`, health check `/health`. Python 3.12 is pinned by `backend/.python-version` |

In both modes, apply migrations separately before deploying (`scripts/deploy_local`, which asks before changing Supabase), keep **one instance** (`WORKERS=1`), and set the same environment variables (see `render.yaml`). `main.py` stops with a clear message if the installed package versions don't match `requirements.txt`.

## 4. Load the extension

Chrome can't install a `.zip` directly: unzip it and load the folder.

1. Build the package: `cd extension && npm run package`. This creates `extension/dist/worthjob-extension-X.Y.Z.zip`; a release zip from GitHub works the same way.
2. Unzip it into a folder that stays put, for example `release/extension/` (gitignored). Chrome loads the extension from that folder every time it starts, so don't delete or move it.
3. Open `chrome://extensions`, turn on **Developer mode** (top right), click **Load unpacked**, and select the unzipped folder (the one that contains `manifest.json`).
4. Check that the ID shown is **`jlibbdlndcpddiihjdmeffmgoplcgmad`**. It's fixed by the `key` in `manifest.json`, so it's the same on every machine and folder. `backend/.env` must contain `ALLOWED_ORIGINS=chrome-extension://jlibbdlndcpddiihjdmeffmgoplcgmad,http://localhost:8000`.
5. Click the puzzle icon → pin **WorthJob**, then click it to open the side panel. **Connection diagnostics** → **Check connection** should show "Connected · database ok".

**Updating to a new build:** unzip the new zip over the same folder, then click the reload icon on the WorthJob card in `chrome://extensions`. The ID stays the same.

**Seeing errors:** on the WorthJob card in `chrome://extensions`, the **service worker** link opens the background console, and **Errors** lists runtime errors. On the side panel, report or onboarding pages, right-click → **Inspect**.

## 5. Deploying a release

```bash
git fetch --tags && git checkout vX.Y.Z
scripts/deploy_local.sh             # rebuilds from the tagged source
# or use the release artifact instead of building:
docker load < worthjob-api-X.Y.Z.tar.gz
```

Each release also includes `worthjob-migrations-X.Y.Z.zip`, which can be applied with `psql` (see [migrations/README.md](../migrations/README.md)).

## 6. Backup and restore

Dumps contain personal data, so write them **outside the repository**:

```bash
pg_dump "$MIGRATIONS_DATABASE_URL" -n worthjob -Fc -f ~/worthjob-backups/worthjob-$(date +%F).dump
pg_restore -d "<target url>" --no-owner ~/worthjob-backups/worthjob-YYYY-MM-DD.dump
```

`pg_dump` must be the same major version as the server (Postgres 17) or newer. Also check which automatic backups your Supabase plan includes. A full backup/restore drill is part of Phase 10.

## 7. Rollback

1. Check out the previous tag and re-run `scripts/deploy_local`.
2. If a migration must be reverted: `docker compose -f backend/docker-compose.yml exec api alembic downgrade -1`, or apply that revision's `.down.sql` file. Take a backup first.

## 8. Stopping

```bash
docker compose -f backend/docker-compose.yml down        # keeps the local storage volume
```

The Docker image contains no `.env` file (`.dockerignore`, checked in CI). Settings come from `env_file: .env` at runtime.
