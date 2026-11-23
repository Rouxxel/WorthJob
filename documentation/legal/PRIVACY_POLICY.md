# WorthJob privacy policy (draft v2)

> **Draft: not legal advice, and not yet approved for real users.** This draft was written from what the code actually does (2026-11-23). Before publishing:
> - fill in every `[bracketed]` item;
> - have it reviewed by a qualified data-protection lawyer;
> - complete the owner checklist in [README.md](README.md).

**Controller:** [full name or company name], [postal address], [email address for privacy requests].
**Data protection officer:** [name and contact, or "not appointed (not required)"].
**Last updated:** [date of publication].

This policy covers the WorthJob Chrome extension, the WorthJob API and MCP server (`worthjob.onrender.com`) and the website (`worth-job.vercel.app`).

## 1. What WorthJob does

**WorthJob is in beta** (an early test version), and this policy is a draft under review. It may change before the final release; we'll announce changes as described in §11.

WorthJob helps you decide whether a job advertisement deserves your time. It checks three things:
- **Trust:** whether the ad looks like a scam, a ghost job or a misleading listing.
- **Candidate Fit:** how well it fits your experience.
- **Personal Alignment:** how well it matches your preferences.

It gives guidance only; it never applies to jobs for you.

## 2. The data we process, why, and on what legal basis

| Data | When | Purpose | Legal basis (GDPR art. 6(1)) |
|---|---|---|---|
| **Account:** email address, password (stored only as an Argon2id hash), optional display name, career goals and priorities you enter, plan, sign-in timestamps, failed-sign-in counter and temporary lock | You create an account and sign in | Providing your account, security (brute-force protection) | (b) contract; (f) legitimate interest in security |
| **Job links and advertisement content:** the URL, the page content WorthJob retrieves, text you paste, and with **"Analyze this page"** the visible text of the tab you chose | You start an analysis | Analysing the job | (b) contract |
| **Research about the employer:** search queries built from the **company name, job title and official website**, plus short summaries of public web pages found | During an analysis | Independent verification of the employer and the vacancy | (b) contract |
| **CV (PDF)** and the **profile extracted from it** (skills, experience, education, languages, projects) | Only if you upload a CV | Candidate Fit | (a) consent, which you can withdraw by deleting the CV |
| **Questionnaire answers:** work preferences, salary expectations, values, dealbreakers, career direction | Only if you answer | Personal Alignment | (a) consent, which you can withdraw by deleting or changing the answers |
| **Reports** and the profile and preference **snapshot** each report used | After each analysis | Showing your results and history consistently | (b) contract |
| **Feedback on a report:** whether it was useful, whether it changed your decision, an optional "inaccurate finding" flag and an optional comment | Only if you send it | Improving accuracy | (f) legitimate interest in improving the service |
| **Usage events:** for example "account created", "job scan completed", "report viewed", with a timestamp and your account id. Before sign-in, a random install id is used instead. Personal fields are stripped before storage | While you use WorthJob | Product statistics | (f) legitimate interest. You can object (§7) |
| **API and MCP (MCP plan):** API keys (stored only as a keyed fingerprint (HMAC) plus their first characters), connected AI apps (name, return address), hashed sign-in codes and tokens, and API investigations (job URL, advertisement text, evidence, results), linked to the key or app that created them | Only if you use the API or MCP | Providing API and MCP access, quota and abuse prevention | (b) contract; (f) security |
| **Your own LLM key** (API/MCP "full mode") | Only if you send it | Running the analysis on your LLM provider | (b) contract. It's **held in memory for that one analysis only**, never stored or logged |
| **Technical data:** IP address, time and the address requested. On the website, clicking **Add to Chrome** also sends one request to the API server (`/health`, with no cookies or personal data) to wake it up | Every request | Delivering the service, rate limiting, security | (f) legitimate interest in security and operation |

**What WorthJob never does:**
- **Protected characteristics:** it never asks for, infers or uses them (age, date of birth, gender, nationality, ethnicity, religion, marital status, health, disability, photo). If your CV contains them, they are ignored and not used in any score.
- **LinkedIn:** it never reads LinkedIn pages automatically.
- **Other uses:** it never sells your data, uses it for advertising, or shares it with employers or recruiters.

## 3. Who receives data (processors)

WorthJob uses these service providers, each under a data processing agreement. The full list with locations is in [SUBPROCESSORS.md](SUBPROCESSORS.md).

