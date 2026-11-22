# WorthJob — Architecture

**Version:** 2 (Phase 8). Updated in Phases 2, 4 and 8 (plan §5.1).

## 1. Components

```mermaid
graph TB
  subgraph Browser
    SP[Side panel<br/>sidepanel.html]
    PG[Extension pages<br/>report / onboarding / options — Phase 2+]
    SW[Service worker<br/>background.js]
  end
  subgraph Local machine
    API[FastAPI API<br/>backend/main.py]
    REDIS[(Redis — optional, off)]
  end
  subgraph Supabase project eu-west-1
    DB[(PostgreSQL<br/>schema worthjob, RLS on)]
    ST[(Storage<br/>private bucket cv-documents — Phase 6)]
  end
  GEM[Google Gemini — Phase 4]
  TAV[Tavily — Phase 4]

  SP -->|fetch + Bearer JWT| API
  PG -->|fetch + Bearer JWT| API
  API -->|session pooler, SSL| DB
  API -->|S3 API, server keys| ST
  API -.-> REDIS
  API --> GEM
  API --> TAV
```

| Component | Technology | Responsibility | Status |
|---|---|---|---|
| Chrome extension | MV3 side panel, vanilla ES modules | User interaction; talks **only** to the WorthJob API | Shell + diagnostic (Phase 0) |
| API | FastAPI, Python 3.12, uvicorn | Auth, orchestration, engines, reports | Health, errors, CORS, settings (Phase 0) |
| Database | Supabase PostgreSQL, SQLAlchemy 2 async + psycopg 3 | Persistent data in the `worthjob` schema | Engine + health check (Phase 0); tables in Phase 1 |
| CV storage | Supabase Storage (S3 API, `boto3`) | Private CV files | Phase 6 |
| AI / research | Gemini, Tavily behind provider interfaces | Extraction, signals, research | Phase 4 (fakes by default) |
| Cache | Redis (optional) | Research caching | Off until P1 |

## 2. Backend structure

```
backend/
├── main.py                         create_app(): settings, CORS, limiter, error handlers, routers, lifespan
├── src/core_specs/configuration/   config_file.json + config_loader (tunables), settings.py (env, secrets)
├── src/core_specs/data/            general_data.json + data_loader (static reference data)
├── src/api_endpoints/              root_endpoint.py, health_endpoint.py, routers/<group>/<one endpoint>.py
├── src/resources/db/               engine.py (lazy async engine), base.py (DeclarativeBase, schema worthjob)
├── src/resources/cache/            optional Redis client + cache helpers
└── src/utils/                      logger, limiter, 429 handler, errors, validators, secure_file_io
```

Migrations live outside the backend, in the root [`migrations/`](../migrations/README.md) folder (ADR-014).

## 3. Request flow (Phase 0)

```mermaid
sequenceDiagram
  participant U as User
  participant SP as Side panel
  participant API as FastAPI
  participant DB as Supabase Postgres
  U->>SP: Connection diagnostics → Check connection
  SP->>API: GET /health
  API->>DB: SELECT 1 (timeout 3 s, search_path worthjob)
  DB-->>API: ok / error
  API-->>SP: {status, db, redis, version}
  SP-->>U: "Connected · database ok · v0.1.0"
```

The full investigation pipeline (PRD §14) and its state machine are specified in plan §4.2 and added to this document in Phase 2.

## 3b. Authentication flow (Phase 1)

```mermaid
sequenceDiagram
  participant SP as Side panel (lib/auth.js)
  participant API as FastAPI
  participant DB as Supabase Postgres
  SP->>API: POST /auth/login {email, password}
  API->>DB: SELECT user by lower(email)
  API->>API: Argon2id verify (dummy hash if unknown), lockout check
  API-->>SP: {access_token (HS256 JWT, 24 h), user}
  SP->>SP: store token + expiry + user in chrome.storage.local
  SP->>API: GET /users/me (Authorization: Bearer)
  API->>API: verify JWT (alg, iss, typ, exp), load active user
  API-->>SP: user + onboarding; any 401 means local sign-out
```

