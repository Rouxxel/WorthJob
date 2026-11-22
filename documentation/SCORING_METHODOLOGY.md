# WorthJob — Scoring methodology

**Version:** 1 (Phase 5: Trust Engine, `trust-1.0`). Fit, Alignment and the overall recommendation are added in Phases 7–8.

**Principle (ADR-009):** the LLM identifies *signals* with evidence ids, and deterministic Python (`backend/src/engines/trust_engine.py`) calculates every score. Weights and thresholds live in `config_file.json → scoring`, and the values used are stored on each investigation (`weights_used`, `engine_versions.trust`).

## 1. Inputs

| Input | Source |
|---|---|
| Advertisement text and fields (dates, salary, location) | `investigations.extracted_job` (fetched page or pasted text) |
| Normalized job (company, website, contact channels, process) | `analysis.normalized_job` (`job_normalization` prompt, or deterministic fallback) |
| AI findings, company identity, vacancy-on-official-site | `analysis.evidence_analysis` (validated: facts need evidence ids) |
| Evidence list (`ev_0` = the ad) and research coverage | `evidence` rows, `analysis.research.coverage` |

## 2. Signal catalogue

Points per severity (`finding_points`): **low 5 · medium 12 · high 25 · critical 40**.

### 2.1 Scam (deterministic detectors on the ad text, plus AI `scam` findings)

| Signal | Severity | Detects |
|---|---|---|
| `upfront_payment_request` | critical | Registration, training, processing or placement fees or deposits; "pay a fee"; buying a starter kit or equipment; gift cards, Western Union, MoneyGram |
| `sensitive_data_request` | high | Bank details, social security number, passport or national ID copy, credit card |
| `messaging_app_only_contact` | high | Applying or contact via WhatsApp, Telegram, Signal or WeChat |
| `personal_email_contact` | high | Contact email on a free mail domain (Gmail, Yahoo, Outlook, …) |
| `no_interview_hiring` | medium | "No interview required", "hired immediately" |
| `unrealistic_pay` | medium | "Earn up to $500 per day", "guaranteed income" |
| `contact_domain_mismatch` | medium | Contact email domain differs from the company's website domain |
| AI scam findings (for example impersonation) | as validated | `evidence_analysis.findings` with `category = scam` |

Deterministic findings are `verified_fact` citing **`ev_0`** (the advertisement itself says so). AI `reassurance` findings subtract half their points.

**Scam risk** = base (5, or 10 when research coverage is `none`) + Σ risk points − Σ reassurance points / 2, clamped to 0–100.

### 2.2 Ghost job

| Signal | Points | Notes |
|---|---|---|
| `listing_age` | 15 (≥ 30 days) / 30 (≥ 60 days) | From JSON-LD `datePosted`. **Guardrail G1: alone, it can't push ghost risk above 50 (medium)** |
| `listing_expired` | +35 | `validThrough` is in the past |
| `conflicting_dates` | +15 | `validThrough` earlier than `datePosted` |
| `missing_from_careers_page` | +20 | **Guardrail G2:** only when a careers page was found *and* the vacancy wasn't on it; it's a ghost signal, never a scam signal |
| Vacancy confirmed on official site | −15 | |
| AI `ghost_job` risk findings | severity points | |

**Ghost risk** = 10 + Σ other points + age points, clamped to 0–100. If the only signal is age, the result is capped at `listing_age_max_ghost` (50).

**Guardrail G3:** finding the company (official site, identity confirmed) **never lowers ghost risk** and never counts as confirming the vacancy. A separate `vacancy_not_confirmed` unknown is always added unless the vacancy itself was confirmed.

### 2.3 Employer transparency (0–100, higher is better)

| Check | Points |
|---|---|
| Company named | 10 |
| Official website found (official evidence or identity confirmed) | 15 |
| Clear responsibilities (≥ 3, or ≥ 800 characters of description) | 15 |
| Salary disclosed | 15 |
| Location stated | 10 |
| Work mode stated | 10 |
| Recruitment process described | 10 |
| Vacancy confirmed on an official source | 15 |

