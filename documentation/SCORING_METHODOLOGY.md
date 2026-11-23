# WorthJob — Scoring methodology

**Version:** 3 (Phase 8: Trust `trust-1.0`, Fit `fit-1.0`, Alignment `alignment-1.0`, Recommendation `recommendation-1.0`).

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

## 5. Trust-only label (`interim_label`, used before Phase 8 and for the Trust card)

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

## 7. Worked example: Trust (eval fixture `scam_training_fee`)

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

## 8. Candidate Fit (`fit-1.0`, `src/engines/fit_engine.py`)

**Inputs:** the normalized job requirements (`{text, importance}`), the **candidate profile snapshot** taken when the analysis started, and the LLM mapping (`fit_mapping.v1`). It never reads another engine's output.

| State | Credit | Weight factor | Meaning |
|---|---|---|---|
| `confirmed_by_cv` | 1.0 | 1 | The CV-derived profile shows it |
| `confirmed_by_user` | 0.9 | 1 | Only a skill the user added shows it |
| `partially_met` | 0.5 | 1 | Related but weaker evidence (a gap) |
| `explicitly_lacking` | 0.0 | 1 | The user said they don't have it (a gap) |
| `not_mentioned` | 0.5 | **0.3** | **Unverified, not missing** (PRD §6.2) |

**Importance weights:** must 3, unknown 2, nice 1.

**Fit score** = `100 · Σ(w · f · credit) / Σ(w · f)`, then seniority adjustment (match +5, candidate below −10, candidate above −5), clamped to 0–100.

**Code-level rules:**
- A requirement matching an `explicitly_lacking_skills` entry is always a gap, whatever the model says.
- A "confirmed by CV" claim that points to a user-added skill becomes "confirmed by user".

**Confidence:** the share of requirements that aren't `not_mentioned`: ≥ 0.7 high, ≥ 0.4 medium, otherwise low. Manual-only profiles are capped at medium.

**Status:**

| Status | When |
|---|---|
| `unavailable` | No profile snapshot |
| `limited` | Manual-only profile, no requirements in the ad, or the model was unavailable (no score) |
| `available` | Otherwise |

**Disclaimer:** every explanation ends with *"A high fit score is not a prediction of hiring success."*

**Worked example (unit test `test_fit_states_and_score`):**
- Requirements: Python (must, CV), SQL (must, CV), Kubernetes (must, user says no), Terraform (nice, user-added), Spark (nice, not mentioned).
- Score = (3 + 3 + 0 + 0.9 + 0.15) / (3 + 3 + 3 + 1 + 0.3) = 68.4 % → 68, plus the seniority match (+5) = **73**.

## 9. Personal Alignment (`alignment-1.0`, `src/engines/alignment_engine.py`)

**Inputs:** the normalized job (with the extracted JSON-LD salary as fallback), the **preferences snapshot** (with career goals), the career direction from the candidate snapshot, and LLM signals (`alignment_signals.v1`). It never reads another engine's output.

| Dimension | Evaluated by | Rules |
|---|---|---|
| Salary | Code | Compares the top of the advertised range with the user's minimum and preferred. Monthly ×12, hourly ×2080 and daily ×220 (labelled "assumes full-time"). **A different or missing currency, or a missing period, gives `unknown`; currencies are never converted.** Below minimum → conflict and the `salary_below_minimum` dealbreaker is triggered |
| Work mode / employment type | Code | Match if the job's value is in the user's accepted list; unknown if not stated |
| Location | Code | Remote → match; a preferred location → match; otherwise relocation `yes` → match, `no` → conflict, `maybe` → unknown |
| Company size, company stage (separately), culture, management style, team structure, hierarchy, ways of working, hours, overtime, benefits, career development | LLM signal | Only the dimensions the user answered. A match or conflict **without valid evidence becomes `unknown`** (never inferred, PRD §6.3) |
| Role intent | LLM signal | The role's responsibilities against the user's career direction and goals (PRD §7.2) |

**Weights:** salary, work mode and role intent 2; location and employment type 1.5; others 1. Value priorities add weight to related dimensions by rank (+1.0, 0.8, 0.6, 0.4, 0.2): for example work-life balance boosts hours and overtime, and autonomy boosts management style and hierarchy.

**Alignment score** = `100 · Σ w(match) / Σ w(known)`. **Unknown dimensions are excluded** from the score and listed in the report.

**Confidence:** the share of assessed dimensions that are known: ≥ 0.7 high, ≥ 0.4 medium, otherwise low.

**Status:** `unavailable` without preferences; `limited` when nothing could be compared; `available` otherwise.

**Dealbreakers:**

| Dealbreaker | How it's decided | Statuses |
|---|---|---|
| `salary_below_minimum` | Code | triggered / clear / unknown (no salary) |
| `no_salary_transparency` | Code | triggered when no salary is stated |
| `no_remote_flexibility` | Code | triggered when onsite only and the user doesn't accept onsite |
| Others | LLM | triggered (needs evidence, otherwise lowered to `possible`), possible, clear, unknown. `unclear_responsibilities` is `possible` when no responsibilities are listed |

A triggered dealbreaker caps the overall label at Low Priority in Phase 8 (§4.4); possible and unknown ones become verification questions.

## 10. Fairness policy

