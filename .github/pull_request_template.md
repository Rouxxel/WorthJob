## What and why

<!-- What does this change do, and why? Link the plan phase (documentation/IMPLEMENTATION_PLAN.md). -->

## Definition of Done (IMPLEMENTATION_PLAN.md §5.4)

- [ ] Follows the backend/extension conventions (config-driven routers, one endpoint per file, model split, header docstrings)
- [ ] Unit/integration tests added or updated; all required CI checks are green; coverage gates met
- [ ] Schema changes include the Alembic revision **and** `migrations/NNNN_<slug>.up.sql` / `.down.sql`
- [ ] `API.md` / `DATA_MODEL.md` / `SCORING_METHODOLOGY.md` / `AI_PROMPTS.md` updated where relevant
- [ ] New env vars added to `backend/.env.example` and documented in `DEVELOPMENT.md`
- [ ] `CHANGELOG.md` entry added
- [ ] No secrets, CV content or personal data in code, fixtures or logs
- [ ] No new template/example/demo leftovers (allowlist additions are justified below)
- [ ] Phase exit criteria demonstrated (manually or by test)

## How it was tested

<!-- Commands run, screenshots of the extension, etc. -->
