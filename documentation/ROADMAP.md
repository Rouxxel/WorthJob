# WorthJob — Roadmap (future improvements)

**Version:** 1 (2026-11-22). These items are **planned, not implemented**. The landing page lists them as "coming soon". Related gaps: G-131 (payments).

## 1. Current plans (implemented)

| Plan | Price | Analyses per day | Scores | Payment |
|---|---|---|---|---|
| Free | €0 | 5 | Trust | – |
| Plus | €1.99/month | 25 | Trust, Fit, Alignment | Display only (`users.plan` set manually) |
| Pro | €3.99/month | Unlimited | Trust, Fit, Alignment | Display only |

Accounts in `ADMIN_EMAILS` always get the highest tier (Pro), computed at request time.

## 2. MCP tier (built, not yet sold): €14.99/month

> **Status (2026-11-23):** M0–M8 are implemented and deployed behind feature flags (`MCP_ENABLED`, `MCP_OAUTH_ENABLED`). What's left before selling it is in [GAPS.md](GAPS.md) G-132; user guides are [MCP.md](MCP.md) and [API_V1.md](API_V1.md). The design notes below are the original plan; where they differ, the implementation plan's completion notes are authoritative.

The detailed, phase-by-phase plan is in [MCP_IMPLEMENTATION_PLAN.md](MCP_IMPLEMENTATION_PLAN.md) (phases M0–M8). It notes that MCP **sampling is deprecated** in protocol revision 2026-07-28, so "caller brings the LLM" is delivered as evidence mode and, later, bring your own key.

**What it is:** programmatic access to WorthJob's **investigative work**, meaning safe retrieval and extraction, independent employer research, evidence and deterministic Trust signals. AI agents and automated job-search workflows use it through an **MCP server** (Model Context Protocol, the standard way agents call external tools), backed by a public REST API with API keys.

**Why it exists:**
- **For the caller:** their agents don't spend time or tokens investigating, or applying to, jobs that aren't worth it.
- **For employers:** they don't receive applications for unsuitable or fake listings.

**What the plan includes:**
- **Everything in Pro:** unlimited extension analyses and all three scores (Trust, Candidate Fit, Personal Alignment). MCP is the **highest tier**; Pro itself doesn't include MCP access.
- **MCP / API access** with its **own quota**, counted separately from extension analyses. These flows are expected to be intensive (many jobs per run), so they're metered independently.

**Planned design:**

| Topic | Plan |
|---|---|
| Plan id | `mcp`, a new value for `users.plan`. The migration extends `ck_users_plan`. |
| Configuration | `config_file.json` → `plans.mcp`: `{label: "MCP", price_eur_month: 14.99, daily_analyses: null, features: ["trust", "fit", "alignment"], mcp: {daily_units: <tbd>, monthly_units: <tbd>}}`; Pro gets `upgrade_to: "mcp"` |
| Authentication | Per-user **API keys** (hashed at rest, shown once, revocable), separate from the extension's sign-in tokens |
| MCP tools | `investigate_job(url \| text)` starts an investigation and returns an id. `get_investigation(id)` returns status and results. `get_evidence(id)` returns sources with summaries. Optional: `check_url(url)` for a fast safety check |
| LLM usage | **Evidence mode by default:** retrieval, research, deterministic warning signs, and the Trust score with its risk bands (scam, ghost job, transparency), with **no WorthJob LLM calls**; the caller's own LLM does the reasoning. Later options: the caller supplies their own LLM key per request, or MCP *sampling*, where the agent's LLM performs the AI steps |
| Personal data | Stateless: no CV or account data is stored for API calls. A candidate profile, if sent, is used only for that request and discarded |
| Long-running work | Investigations take 30–60 s: start-and-poll, optional webhooks, and MCP tools that wait with a timeout |
| Quota and metering | MCP calls counted in their own table (calls per day and month, per API key), `429 MCP_QUOTA_EXCEEDED` when exhausted, usage shown in Settings |
| Scale prerequisite | Replace the in-memory analysis runner and rate limits with a shared queue (Redis or Postgres-backed) and multiple workers |
| Compliance | The same rules as the extension: no automated access to `manual_only_domains` (LinkedIn), the SSRF guard on every URL, and API terms that position WorthJob as a **filter, not a mass-apply tool** |

**Open questions:**
- The daily and monthly MCP call limits.
- Whether full Trust, Fit and Alignment should be available in the MCP tier using the caller's own LLM key.
- Pricing per extra call above the quota.

## 3. Payments with Stripe (planned)

| Topic | Plan |
|---|---|
| Checkout | Stripe Checkout for Plus, Pro and MCP subscriptions, started from the extension's Settings (the current "Upgrade" buttons) and from the landing page |
| Source of truth | Stripe **webhooks** (`checkout.session.completed`, `customer.subscription.updated` / `deleted`, `invoice.payment_failed`) update `users.plan`, which is never changed by the client |
| Data | New columns or table: `stripe_customer_id`, `stripe_subscription_id`, `plan_renews_at`, `plan_status`. No card data is stored; Stripe holds it |
| Self-service | Stripe Customer Portal for cancelling, changing plan, invoices and payment methods |
| Edge cases | Failed payment falls back to Free after a grace period. Downgrades take effect at the end of the billing period. Existing reports keep their plan (already recorded per investigation) |
| Tax | Stripe Tax for EU VAT, with invoices issued by Stripe |
| Security | Webhook signature verification, idempotent event handling, Stripe secret keys only in backend settings (never in the extension or frontend) |
| Legal | Update the privacy notice (Stripe as a processor), terms of service, and the refund and cancellation policy |

## 4. Donations (planned)

A **one-off donation** option for people who want to support the project without subscribing:
- **Short term:** a donation link (Stripe Payment Link, Ko-fi or Buy Me a Coffee). The landing page shows a **Donate** button when `VITE_DONATION_URL` is set, and "coming soon" otherwise.
- **Later:** Stripe Payment Links with suggested amounts, plus a thank-you page.
- No account is required, and donations don't change the user's plan.

## 5. Other planned improvements

Tracked in [GAPS.md](GAPS.md):
- Chrome Web Store listing (one-click install), then setting `VITE_CHROME_WEB_STORE_URL`.
- Cloud deployment hardening (single-instance limits, queue).
- Data export (G-100).
- Readability-style page extraction.
- Terms review for the remaining job boards (G-129).