- **No protected characteristics** in any profile, prompt input or score:
  - The `CandidateProfile` schema rejects them at any depth.
  - Contact details and a leading name line are removed before CV analysis.
  - The Fit prompt receives only the structured, user-reviewed profile.
- **Tested:** the same CV with different name, age, gender, nationality and family cues gives an identical profile, fit score and requirement mapping (`test_fairness_protected_cues_do_not_change_fit`, using fake outputs). A periodic live check with real Gemini outputs is pending (gap G-080).

## 11. Recommendation (`recommendation-1.0`, `src/services/recommendation_service.py`)

The **only** component that combines the engines. It's pure and deterministic.

1. **Overall score** = `Σ wᵢ · scoreᵢ` over the engines that have a score, with `w` = Trust 0.40, Fit 0.35, Alignment 0.25 renormalized to sum to 1 (`recommendation_weights`).
2. **Base label** from `label_thresholds`: ≥ 80 Strong Opportunity · ≥ 65 Worth Considering · ≥ 50 Proceed With Caution · otherwise Low Priority.
3. **Gates, in order:**
   - **Safety gate:** any critical flag → **Do Not Apply**; otherwise trust < 25 → **Do Not Apply**.
   - Triggered dealbreaker → at most Low Priority.
   - High trust concern → at most Proceed With Caution.
   - Low overall confidence → at most Proceed With Caution.
4. **Confidence** = the lowest confidence among the engines used, minus one level for each of Fit or Alignment that couldn't be used.

### Decision table (each row is a unit test in `test_recommendation.py`)

| Trust | Fit | Alignment | Other | Label | Gate |
|---|---|---|---|---|---|
| 90 | 90 | 90 | – | Strong Opportunity | – |
| 80 | 79 | 79 | overall 79.4 | Worth Considering | – |
| 64 | 64 | 64 | – | Proceed With Caution | – |
| 49 | 49 | 49 | – | Low Priority | – |
| 60 | 100 | 100 | critical flag (fee request) | **Do Not Apply** | safety gate |
| 20 | 100 | 100 | – | **Do Not Apply** | safety gate (trust < 25) |
| 95 | 95 | 95 | triggered dealbreaker | Low Priority | dealbreaker cap |
| 95 | 95 | 95 | high trust concern | Proceed With Caution | trust-concern cap |
| 95 | 95 | 95 | trust confidence low | Proceed With Caution | low-confidence cap |
| 95 | – | – | no CV, no preferences | Proceed With Caution | low confidence (high − 2 levels) |

### Worked examples (one per label)

| Label | Example |
|---|---|
| **Strong Opportunity** | Verified employer, vacancy on the careers page (trust 98), Fit 85 (all must-haves confirmed), Alignment 90 → 0.4·98 + 0.35·85 + 0.25·90 = 91.0, high confidence |
| **Worth Considering** | Trust 91, Fit 70 (two must-haves unverified), Alignment 60 (hours unknown) → 76.9 |
| **Proceed With Caution** | Trust 78, no CV, no preferences → weights rebalanced to Trust only and confidence lowered two levels (low) → capped |
| **Low Priority** | Trust 95, Fit 80, Alignment 70, but the advertised maximum is below the user's minimum (dealbreaker) → capped |
| **Do Not Apply** | Integration test `test_safety_gate_overrides_excellent_fit_and_alignment`: a remote Python/SQL role with Fit ≥ 50 and Alignment 100 that asks for a 99 EUR "registration fee" → safety gate |

### Narrative pass (optional, `scoring.narrative_enabled`, default off)

- Gemini rewrites the explanation using only numbered items (positives, concerns, unknowns).
- Code validation:
  - every sentence cites at least one item id;
  - every number must appear in the cited items or the template;
  - at most 6 sentences.
- Anything invalid falls back to the template explanation (unit-tested).

## 11b. Evidence mode (public API / MCP, ADR-0019)

Public API and MCP investigations run **without any LLM call**:
- Job fields come from deterministic extraction (JSON-LD, page text).
- The Trust engine runs on its deterministic signals only (`evidence_analysis = {}`): fee and payment requests, contact channels, dates and listing age, official-domain and careers-page evidence, research coverage.
- **Confidence is capped at `medium`**, because no evidence interpretation ran.
- There's **no recommendation label;** the caller's own LLM decides.
- Results return each score as a number and a band: risk (scam, ghost job) is low below 35, moderate 35–64 and high from 65; quality (trust, transparency) is limited, moderate or good with the same thresholds. `trust.basis = "deterministic"`.
- **Eval:** both critical scam fixtures are still flagged in evidence mode, with no false critical flags (`test_evidence_mode_never_raises_false_critical_flags`).

## 12. Evaluation

`backend/tests/eval/trust_fixtures.json` holds 12 labelled synthetic ads (legitimate, scam, ghost-like, sparse) with expected bands, labels, critical flags and confidence. `pytest -m eval -s` prints per-fixture scores and the agreement (currently **12/12**). It runs in CI (`ci-backend` unit job), nightly (`eval.yml`) and in `scripts/ci_local`. Labelling guide: [TESTING.md](TESTING.md#eval-harness).

Thresholds are calibrated on synthetic fixtures only, so they need recalibration with real advertisements (gap G-060).