AI `transparency` risk findings subtract half their points.

## 3. Trust score, bands and confidence

**Trust score** = `0.5·(100 − scam) + 0.25·(100 − ghost) + 0.25·transparency` (`trust_weights`), rounded.

**Bands** (`risk_bands`): low < 35 · medium 35–64 · high ≥ 65. These apply to the risk scores, and to transparency on its own score; the extension shows plain language ("Low risk" / "Moderate risk" / "High risk"; "Limited" / "Moderate" / "Good").

**Confidence** = points for: job page fetched (1), research coverage full (1) or partial (0.5), official evidence found (1), AI evidence analysis available (1). **≥ 3 → high, ≥ 1.5 → medium, otherwise low.**

## 4. Critical flags and the safety gate

- A **critical flag** is a `critical` risk finding with **at least one evidence id** and confidence ≥ medium. Findings validation already lowers unsupported AI "critical" claims to `high` (`findings.py`).
- **Guardrail G4:** every critical flag cites evidence (deterministic flags cite `ev_0`).
- **Safety gate:** any critical flag forces **Do Not Apply**, regardless of scores (PRD §10.2).

## 5. Interim recommendation (Trust-only, until Phase 8)

| Rule | Label |
|---|---|
| Critical flag, or trust < 25 | **Do Not Apply** |
| Trust ≥ 80 | Strong Opportunity |
| 65–79 | Worth Considering |
| 50–64 | Proceed With Caution |
| < 50 | Low Priority |
| Any high or critical risk finding, **or low confidence** | Capped at **Proceed With Caution** |

The low-confidence cap came out of the evaluation: a near-empty ad ("Driver wanted. Call for details.") had no risk signals and would otherwise have scored "Worth Considering". **No evidence is not proof of safety.** The report labels this a *Trust-only assessment* (recommendation `availability = "limited"`).

## 6. Verification steps

Generated from actual risks and unknowns, for example:
- "Don't pay any fee or deposit…" (upfront payment)
- "Contact the employer only through channels listed on its official website (acme.example)" (personal email or messaging app)
- "Confirm this vacancy on acme.example's careers page." (vacancy not confirmed)
- "Ask the employer whether the role is still open (posted 82 days ago)." (listing age)
- "Ask for the salary range…" (salary missing)

## 7. Worked example (eval fixture `scam_training_fee`)

> *"Work from home as a data entry clerk! No experience needed. Earn up to $400 per day. Before starting you must pay a registration fee of $75 for your training materials. Contact our HR manager at hr.globaljobs@gmail.com."*

| Step | Value |
|---|---|
| Scam signals | `upfront_payment_request` (critical, 40) + `personal_email_contact` (high, 25) + `unrealistic_pay` (medium, 12) |
| Scam risk | 5 + 40 + 25 + 12 = **82** (high) |
| Ghost risk | **10** (no date or careers signals) |
| Transparency | **0** (no company, website, salary, location, work mode or process) |
| Trust | 0.5·18 + 0.25·90 + 0.25·0 = 31.5 → **32** |
| Critical flags | `upfront_payment_request` citing `ev_0` |
| Label | **Do Not Apply** (safety gate) |
| Verification steps | Don't pay any fee…; Find the company's official website…; Ask for the salary range… |

## 8. Evaluation

`backend/tests/eval/trust_fixtures.json` holds 12 labelled synthetic ads (legitimate, scam, ghost-like, sparse) with expected bands, labels, critical flags and confidence. `pytest -m eval -s` prints per-fixture scores and the agreement (currently **12/12**). It runs in CI (`ci-backend` unit job), nightly (`eval.yml`) and in `scripts/ci_local`. Labelling guide: [TESTING.md](TESTING.md#eval-harness).

Thresholds are calibrated on synthetic fixtures only, so they need recalibration with real advertisements (gap G-060).
