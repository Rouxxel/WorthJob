# WorthJob

> **Beta:** WorthJob is an early test version, not a finished product. Results can be wrong or incomplete, features and plans may change, and the [legal documents](documentation/legal/README.md) are drafts under review.

**Know if a job is worth your time.**

WorthJob is a personal AI career filter. It investigates job advertisements, checks employer credibility, evaluates your qualifications, and determines whether an opportunity fits your career goals and preferences. Every investigation answers three questions — *Can I trust it? Am I a good fit? Is it right for me?* — and gives one clear conclusion. See the [PRD](documentation/PRD.md).

> **Status:** Phases 0–2 of the [implementation plan](documentation/IMPLEMENTATION_PLAN.md) are done: foundation, CI/CD, the database schema on Supabase, accounts, the end-to-end investigation flow, and **safe job retrieval** (SSRF-guarded fetching, JSON-LD/text extraction, pasted-description fallback). Investigations also run AI normalization (Gemini) and independent research (Tavily), with offline fakes, and store evidence with source links. The **Trust Engine** scores scam risk, ghost-job risk and employer transparency, and gives a Trust-only recommendation with evidence-backed warnings. Users can upload a CV (stored privately, redacted before AI processing, reviewed and corrected by the user) and fill in a skippable preferences questionnaire. The **Candidate Fit** and **Personal Alignment** engines score each job against the reviewed CV profile and the preferences snapshot, showing unverified requirements and unknown preferences explicitly. The **recommendation engine** combines them (40/35/25) behind a trust safety gate into one of five labels, with explainability, evidence links and next steps.

## Architecture

```mermaid
graph LR
  EXT[Chrome extension<br/>MV3 side panel] -->|HTTPS + JWT| API[FastAPI backend<br/>runs locally]
  API -->|SQLAlchemy + psycopg| DB[(Supabase PostgreSQL<br/>schema worthjob)]
  API -->|S3 API, Phase 6| ST[(Supabase Storage<br/>private CV bucket)]
  API -->|Phase 4| GEM[Google Gemini]
  API -->|Phase 4| TAV[Tavily]
```

The extension only talks to the WorthJob API. Database and storage credentials and AI keys stay on the backend. More detail: [ARCHITECTURE.md](documentation/ARCHITECTURE.md).

## Repository layout

| Path | What |
|---|---|
| [`backend/`](backend/README.md) | FastAPI API (Python 3.12) |
| [`extension/`](extension/README.md) | Chrome extension (Manifest V3 side panel, vanilla JS, no build step) |
| [`migrations/`](migrations/README.md) | **All SQL**: Alembic environment and revisions, plus exported `.up.sql` / `.down.sql` files |
| [`scripts/`](scripts/) | Local CI, local deployment, SQL export and repository checks |
| [`documentation/`](documentation/) | PRD, implementation plan, architecture, ADRs and guides |
| `.github/` | CI/CD workflows, Dependabot, PR template |
| `VERSION` | Single source of truth for the product version |

## Quick start (local)

Prerequisites: Python 3.12, Node.js 22, Docker Desktop, Google Chrome. Full guide: [DEVELOPMENT.md](documentation/DEVELOPMENT.md).

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows (Unix: source .venv/bin/activate)
pip install -r requirements-dev.txt
cp .env.example .env              # then fill in JWT_SECRET and your Supabase DATABASE_URL
python main.py                    # http://127.0.0.1:8000/health and /docs
```

Load the extension: `chrome://extensions` → Developer mode → **Load unpacked** → select `extension/`.

Run every CI check locally: `scripts/ci_local.ps1` (Windows) or `scripts/ci_local.sh` (Unix).

## Documentation

| Document | Purpose |
|---|---|
| [PRD](documentation/PRD.md) | Product requirements |
| [Implementation plan](documentation/IMPLEMENTATION_PLAN.md) | Phases, decisions, specifications, status |
| [Architecture](documentation/ARCHITECTURE.md) | Components, flows, provider abstraction |
| [ADRs](documentation/adr/) | Architecture decision records |
| [Development](documentation/DEVELOPMENT.md) | Local setup, environment variables, commands |
| [Testing](documentation/TESTING.md) | Test layers, markers, coverage gates |
| [CI/CD](documentation/CI_CD.md) | Workflows, required checks, releases |
| [Deployment](documentation/DEPLOYMENT.md) | Local deployment with Supabase |
| [API](documentation/API.md) | Endpoints, schemas, error codes |
| [Extension](documentation/EXTENSION.md) | Pages, flows, storage keys, permissions |
| [Known gaps](documentation/GAPS.md) | Open gaps, owners and targets |
| [AI prompts](documentation/AI_PROMPTS.md) | Prompt versions, guardrails, providers |
| [Scoring methodology](documentation/SCORING_METHODOLOGY.md) | Trust signals, formulas, guardrails, worked example |
| [Privacy notice (draft)](documentation/user/PRIVACY_NOTICE.md) | User-facing data processing notice, pending legal review |
| [User guide](documentation/user/USER_GUIDE.md) | How to read a report |
| [Analytics](documentation/ANALYTICS.md) | Event dictionary, metrics, privacy guarantees |
| [Roadmap](documentation/ROADMAP.md) | Planned: MCP tier (Pro + MCP, €14.99), Stripe payments, donations |
| [MCP implementation plan](documentation/MCP_IMPLEMENTATION_PLAN.md) | Phases M0–M8 for the MCP layer and public API |
| [Public API v1](documentation/API_V1.md) | REST API for automated workflows (MCP plan) |
| [MCP server](documentation/MCP.md) | Connect AI agents to WorthJob (MCP plan) |
| [Data model](documentation/DATA_MODEL.md) | Tables, constraints, migration history |
| [Security & privacy](documentation/SECURITY_PRIVACY.md) | Auth design, Supabase posture, logging and secrets rules |
| [Migrations](migrations/README.md) | Schema-change workflow and SQL rules |
| [AGENTS.md](AGENTS.md) | Commands and conventions for contributors |
| [CHANGELOG](CHANGELOG.md) | Release history |
