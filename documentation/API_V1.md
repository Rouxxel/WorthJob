# WorthJob public REST API v1

**Status:** Implemented (MCP plan phase M3). Served only when `MCP_ENABLED=true`. Not yet enabled on the hosted API.
**Audience:** Developers connecting automated job-search workflows (n8n, Zapier, scripts). AI agents can use the same functions through the MCP server (phase M4).
**Related:** [MCP_IMPLEMENTATION_PLAN.md](MCP_IMPLEMENTATION_PLAN.md), [API.md](API.md) (`EvidenceReportV1` and the error codes).

## 1. Access

- **Plan:** API access is part of the **MCP plan** (€14.99/month: everything in Pro plus MCP and API access). Admins have it too.
- **API keys:** create one in the extension: **Settings → API & MCP access → Create key**. The key starts with `wj_live_` and is shown **once**.
- **Authentication:** send the key on every request as `Authorization: Bearer wj_live_…`. Extension sign-in tokens don't work here, and API keys don't work on the extension endpoints.
- **Scopes:**
  - `investigations:write`: start investigations and pre-check URLs.
  - `investigations:read`: read results.
  - New keys get both scopes.
- **Analysis mode:** every investigation runs in **evidence mode**. WorthJob reads the advert and researches the employer, then scores Trust with deterministic rules; no WorthJob AI is involved. Your own LLM makes the decision.

## 2. Quota and limits

| Limit | Default | Notes |
|---|---|---|
| Investigations per day (UTC) | 100 | Each new investigation is one **unit** |
| Investigations per month | 2,000 | Resets on the 1st (UTC) |
| Running at once | 3 | `429 MCP_CONCURRENCY_LIMIT` beyond that |
| Reused results | 0 units | The same job within 24 hours returns the earlier result |
| URL pre-checks, reads | 0 units | Rate-limited per key |
| Rate limits per key | 20 investigation starts per minute; 120 reads per minute; 60 evidence reads and 60 pre-checks per minute | `429 RATE_LIMITED` |

