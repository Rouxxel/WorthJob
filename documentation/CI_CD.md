# WorthJob — CI/CD

Decision: ADR-013. Specification: plan §4.8.

## 1. Principles

- CI runs with **fake AI/research providers and no repository secrets**. The Gemini, Tavily and Supabase credentials are never needed.
- The integration database is a throwaway `supabase/postgres` service container, never the Supabase project.
- Actions are pinned to major versions. Workflows default to `permissions: contents: read`. A newer push cancels the previous run (`concurrency`).
- CD produces **versioned release artifacts** that are deployed **locally** (ADR-012). Nothing deploys automatically.

## 2. Workflows

| Workflow | Trigger | Jobs | Required? |
|---|---|---|---|
| `ci-backend.yml` | push to `main`, PRs touching `backend/`, `migrations/`, `scripts/`, `VERSION` | **lint** (ruff check + format, pylint ≥ 9.0) · **unit** (fast, no gate) · **integration** (Postgres service; unit + integration with the 80% coverage gate, `coverage.xml` artifact) · **migrations-sql** (Alembic up/down/up, exported SQL in sync, SQL only in `migrations/`, SQL-built schema equals Alembic schema, RLS on every table, nothing in `public`, seeds apply) · **docker** (build from repo root, no `.env` in image, `/health` smoke test) · **hygiene** (no template leftovers) | Yes |
| `ci-extension.yml` | push/PRs touching `extension/`, `VERSION` | Template hygiene, `npm run check` (MV3, permissions, CSP, version = `VERSION`), `npm test`, `npm run package` (zip artifact) | Yes |
| `ci-docs.yml` | push/PRs touching `*.md` | `markdownlint-cli2@0.24.1`, `scripts/check_md_links.mjs` | Yes |
| `security.yml` | every PR, push to `main`, weekly | **secret-scan** (gitleaks 8.30.1, full history, redacted) · dependency-audit (`pip-audit`) · CodeQL (Python, JS) | Secret scan: yes. Others: advisory. |
| `eval.yml` | manual + nightly | Engine evaluation harness (placeholder until Phase 5; "no tests" is accepted) | No |
| `release.yml` | tag `vX.Y.Z` | Verifies the tag matches `VERSION`; builds `worthjob-api-X.Y.Z.tar.gz` (Docker image), `worthjob-extension-X.Y.Z.zip` and `worthjob-migrations-X.Y.Z.zip`; release notes from `CHANGELOG.md`; GitHub Release | — |

Other automation: `dependabot.yml` (weekly pip and GitHub Actions updates, **7-day cooldown**), `pull_request_template.md` (Definition of Done checklist), `.pre-commit-config.yaml` (ruff, gitleaks, template check, SQL location).

## 3. Running CI locally

```powershell
scripts\ci_local.ps1                    # Windows
scripts\ci_local.ps1 -SkipDocker        # faster
```

```bash
scripts/ci_local.sh [--skip-integration] [--skip-docker] [--skip-docs]
```

These scripts run the same lint, tests, migration checks, template check, extension checks, docs checks and Docker build, using the throwaway test database (started and stopped automatically). They never read `backend/.env`.

Workflow files themselves can be linted with `docker run --rm -v "${PWD}:/repo" -w /repo rhysd/actionlint:1.7.7`.

## 4. Reading failures

| Failing job | Usually means | Fix locally with |
|---|---|---|
| lint | Style or lint issue | `ruff format .` then `ruff check --fix .` |
| integration (coverage) | New code without tests | `pytest -m "unit or integration" --cov` (test DB running) and read the "Missing" column |
| migrations-sql "outdated" | Revision committed without its SQL, or SQL edited by hand | `python scripts/export_sql_migrations.py`, commit the result |
| migrations-sql "Tables without RLS" | A new table lacks `ENABLE ROW LEVEL SECURITY` | Add it to the revision and re-export |
| docker ".env in image" | `.dockerignore` regression | Restore the `**/.env` exclusions |
| hygiene | Template wording came back | Remove it, or add a justified allowlist entry |
| secret-scan | A secret was committed | **Rotate the secret first**, then remove it from history |

## 5. Release procedure (local CD)

1. Update `VERSION`, `extension/manifest.json` and `extension/package.json`, and add a `## [X.Y.Z]` section to `CHANGELOG.md`.
2. Merge to `main` with all required checks green.
3. `git tag vX.Y.Z && git push origin vX.Y.Z`.
4. `release.yml` attaches the artifacts to the GitHub Release.
5. Deploy locally: check out the tag and run `scripts/deploy_local.ps1` (or `.sh`), or load the downloaded image with `docker load < worthjob-api-X.Y.Z.tar.gz`. See [DEPLOYMENT.md](DEPLOYMENT.md).

## 6. Repository settings (owner action)

These are not changed by automation. Enable them in GitHub → Settings:

- **Branch protection on `main`:** require a PR, at least one review, and these status checks: `lint`, `unit`, `integration`, `migrations-sql`, `docker`, `hygiene` (ci-backend); `extension` (ci-extension); `docs` (ci-docs); `secret-scan` (security).
- **Code scanning:** enable it for CodeQL results. Private repositories need GitHub Advanced Security; the job is advisory until then.
