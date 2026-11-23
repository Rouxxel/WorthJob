# WorthJob sub-processors (draft)

> **Draft.** Locations and transfer mechanisms in `[brackets]` must be confirmed against each provider's current DPA before publishing. Update this list whenever a provider is added or changed, and announce changes in advance where the terms require it.

| Provider | Service | Data | Location | Transfer safeguard | DPA |
|---|---|---|---|---|---|
| Supabase Inc. | PostgreSQL database, private file storage (CVs) | All account data, CVs, reports, API investigations | EU (AWS eu-west-1, Ireland) | Not needed for storage (EU); [SCCs for support access] | [signed?] |
| Render Services, Inc. | API hosting (processing of every request, service logs) | All data in transit to and from the API; logs | [Region: render.yaml sets none, so Render's default (Oregon, US) applies unless chosen. Recommended: Frankfurt] | [SCCs / DPF] | [signed?] |
| Google LLC / Google Ireland | Gemini API (AI) | Advertisement text, research summaries, CV text without contact details, extracted CV profile, preferences without salary | [US / global] | [DPF / SCCs] | [Cloud data processing terms; requires paid tier] |
| Tavily | Web search and extraction API | Search queries (company, job title, domain), job URLs when a page can't be read directly | [US] | [SCCs] | [signed?] |
| Vercel Inc. | Website hosting (CDN) | Website requests (IP address, browser data) | [Global edge, US company] | [DPF / SCCs] | [signed?] |
| GitHub, Inc. | Source code and documentation hosting; linked from the website | No user data (visitors of linked pages are subject to GitHub's terms) | US | — | — |

**Optional, only if enabled:** a Redis provider (`REDIS_ENABLED=true`) for caching public employer research. No personal data. [Name, location.]

**Not a sub-processor:** the LLM provider a customer chooses in API/MCP full mode. That data goes to the customer's own provider account under the customer's own agreement.
