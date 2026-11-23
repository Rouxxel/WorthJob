# Architecture Decision Records

Format: **Status / Context / Decision / Consequences / Alternatives** (plan §5.3). Add a new ADR whenever a decision in the plan changes.

| ADR | Title |
|---|---|
| [ADR-0001](0001-backend-from-template.md) | Build the backend and extension from the existing templates |
| [ADR-0002](0002-supabase-postgres-sqlalchemy-alembic.md) | Supabase PostgreSQL with SQLAlchemy 2 (async), psycopg 3 and Alembic |
| [ADR-0003](0003-in-process-investigation-runner.md) | Run investigations as in-process background tasks |
| [ADR-0004](0004-side-panel-and-extension-pages.md) | Side panel as the main UI; report and onboarding as extension pages |
| [ADR-0005](0005-email-password-jwt-auth.md) | Email + password with Argon2id and short-lived JWTs |
| [ADR-0006](0006-deterministic-scoring.md) | LLMs extract signals; deterministic code computes scores |
| [ADR-0007](0007-provider-abstraction.md) | Provider abstraction with real and fake implementations |
| [ADR-0008](0008-cv-storage-supabase-bucket.md) | CV storage in a private Supabase Storage bucket |
| [ADR-0009](0009-epistemic-finding-types.md) | Every finding carries an epistemic type |
| [ADR-0010](0010-redis-optional.md) | Redis stays optional and disabled for the MVP |
| [ADR-0011](0011-untrusted-content-handling.md) | Untrusted content is never rendered as HTML |
| [ADR-0012](0012-local-first-deployment.md) | Local-first deployment |
| [ADR-0013](0013-ci-cd-github-actions.md) | CI/CD with GitHub Actions; CD produces release artifacts |
| [ADR-0014](0014-sql-in-root-migrations-folder.md) | All SQL lives in the root migrations/ folder |
| [ADR-0015](0015-supabase-data-platform.md) | Supabase is the data platform |
| [ADR-0016](0016-provider-rest-clients.md) | Call Gemini and Tavily over REST with httpx instead of SDKs |
| [ADR-0017](0017-mcp-adapter-over-public-api.md) | The MCP server is a thin adapter over a public REST API v1 |
| [ADR-0018](0018-mcp-mounted-in-fastapi.md) | Mount the MCP server inside the FastAPI app at /mcp |
| [ADR-0019](0019-evidence-mode-not-sampling.md) | "Caller brings the LLM" means evidence mode, not MCP sampling |
| [ADR-0020](0020-api-keys-hmac.md) | API keys (HMAC-hashed, scoped, revocable) for the public API and MCP |
| [ADR-0021](0021-separate-mcp-quota.md) | A separate MCP quota metered in investigation units |
| [ADR-0022](0022-versioned-output-contract.md) | A versioned output contract (EvidenceReportV1) |
| [ADR-0023](0023-postgres-job-queue.md) | A durable Postgres-backed job queue and worker process |
| [ADR-0024](0024-stateless-api-investigations.md) | API investigations carry no personal data and expire |
| [ADR-0025](0025-api-policy-parity.md) | The API and MCP follow the extension's retrieval policy |
| [ADR-0026](0026-supabase-auth-oauth-for-mcp.md) | Supabase Auth is the OAuth 2.1 authorization server for MCP |