Layers: router (one endpoint per file) → service (`auth_service`) → repositories (`UserRepository`; `UserScopedRepository` for user-owned tables) → ORM (`src/resources/db/orm/`). Details: [SECURITY_PRIVACY.md](SECURITY_PRIVACY.md), [DATA_MODEL.md](DATA_MODEL.md), [API.md](API.md).

## 3c. Investigation pipeline (Phase 2)

```mermaid
sequenceDiagram
  participant SP as Side panel
  participant API as POST /jobs/analyze
  participant DB as Supabase Postgres
  participant RUN as InvestigationRunner (asyncio task)
  participant PIPE as investigation_pipeline.run
  SP->>API: {url}
  API->>API: normalize URL, daily quota check
  API->>DB: upsert jobs (normalized_url), insert investigation (queued + snapshots)
  API->>RUN: schedule(id)
  API-->>SP: 202 {investigation_id}
  RUN->>PIPE: run(id) under semaphore + timeout
  loop each stage
    PIPE->>DB: status/stage/progress (own session, committed)
    PIPE->>PIPE: stage work (stubs in Phase 2)
  end
  PIPE->>DB: completed, engine_versions
  SP->>DB: (via API) GET /jobs/{id}/status every 2–5 s
```

State machine (plan §4.2):

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> fetching
  fetching --> extracting
  fetching --> needs_manual_input: page not readable (Phase 3)
  needs_manual_input --> extracting: user pastes description (Phase 3)
  extracting --> researching
  researching --> analyzing
  analyzing --> scoring
  scoring --> completed
  queued --> failed
  fetching --> failed
  extracting --> failed
  researching --> failed
  analyzing --> failed
  scoring --> failed
  completed --> [*]
  failed --> [*]
```

**Retrieval and extraction (Phase 3):**

```mermaid
graph LR
  A[fetching] -->|pasted description| E[extracting: extract_from_text]
  A -->|shared job fetched < 24 h ago| E2[extracting: reuse jobs.structured]
  A -->|fetch_job_page via GuardedTransport| F{outcome}
  F -->|ok| E3[extracting: extract_from_html]
  F -->|blocked / not_found / unreachable / too_large / unsupported| M[needs_manual_input]
  F -->|forbidden_address| X[failed: URL_BLOCKED]
  E3 -->|too little text| M
  E3 --> S[store on shared job + investigation.extracted_job]
  E --> S2[investigation.extracted_job]
  M -->|POST manual-input| Q[queued → fetching → extracting]