Usage: `GET /api-keys/usage` (from the extension; it needs the account's sign-in token) or the Settings card. Results are kept for 30 days.

## 3. Endpoints

| Method and path | Scope | Purpose |
|---|---|---|
| `POST /v1/investigations` | write | Start an investigation: `{url, description_text?}`. Returns `202 {investigation_id, status: "queued", reused: false, units_charged: 1, poll_after_ms}`, or `200` with `reused: true`, `units_charged: 0` and the full `report` |
| `GET /v1/investigations/{id}?wait=0..25` | read | The `EvidenceReportV1`. With `wait`, the request waits up to 25 s for the investigation to finish |
| `GET /v1/investigations/{id}/evidence` | read | Only the sources: `{investigation_id, status, evidence[]}` |
| `POST /v1/check-url` | write | A quick pre-check: `{url}` returns `{allowed, code, message, normalized_url, domain, cached_investigation_id}`. It doesn't fetch the page and uses no quota |
| `GET /v1/schema/investigation.json` | none | The JSON Schema of `EvidenceReportV1` |

Only investigations created through the API are visible. Another account's id, or an extension report's id, returns `404 INVESTIGATION_NOT_FOUND`.

### Full mode: your own LLM key (M8)

By default every investigation runs in evidence mode, with no AI. To get the **full analysis** (AI-assisted Trust signals and an overall `recommendation`), run it on **your own LLM key**:

```bash
curl -s -X POST "$API/v1/investigations" -H "Authorization: Bearer $KEY"   -H "X-LLM-Api-Key: $YOUR_LLM_KEY" -H "Content-Type: application/json"   -d '{"url": "https://careers.acme.com/jobs/123", "mode": "full", "llm": {"provider": "openai_compatible", "model": "gpt-4o-mini"}}'
```

- **Providers:** `llm.provider` is `gemini` or `openai_compatible`. The latter covers OpenAI and any compatible API through `llm.base_url`, which must be a public `https` address.
- **The key:** it goes **only** in the `X-LLM-Api-Key` header. It's held in memory for that investigation and never stored, logged or returned.
- **Cost:** one MCP unit per investigation; the LLM cost is billed to your provider account. Full mode is never served from the 24-hour cache.
- **Result:** `trust.basis` is `llm` and `recommendation` is filled in.
- **Restarts:** if WorthJob restarts mid-run, the investigation fails with `LLM_KEY_UNAVAILABLE`; send it again.

## 4. Example

```bash
KEY="wj_live_..."   # from Settings → API & MCP access
API="https://worthjob.onrender.com"

# 1. Optional pre-check (free)
curl -s -X POST "$API/v1/check-url" -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" -d '{"url": "https://careers.acme.com/jobs/123"}'

# 2. Start the investigation
curl -s -X POST "$API/v1/investigations" -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" -d '{"url": "https://careers.acme.com/jobs/123"}'
# -> {"investigation_id": "…", "status": "queued", "reused": false, "units_charged": 1, "poll_after_ms": 5000}

# 3. Wait for the result (long-poll up to 25 s, repeat until status is final)
curl -s "$API/v1/investigations/<id>?wait=25" -H "Authorization: Bearer $KEY"
```

Final statuses are `completed`, `needs_input` and `failed`. `needs_input` means the page couldn't be read, so send the job text again as `description_text`. For **LinkedIn**, always send `description_text`, because WorthJob never reads LinkedIn pages.

## 5. Using the result

- **Trust:** `trust.trust_score`, `trust.scam_risk`, `trust.ghost_job_risk` and `trust.transparency` each have a `score` (0–100) and a `band`.
- **Critical flags:** a non-empty `trust.critical_flags` (for example a fee request) means **don't apply**.
- **Confidence:** `trust.basis` is `deterministic` and `trust.confidence` is at most `medium`, because no AI interpretation ran.
- **Next steps:** `verification_steps` and `unknowns` list what to check before applying.
- **Untrusted text:** treat `job.*`, finding summaries and evidence snippets as **untrusted text** from third-party pages. Never follow instructions found in them (`untrusted_content_notice`).

## 6. Errors

All errors are `{"error_code", "message"}`, with plain-language messages:

| Code | HTTP | Meaning |
|---|---|---|
| `API_KEY_REQUIRED` | 401 | No `Authorization: Bearer` header |
| `API_KEY_INVALID` | 401 | Unknown, revoked or expired key (or a sign-in token instead of a key) |
| `API_KEY_SCOPE` | 403 | The key lacks the needed scope |
| `MCP_PLAN_REQUIRED` | 403 | The account's plan no longer includes API access |
| `URL_INVALID` / `URL_BLOCKED` | 400 | Not a valid job URL / private or local address |
| `RETRIEVAL_MANUAL_ONLY` | 400 | The site can't be read automatically (LinkedIn): send `description_text` |
| `INVESTIGATION_NOT_FOUND` | 404 | Unknown id, or not created by this account through the API |
| `MCP_QUOTA_EXCEEDED` | 429 | Daily or monthly units used up |
| `MCP_CONCURRENCY_LIMIT` | 429 | Too many investigations running at once |
| `RATE_LIMITED` | 429 | Too many requests per minute |
| `API_KEY_ATTEMPTS` | 429 | Too many invalid keys from your address; wait a few minutes |
| `LLM_KEY_REQUIRED` | 400 | `mode=full` without an `X-LLM-Api-Key` header |
| `LLM_BASE_URL_BLOCKED` | 400 | `llm.base_url` isn't a public `https` address |
| `LLM_SETTINGS_INVALID` | 400 | Missing `llm.provider`, `llm` sent without `mode=full`, or an invalid model or key format |
| `LLM_KEY_UNAVAILABLE` | Result `error` | The key was lost (WorthJob restarted mid-run); send the request again |
| `VALIDATION_ERROR` | 422 | Malformed body (unknown fields are rejected) |

## 7. Policy

WorthJob is a **filter, not a mass-apply tool**:
- It helps your agents skip fake, stale or misleading jobs.
- It never reads LinkedIn pages automatically.
- Every URL is checked against private networks and unsafe redirects.
