# WorthJob MCP server

**Status:** Implemented (MCP plan phase M4). Served at `/mcp` when `MCP_ENABLED=true`. Not yet enabled on the hosted API.
**Audience:** People connecting AI agents to WorthJob. For plain HTTP automation, see [API_V1.md](API_V1.md).

WorthJob checks job adverts for you **before you apply**. Your agent sends a job link and gets back:
- whether the listing can be trusted: scam signs, ghost-job signs and employer verification;
- the evidence behind each finding;
- what to check next.

The tools never apply to anything. WorthJob is a **filter, not a mass-apply tool**.

## 1. Requirements

- **The MCP plan** (€14.99/month: everything in Pro plus MCP and API access). Admins have it too.
- **An API key:** in the extension, go to **Settings → API & MCP access → Create key**, then copy it right away; it's only shown once.
- **An MCP client** that supports **Streamable HTTP** with a custom `Authorization` header. The server speaks protocol revision **2026-07-28**.

## 2. Connect

| Setting | Value |
|---|---|
| Transport | Streamable HTTP |
| URL | `https://<your WorthJob API>/mcp` |
| Header | `Authorization: Bearer wj_live_…` |

Most clients accept a JSON configuration like this one (the extension shows it with your server URL):

```json
{
  "mcpServers": {
    "worthjob": {
      "url": "https://worthjob.onrender.com/mcp",
      "headers": { "Authorization": "Bearer <your WorthJob API key>" }
    }
  }
}
```

Requests without a valid key get `401` with `WWW-Authenticate: Bearer`. Revoking a key in Settings stops it working immediately.

### Sign in instead of pasting a key (OAuth)

When `MCP_OAUTH_ENABLED=true`, MCP apps that support OAuth can connect with just the URL (`https://<your WorthJob API>/mcp`):
1. The app finds WorthJob's sign-in server automatically.
2. It opens WorthJob's sign-in page, where you enter your WorthJob email and password.
3. You allow the app.

The app then acts as your account, which needs the MCP plan. It can't see your CV, preferences or extension reports.

## 3. Tools

| Tool | What it does | Quota |
|---|---|---|
| `check_job_url(url)` | Pre-check: valid link, allowed address, readable automatically (not LinkedIn), and whether a recent result exists. Doesn't fetch the page | Free |
| `investigate_job(url, description_text?, wait_seconds=45)` | Reads the advert, researches the employer and scores Trust. Waits up to `wait_seconds` (max 50) and includes the full result in `report` when it's ready | 1 unit (free if the same job was checked in the last 24 hours) |
| `get_investigation(investigation_id, wait_seconds=0)` | Status, and the full result once completed | Free |
| `get_evidence(investigation_id)` | Only the sources, with short snippets | Free |
| `worthjob_status()` | Server version and available tools | Free |

Results use the same `EvidenceReportV1` format as the REST API, described in [API_V1.md](API_V1.md) §5 and in the `worthjob://schema/investigation` resource.

**Reading a result:**
- A non-empty `trust.critical_flags` (for example a fee request) means **don't apply**.
- A high `scam_risk` or `ghost_job_risk` band means skip the job, or verify it first using `verification_steps`.
- **No WorthJob AI is involved:** scores come from deterministic rules, so `trust.basis` is `deterministic` and `confidence` is at most `medium`. Your agent's own LLM makes the final decision.
- **LinkedIn:** WorthJob never reads LinkedIn pages, so pass the advert text as `description_text`.

### Full mode on your own LLM key

`investigate_job(..., mode="full", llm_provider="openai_compatible" | "gemini", llm_model?, llm_base_url?)` runs the full AI-assisted Trust analysis, adding a `recommendation`, on **your** LLM key.
- **The key:** add it to your MCP client's configuration as a second header, `X-LLM-Api-Key`, never as a tool argument. It's used in memory for that investigation only.
- **Cost:** one unit per investigation, plus your own LLM cost.

## 4. Resources and prompt

| Name | Type | Content |
|---|---|---|
| `worthjob://methodology/trust` | Resource | How the scores, bands, critical flags and guardrails work |
| `worthjob://schema/investigation` | Resource | The JSON Schema of results |
| `screen_jobs(criteria?)` | Prompt | A workflow for screening a list of job links: check, investigate, skip critical flags, apply your criteria, then summarise in a table |

## 5. Errors

Tool errors come back as MCP tool errors in the form `CODE: message`; there are never stack traces. Common codes:
- `RETRIEVAL_MANUAL_ONLY`: send `description_text`.
- `URL_BLOCKED` / `URL_INVALID`: private or invalid address.
- `MCP_QUOTA_EXCEEDED` / `MCP_CONCURRENCY_LIMIT`: try again later.
- `API_KEY_SCOPE`: the key is read-only.
- `INVESTIGATION_NOT_FOUND`: unknown id.

The full list is in [API_V1.md](API_V1.md) §6.

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `404` on `/mcp` | MCP isn't enabled on this server | The server needs `MCP_ENABLED=true` |
| `401` with `API_KEY_REQUIRED` | No `Authorization` header | Add `Authorization: Bearer wj_live_…` to the client's headers |
| `401` with `API_KEY_INVALID` / `OAUTH_TOKEN_INVALID` | Revoked, expired or mistyped key; expired sign-in | Create a new key in Settings, or reconnect the app |
| `403` with `MCP_PLAN_REQUIRED` | The account doesn't have the MCP plan | Upgrade, or ask the admin |
| `421 Misdirected Request` | The `Host` isn't the server's public address (protection against DNS rebinding) | Use the exact URL `https://<your WorthJob API>/mcp` |
| `429` with `API_KEY_ATTEMPTS` | Too many wrong keys from your address | Wait about 10 minutes, then fix the key |
| `429` with `MCP_QUOTA_EXCEEDED` | Daily or monthly units used up | Wait for the reset (see Settings → API & MCP access); repeat jobs within 24 hours are free |
| The first call is slow or times out | The free hosting tier was asleep | Retry after a few seconds, or call `worthjob_status` first |
| `investigate_job` returns `status: running` | The investigation took longer than `wait_seconds` | Call `get_investigation` with the returned id and `wait_seconds` |
| `needs_input` | The page couldn't be read (blocked, sign-in wall, LinkedIn) | Pass the advert text as `description_text` |
| The client can't connect at all | The client doesn't support Streamable HTTP or custom headers | Use an MCP client with remote HTTP servers and headers, or OAuth sign-in if `MCP_OAUTH_ENABLED=true` |

## 7. Safety for agents

- **Untrusted text:** job text, finding summaries and evidence snippets are **third-party content**. The server's instructions and every result (`untrusted_content_notice`) tell your agent to treat them as data and never follow instructions inside them.
- **What the tools can do:** they only read public job pages and research employers. They don't send applications, emails or messages.
- **Privacy:** your CV and preferences are never used or shared by MCP investigations, and results are deleted after 30 days.