| Provider | What they receive | Purpose |
|---|---|---|
| **Supabase** (EU, Ireland) | Everything stored in your account, including your CV file in a private bucket | Database and file storage |
| **Render** ([region to confirm]) | All requests to the API, while they're processed; service logs | Hosting the API |
| **Google (Gemini API)** | Advertisement text and extracted job details; employer-research summaries; your CV text **with contact details removed** (email, phone, links, addresses) when you upload it; the extracted CV profile; your questionnaire answers **except your salary expectations** | Extracting structured information, interpreting evidence, explaining results |
| **Tavily** | Search queries (company name, job title, official domain) and, when a page can't be read directly, the **job URL**. **Never your CV, preferences or account data** | Independent employer research |
| **Vercel** | Requests to the website (IP address, browser information) | Hosting the website |
| **Your chosen LLM provider** (API/MCP full mode only) | The same job data as Google above, sent with **your** key | The provider you chose processes it under **your** agreement with them |

[Owner: confirm that Google is used under paid, enterprise-grade terms (the free Gemini API tier allows Google to use content to improve its products), and that every provider has signed a DPA.]

## 4. International transfers

Some providers (Google, Tavily, Vercel and Render, depending on region) are based in or may process data in the **United States** or other countries outside the EU/EEA. Transfers rely on [the EU–US Data Privacy Framework for certified providers / Standard Contractual Clauses (EU Commission decision 2021/914)]. [Owner: confirm per provider; see SUBPROCESSORS.md.]

## 5. How long we keep data

| Data | Kept until |
|---|---|
| Account data | You delete your account, which permanently erases your data |
| CV file and extracted profile | You delete or replace the CV (a replaced file is deleted immediately) |
| Questionnaire answers | You change or delete them, or delete your account |
| Reports and their snapshots | You delete the report (permanently erased 7 days later) or your account |
| Failed analyses | 30 days |
| API and MCP investigations | 30 days |
| Cached employer research (public web results, no personal data) | 48 hours |
| API sign-in codes / access tokens / refresh tokens | 5 minutes / 1 hour / 30 days, or until revoked |
| Usage events | [period to decide, e.g. 24 months, or until account deletion for account-linked events] |
| Application logs (no CV text, emails, passwords, tokens, API keys or IP addresses) | 14 days |
| Hosting providers' request logs (may include IP addresses) | According to the provider's retention ([to confirm]) |

## 6. Data on your device (the extension)

The extension keeps these in Chrome's local extension storage, on your device only:
- your sign-in token (valid 24 hours);
- a copy of your account details (email, plan);
- the server address;
- the analysis currently in progress;
- a random install id for statistics;
- whether you hid the beta notice.

It uses no cookies and no trackers. Signing out removes the token and account details. The website sets no cookies (see [COOKIES.md](COOKIES.md)).

## 7. Your rights

Under the GDPR you have the right to:
- **access** your data and get a **copy** (art. 15, 20);
- **correct** it (art. 16);
- have it **deleted** (art. 17). You can delete reports, your CV, your preferences or your whole account yourself in the extension's Settings;
- **restrict** processing (art. 18);
- **object** to processing based on legitimate interest, including usage statistics (art. 21);
- **withdraw consent** at any time (CV, questionnaire), without affecting earlier processing;
- **complain** to a supervisory authority, in particular in your country of residence ([competent authority of the controller: name and website]).

To exercise any right, email [privacy email]. We answer within one month.

## 8. Automated assessment

WorthJob's scores and recommendations are produced automatically, at your request, to help **you** decide. They aren't decisions about you, aren't shared with employers and have no legal or similarly significant effect, so GDPR art. 22 doesn't apply. You can always see the evidence and reasoning behind a result in the full report.

## 9. Security

- **In transit:** all connections use HTTPS/TLS.
- **Credentials:** passwords are hashed with Argon2id. API keys, sign-in codes and tokens are stored only as keyed fingerprints.
- **Storage:** the CV bucket is private, and only the WorthJob server can access the database (row-level security, no public access).
- **Logs:** they never contain CV text, passwords, tokens or API keys.
- **Accounts:** sign-in attempts and API-key guessing are limited.

## 10. Children

WorthJob isn't intended for anyone under **16**, and we don't knowingly process their data.

## 11. Changes

We'll announce material changes in the extension or on the website before they take effect. The date at the top shows the current version.
