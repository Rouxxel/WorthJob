# WorthJob — AI prompts

**Version:** 2 (Phase 6). Updated in Phases 5–8 as engine prompts are added (plan §5.1).

Prompt files live in `backend/src/prompts/<prompt_id>.v<version>.md`; the active versions are set in `prompt_service.ACTIVE_VERSIONS`. The versions used are stored on every investigation (`investigations.prompt_versions`), so results stay reproducible. **Never edit a released prompt in place: add a new version file.**

## 1. Shared guardrails

| Guardrail | How it's enforced |
|---|---|
| Job pages and research snippets are **untrusted data** (prompt injection) | Content goes inside the `untrusted_job_advertisement` / `context_json` blocks; the prompt says never to follow instructions found there; `prompt_service.neutralize` removes any fence-tag look-alikes from content, so it can't close the block (unit-tested with an injection fixture) |
| Output is structured | JSON mode plus an inlined JSON Schema; Pydantic validation is authoritative; one repair attempt, then `LLM_OUTPUT_INVALID` |
| No invented facts | The prompt says unknown means `null` / `"unknown"`; in code, `verified_fact` without a valid evidence id becomes `ai_interpretation` (`findings.validate_findings`) |
| Safety-gate integrity | In code, `critical` severity needs evidence and confidence ≥ medium, otherwise it's lowered to `high` |
| Size limits | Job text ≤ 20,000 characters, context JSON ≤ 30,000 characters per prompt |
| Data minimization | Job prompts contain **only** job, company and evidence data. The CV prompt receives **redacted** CV text only; preferences are never sent (integration-tested). Fit and Alignment prompts (Phase 7) will use the structured profile, not raw CV text |
| Low temperature | `temperature = 0.2` |

## 2. Prompts

### `job_normalization` v1

| | |
|---|---|
| Pipeline stage | `extracting` (PRD §14 step 5) |
| Inputs | Extracted page or pasted text (untrusted), plus deterministic extraction hints (title, company, location, salary, dates) |
| Output schema | `src/models/llm/analysis_schemas.py` → `JobNormalization`: title, company, company website, location, work mode, employment type, seniority, salary, responsibilities, requirements (must/nice/unknown), recruitment process, contact channels, risk hypotheses, research queries (≤ 8) |
| On failure | Falls back to deterministic extraction; degradation `normalization:<code>` |
| Known failure modes | Site name taken as company on aggregator pages; salary period ambiguity (monthly vs annual) |

### `evidence_analysis` v1

| | |
|---|---|
| Pipeline stage | `analyzing` (PRD §14 step 8) |
| Inputs | Normalized job (without research queries), numbered evidence (`ev_0` = the advertisement; others from research: id, source type, URL, title, snippet, reliability), plus the job text (untrusted) |
| Output schema | `EvidenceAnalysis`: company identity confirmed (yes/no/unknown), official website, vacancy on official site (yes/no/unknown/not_checked), findings (category, signal, statement, type, direction, severity, confidence, evidence ids), unknowns |
| On failure | `evidence_analysis.available = false` and an unknown is added; degradation `evidence_analysis:<code>` |
| Known failure modes | Treating search snippets as facts (mitigated by the evidence-id rule); over-flagging long-running listings |

### `cv_extraction` v1 (Phase 6)

| | |
|---|---|
| When | Background CV parse after upload |
| Inputs | CV text **after redaction** of contact details, fenced in `untrusted_cv_text`; no other user data |
| Output schema | `src/models/llm/candidate_schemas.py → CandidateProfile` (no protected characteristics; unknown fields rejected) |
| Rules | Extract only what's stated; never guess levels, dates or seniority; ignore protected characteristics and personal data; leave `explicitly_lacking_skills` empty |
| On failure | The CV is marked `failed` with "try uploading it again later"; nothing is stored |
| Known failure modes | Multi-column layouts lose reading order in `pypdf`; skill lists in images are missed |

### Trust signals (Phase 5)

The Trust Engine adds **no new prompt**. It consumes `evidence_analysis` findings with `category` = `scam` / `ghost_job` / `transparency`, plus `company_identity_confirmed` and `vacancy_on_official_site`, and combines them with deterministic ad-text detectors. Scores are never taken from the model ([SCORING_METHODOLOGY.md](SCORING_METHODOLOGY.md)).

## 3. Providers and versions

| Setting | Provider | Notes |
|---|---|---|
| `LLM_PROVIDER=gemini` | Gemini REST `models/{GEMINI_MODEL}:generateContent` | Key in the `x-goog-api-key` header; retries on 429/5xx/timeouts (`GEMINI_MAX_RETRIES`); a persistent 429 becomes `PROVIDER_QUOTA_EXCEEDED` |
| `LLM_PROVIDER=fake` | `FakeLLMProvider` | Deterministic; reads only the `context_json` block |
| `RESEARCH_PROVIDER=tavily` | Tavily REST `/search` | Bearer key; basic depth; no raw page content; snippets ≤ 500 characters |
| `RESEARCH_PROVIDER=fake` | `FakeResearchProvider` | Synthetic `*.example` results |

`investigations.engine_versions` records `llm` (`provider:model`) and `research`. `investigations.prompt_versions` records `{prompt_id: "v<n>"}`.

## 4. Changing a prompt

1. Copy the file to `<prompt_id>.v<n+1>.md`, update its header and edit it.
2. Bump `ACTIVE_VERSIONS`.
3. Run the unit tests (fencing, fake outputs) and the evaluation harness (`pytest -m eval`, Phase 5+).
4. Check the change locally with real keys (`pytest -m live`).
5. Update this document and `CHANGELOG.md`.