```

The SSRF design is in [SECURITY_PRIVACY.md §2b](SECURITY_PRIVACY.md#2b-job-retrieval-and-ssrf-protection-phase-3).

**AI and research providers (Phase 4, ADR-007 / ADR-016):**

| Stage | Provider call | Stored | If it fails |
|---|---|---|---|
| `extracting` | LLM `job_normalization.v1` | `analysis.normalized_job` | Deterministic extraction is used; degradation `normalization:<code>` |
| `researching` | Research: ≤ 6 queries in parallel | `evidence` rows (`ev_0` = the ad) | A failed query is skipped; all failed → coverage `none`, degradation `research:unavailable` |
| `analyzing` | LLM `evidence_analysis.v1` | `analysis.evidence_analysis` (validated findings) | `available: false`; degradation `evidence_analysis:<code>` |

Degradations are disclosed in the report and will lower confidence in Phases 5–8; evidence is never invented (PRD §19). Prompts and guardrails: [AI_PROMPTS.md](AI_PROMPTS.md).

**Runner and concurrency model (ADR-003):**

- Investigations run as asyncio tasks in the API process. A semaphore limits parallel runs (`MAX_CONCURRENT_INVESTIGATIONS`, default 3), and each run has a hard timeout (`INVESTIGATION_TIMEOUT_SECONDS`, default 180).
- Errors become `failed` with `TIMEOUT` or `PIPELINE_ERROR` and a safe public message.
- On startup, every non-terminal investigation from a previous process is marked `failed` / `INTERRUPTED`. On shutdown, running tasks are cancelled.
- **Limits:** a restart interrupts running analyses (the user retries). Only one API process (`WORKERS=1`) may run investigations, because the runner and rate limits live in memory. The upgrade path is an `arq` worker on Redis.
- The pipeline only starts investigations in `queued`, so a duplicate schedule is a no-op.

## 3d. Final pipeline (Phase 8)

```mermaid
graph TD
  A[POST /jobs/analyze] --> Q[queued: URL normalized, SSRF shape check, snapshots frozen]
  Q --> F[fetching: SSRF-guarded fetch, or the pasted description]
  F -->|blocked / unreadable| M[needs_manual_input → POST manual-input]
  F --> E[extracting: JSON-LD/meta/text + Gemini job_normalization]
  E --> R[researching: Tavily queries → evidence ev_0..n]
  R --> AN[analyzing: evidence_analysis ∥ fit_mapping ∥ alignment_signals]
  AN --> S[scoring]
  S --> T[Trust Engine]
  S --> FI[Fit Engine: candidate snapshot]
  S --> AL[Alignment Engine: preferences snapshot]
  T --> REC[Recommendation service: 40/35/25, safety gate, caps]
  FI --> REC
  AL --> REC
  REC --> N[optional narrative pass, validated]
  N --> C[completed: risk_reports, fit_assessments, alignment_assessments, analysis.recommendation]
  C --> REP[GET /reports/id: PRD §11 + explainability + next steps]
```

The engines are independent pure functions of `(job, evidence, own snapshot, LLM signals)`; only the recommendation service combines them. Every provider failure degrades the run (recorded in `analysis.degradations` and disclosed) rather than failing it.

## 4. Configuration

| Source | Holds | Accessed via |
|---|---|---|
| Environment / `backend/.env` | Secrets, URLs, provider switches | `get_settings()` (validated; values never printed) |
| `config_file.json` | Routes, rate limits, timeouts, later weights and thresholds | `config_loader` |
| `general_data.json` | Product metadata, supported languages, later catalogues | `data_loader` |
| `VERSION` (repo root) | Product version (API and extension) | `settings.version`, `check_manifest.mjs` |

Tests set `ENV_FILE=""`, so `backend/.env` is never read and Supabase or paid APIs are never used.

## 5. Database access

- `DATABASE_URL` is normalized to `postgresql+psycopg://…`, with `sslmode=require` added for non-local hosts.
- Each new connection runs `SET search_path TO "worthjob", public`, which works through Supabase's session pooler.
- The pool is small (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=2`) with `pool_pre_ping`, because Supabase plans limit connections.
- psycopg's async mode needs a **selector** event loop. On Windows, `main.py` sets the selector policy, and uvicorn runs with `loop="asyncio:SelectorEventLoop"`.

## 6. Error model

All errors return `{"error_code": "...", "message": "..."}` (plus optional `details` for validation, listing field names only, never submitted values). Unexpected exceptions are logged server-side and returned as a generic `INTERNAL_ERROR`. Error codes are catalogued in `API.md` from Phase 1.

## 7. Security boundaries (Phase 0)

- The extension has only `storage` and `sidePanel` permissions, and host permission for the backend origin only. The CSP forbids inline and remote scripts.
- CORS allows only `ALLOWED_ORIGINS`.
- The Docker image runs as a non-root user and contains no `.env` (checked in CI).
- No Supabase, Gemini or Tavily keys are ever shipped to the extension.

See plan §4.5 and, from Phase 1, `SECURITY_PRIVACY.md`.

## 8. Deployment topology (current)

Local only (ADR-012): the API runs on the developer machine (Docker or Python) and the extension is loaded unpacked; the database and storage are the hosted Supabase project. See [DEPLOYMENT.md](DEPLOYMENT.md).
