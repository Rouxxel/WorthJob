# WorthJob — Privacy notice (draft v1)

> **Draft for legal and GDPR review (gap G-030).** Not yet approved for real users. Replace the bracketed placeholders before publishing.

**Controller:** [name, address, contact email]. **Last updated:** 2026-11-22.

## 1. What WorthJob does

WorthJob helps you decide whether a job advertisement deserves your time. It checks the advertisement's trustworthiness, how well it fits your experience, and how well it matches your preferences.

## 2. Data we process

| Data | Why | Legal basis (GDPR art. 6) |
|---|---|---|
| Email address, password (stored only as a secure hash), optional display name | Your account and sign-in | Contract (b) |
| Job advertisement links and text you submit | To analyse the job | Contract (b) |
| Your CV (PDF) and the profile extracted from it (skills, experience, education, languages, projects) | Candidate Fit analysis | Consent (a), which you can withdraw by deleting your CV |
| Your questionnaire answers (preferences, salary expectations, values, dealbreakers) | Personal Alignment analysis | Consent (a) |
| Reports and the profile and preference snapshot each report used | So past reports stay consistent | Contract (b) |
| Basic usage events (for example "account created", "job scan completed"), without the content | Improving the product | Legitimate interest (f) |

**We never collect or use protected characteristics** (such as age, date of birth, gender, nationality, ethnicity, religion, marital status, health or disability) in your profile or analysis. If they appear in your CV, they are ignored.

## 3. Third parties (processors)

| Provider | What they receive | Purpose |
|---|---|---|
| Supabase (EU region, eu-west-1) | Everything stored in your account, including your CV file in a private bucket | Database and file storage |
| Google (Gemini API) | Job advertisement text; your CV text **with contact details removed** (email, phone, links, addresses) | Extracting structured information |
| Tavily | Search queries built from the company name and job title, **never your personal data** | Independent research about the employer |

[Add: data processing agreements, international transfer safeguards, and each provider's retention terms.]

## 4. Your choices and rights

- **The CV is optional.** Without it, Candidate Fit is limited.
- **Every questionnaire question can be skipped.**
- You can **edit or delete** your profile, preferences and CV at any time in Settings. Deleting your CV removes the file and the profile extracted from it.
- WorthJob **never changes your saved preferences automatically.**
- You have the right to access, correct, delete and export your data, to restrict or object to processing, and to complain to a supervisory authority. Contact: [email].

## 5. Retention

| Data | Kept until |
|---|---|
| Account data | You delete your account |
| CV file and extracted profile | You delete or replace the CV (a replaced file is deleted immediately) |
| Reports and their snapshots | You delete the report or your account |
| Failed analyses | 30 days |
| Server logs (no CV text, emails or tokens) | 14 days |

Report and account deletion controls arrive in a later update.

## 5b. API and MCP access (MCP plan)

If you use the public API or the MCP server:
- **What's stored:** each investigation stores the job URL, the advertisement text, research evidence and the results. It's linked to your account and to the API key that created it.
- **Not used:** your CV and preferences are **never** used or included.
- **Deletion:** results are deleted after **30 days**.
- **API keys:** WorthJob stores only a fingerprint (HMAC) of each key and its first characters, never the key itself.
- **Logs:** they record which account used the service, never your keys.
- See the [API and MCP terms](API_TERMS.md).

## 6. Security

Data is encrypted in transit (HTTPS/TLS). Passwords are hashed with Argon2id. The CV storage bucket is private. Only the WorthJob server can access the database, and logs never contain CV text, passwords or tokens.

## 7. Not advice

Reports are guidance, not hiring predictions or legal advice. Always verify important information with the employer.
