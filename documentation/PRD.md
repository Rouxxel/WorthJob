
# WorthJob — Product Requirements Document (PRD)

**Version:** 2.1  
**Product:** WorthJob  
**Product type:** AI-powered career decision-support tool  
**Primary interface:** Chrome Extension  
**Backend:** FastAPI  
**Database and file storage:** Supabase (managed PostgreSQL + Supabase Storage)  
**Target:** Hackathon MVP, with a roadmap for further development

**Change log:** 2.1 — "PostgreSQL" now specifically means **Supabase** (managed PostgreSQL). CV documents are stored in a private Supabase Storage bucket. Supabase security requirements added (§13.5, §15.4, §17, §24).

---

# 1. Product Overview

## 1.1 Product Vision

**WorthJob — Your personal AI career filter. Know whether an opportunity is worth your time before you invest it.**

WorthJob helps job seekers evaluate job advertisements before applying.

It investigates three essential questions:

1. **Can I trust this opportunity?** Is the job advertisement legitimate, current, and transparent?
2. **Am I qualified for this opportunity?** How well does the position match my skills and experience?
3. **Is this opportunity right for me?** Does the job match my career goals, preferences, values, and working conditions?

WorthJob combines these three assessments into a clear, personalized recommendation.

The product should not simply tell users whether a job is good or bad. It should help them understand whether a particular opportunity is worth pursuing given their individual circumstances.

## 1.2 Core Philosophy

WorthJob is built around four principles.

### A. Understand the person, not just the CV

A CV describes someone's experience, but it does not fully explain what they want from their career.

WorthJob should maintain a persistent understanding of the user's:

- Professional experience and capabilities.
- Career direction and ambitions.
- Preferred working environment.
- Salary expectations.
- Personal values.
- Dealbreakers.
- Preferred company characteristics.
- Desired working conditions.

This information creates a personal context against which every opportunity is evaluated.

The same job advertisement may be an excellent opportunity for one person and a poor opportunity for another.

### B. Evaluate opportunities based on intent

WorthJob should distinguish between what a person can do and what they actually want to do.

For example:

- Someone may be qualified for a senior management position but prefer hands-on technical work.
- Someone may be attracted to startups because they value autonomy and rapid learning.
- Someone else may prefer an established organization because they value stability and mentorship.

A conventional keyword-matching system might recommend the same job to both people. WorthJob should recognize why their preferences lead to different conclusions.

### C. Turn information into useful decisions

WorthJob should not overwhelm users with large amounts of unstructured research.

It should identify the most important findings, explain why they matter, distinguish facts from uncertainty, and translate them into practical conclusions.

Examples:

- The position matches your experience, but the salary is below your minimum.
- The company appears legitimate, but the vacancy could not be independently confirmed.
- The role offers the autonomy you want, but the responsibilities suggest a highly structured environment.
- Several public employee discussions mention excessive overtime. These reports are anecdotal and should be treated as a warning signal rather than verified fact.

### D. Help the user make better career decisions

The product's central purpose remains evaluating job opportunities.

Future capabilities may help users investigate missing information, prepare questions for recruiters, or identify more suitable opportunities.

However, WorthJob should never lose focus on its core question:

**Is this job worth my time and effort?**

## 1.3 Target Users

- Active job seekers.
- Professionals considering a career change.
- Recent graduates.
- Experienced professionals evaluating new opportunities.
- People applying to jobs across different industries or countries.
- People who want to avoid misleading job advertisements and unsuitable employers.

---

# 2. Problem Statement

Job seekers frequently invest significant time applying for opportunities without knowing whether those opportunities are legitimate, realistic, or compatible with their needs.

Common problems include:

- Fake or misleading job advertisements.
- Ghost jobs and vacancies that are no longer active.
- Employers with unclear recruitment processes.
- Job descriptions containing unrealistic requirements.
- Poor alignment between advertised responsibilities and actual candidate experience.
- Salary and working conditions that do not meet expectations.
- Company cultures that conflict with personal preferences.
- Negative workplace experiences that are difficult to discover before applying.
- Too much information scattered across different websites.

Existing job platforms primarily help people find jobs. They do not consistently help individuals decide whether those jobs are worth pursuing.

WorthJob addresses this gap by combining opportunity verification, candidate assessment, personal alignment, and independent research.

---

# 3. Product Goals

## 3.1 Primary Goals

1. Help users identify potentially fraudulent or misleading job advertisements.
2. Identify possible ghost jobs and outdated vacancies.
3. Evaluate how well a job matches a candidate's experience.
4. Evaluate how well a job matches the candidate's personal preferences.
5. Produce an understandable and evidence-based recommendation.
6. Reduce time wasted on unsuitable or suspicious opportunities.
7. Maintain personal career context so users do not need to repeat their preferences for every investigation.

## 3.2 Secondary Goals

- Help users understand why a position may or may not be suitable.
- Highlight important information missing from job advertisements.
- Identify employer reputation signals from independent sources.
- Help users make more informed career decisions over time.
- Collect user feedback to improve evaluation quality.

## 3.3 Non-Goals for the MVP

WorthJob will not initially:

- Automatically apply to jobs.
- Contact recruiters.
- Send messages on behalf of users.
- Operate as a professional networking platform.
- Maintain a full job application CRM.
- Recommend people to network with.
- Automatically scrape every job board.
- Automatically extract information from every open browser tab.
- Provide a general-purpose career chatbot.
- Make definitive claims about an employer based on unverified opinions.

---

# 4. User Experience

## 4.1 Overall User Journey

The user should configure their profile once and then investigate opportunities with minimal effort.

### Step 1 — Registration

The user creates an account and logs in.

### Step 2 — CV Upload

The user uploads a PDF CV.

CV upload is optional. Users who do not upload a CV can still investigate job advertisements, but Candidate Fit assessments will be limited or unavailable.

### Step 3 — Career Preferences Questionnaire

The user completes a short questionnaire lasting approximately 2–3 minutes.

It collects information about:

- Desired roles.
- Industries.
- Employment type.
- Salary expectations.
- Preferred work mode.
- Company size and stage.
- Management and working style.
- Professional values.
- Dealbreakers.

The questionnaire should primarily use selections rather than long text responses.

Users can skip optional questions and update their preferences later.

### Step 4 — Investigate a Job

The user opens the Chrome extension, pastes a job advertisement URL, and selects Analyze.

### Step 5 — Receive the Report

WorthJob retrieves the advertisement, conducts research, evaluates the three dimensions, and generates a personalized report.

The report includes:

- Trust assessment.
- Candidate Fit assessment.
- Personal Alignment assessment.
- Overall recommendation.
- Evidence and source links.
- Important unknowns.
- Suggested verification questions.

### Step 6 — Review and Learn

Users can review previous investigations and provide feedback about whether the analysis was useful.

WorthJob should use the user's saved career context consistently across investigations.

---

# 5. Main Product Components

## 5.1 Chrome Extension

The Chrome extension is the primary interface for the MVP.

### Main popup

It should contain:

- Login/logout.
- Job URL input.
- Analyze button.
- Loading indicator.
- Analysis completion status.
- Report preview or link.
- Settings link.

### Main interaction

1. User copies a job advertisement URL.
2. User pastes it into the extension.
3. User selects Analyze.
4. Extension sends the URL and authentication token to the backend.
5. Backend starts an investigation.
6. Extension polls for completion.
7. User opens the completed report.

**Important:** The MVP uses copy-and-paste URL input. Automatic extraction from the current browser tab is a possible future enhancement, not a requirement.

## 5.2 User Profile

The user profile stores persistent career context.

It includes:

- Basic account information.
- CV and extracted candidate profile.
- Career preferences.
- Career goals.
- Working conditions.
- Dealbreakers.
- Profile update timestamps.

Users should be able to edit this information at any time.

## 5.3 Investigation History

Users can access previous investigations.

Each report should preserve the CV profile and preference snapshots used at the time of analysis.

This ensures that changing a user's preferences later does not silently alter historical results.

---

# 6. The Three Analysis Engines

The three engines operate independently and produce separate scores.

They should explain their conclusions rather than simply produce numbers.

## 6.1 Trust Engine

### Purpose

Determine whether the job advertisement and opportunity appear legitimate, current, and sufficiently transparent.

### A. Scam Risk

Investigate signals such as:

- Requests for upfront payments.
- Suspicious communication channels.
- Unrealistic compensation or promises.
- Impersonation of legitimate companies.
- Inconsistent recruiter or company information.
- Suspicious application processes.
- Requests for sensitive information unrelated to normal recruitment.

### B. Ghost-Job Risk

Investigate signals such as:

- Unusually old listings.
- Conflicting publication dates.
- Duplicate advertisements.
- Vacancy missing from the official careers page.
- Contradictory hiring status.
- Evidence that the position has already been filled or closed.
- Repeated recruitment advertisements without clear updates.

A long-running listing alone is not proof of a ghost job.

A missing vacancy on a company website is not automatically proof of fraud or a ghost job.

### C. Employer Transparency

Assess:

- Verifiable company identity.
- Official website.
- Clear job responsibilities.
- Salary transparency.
- Location and work arrangements.
- Consistent company information.
- Clear recruitment process.
- Confirmation of the vacancy through an official source where possible.

### Outputs

- Scam Risk Score.
- Ghost-Job Risk Score.
- Employer Transparency Score.
- Overall Trust Score.
- Confidence Level.
- Evidence and source links.
- Recommended verification steps.

**Important:** Company existence does not establish that a particular vacancy is genuine.

## 6.2 Candidate Fit Engine

### Purpose

Determine how closely the job requirements match the candidate's professional background.

Compare the job description against:

- Work experience.
- Skills.
- Technical knowledge.
- Education.
- Certifications.
- Projects.
- Languages.
- Seniority.
- Relevant responsibilities.

### Outputs

- Candidate Fit Score.
- Matching skills.
- Missing or unverified requirements.
- Relevant experience.
- Experience gaps.
- Explanation of the assessment.

The engine must distinguish between:

- A skill the CV confirms.
- A skill the CV does not mention.
- A skill the candidate explicitly says they do not have.

Not mentioning a skill in the CV does not prove that the candidate lacks it.

Fit scores must not use protected characteristics such as age, gender, ethnicity, nationality, religion, or similar personal attributes.

A high Fit Score is not a prediction of hiring success.

## 6.3 Personal Alignment Engine

### Purpose

Determine whether the job and employer match the candidate's personal preferences and career intentions.

Evaluate:

- Salary.
- Location.
- Remote, hybrid, or onsite work.
- Employment type.
- Company size.
- Company stage.
- Organizational culture.
- Management style.
- Team structure.
- Hierarchy.
- Work methodologies.
- Professional values.
- Working hours.
- Benefits.
- Career development.
- Dealbreakers.

### Outputs

- Personal Alignment Score.
- Strong matches.
- Conflicts.
- Unknown information.
- Dealbreakers.
- Explanation of the assessment.

The system must not invent missing salary, culture, management, or workplace information.

Unknown information should be explicitly labeled as unknown.

---

# 7. Personalized Career Intelligence

This is the part of WorthJob inspired by the broader philosophy behind context-aware professional matching systems.

WorthJob should understand the user's professional identity and intentions, rather than treating every job investigation as an isolated comparison.

It should achieve this through structured profile information and persistent context, not through a complicated conversational agent.

## 7.1 Persistent Career Context

WorthJob maintains a structured understanding of:

- What the user can do.
- What the user wants to do.
- What the user wants to avoid.
- What kind of environment helps the user perform well.
- What the user considers important in their career.
- What their current career priorities are.

The CV describes professional experience.

The questionnaire describes preferences and intentions.

Together, they provide a more complete picture of the individual.

## 7.2 Intent-Based Evaluation

WorthJob must not assume that job-title similarity equals opportunity suitability.

For example:

A candidate with strong technical experience may be qualified for both:

- A management role with substantial administrative responsibilities.
- A hands-on technical role with independent project ownership.

If the user's preferences emphasize technical work and autonomy, the second opportunity may be considerably more aligned.

The system should explain this difference.

## 7.3 Context-Aware Explanations

Recommendations should explain why a job is suitable or unsuitable in relation to the user's priorities.

Examples:

- "Your experience matches most of the technical requirements. However, this role appears to involve more management responsibilities than your preferred career direction."
- "The company stage and team structure match your preference for smaller, collaborative environments."
- "The advertised salary falls below your stated minimum, which makes this opportunity a poor personal match."
- "The job appears legitimate, but the available information is insufficient to confirm whether the vacancy is still active."

These explanations should be based on actual profile information and retrieved evidence.

## 7.4 Evolving Career Context

As a future enhancement, WorthJob may allow users to update their career priorities as their circumstances change.

For example, someone may initially prioritize salary and career growth, then later prioritize flexibility and work-life balance.

The product should support editable preferences and potentially let users distinguish between long-term preferences and current priorities.

The system must never silently change saved preferences based on its own assumptions.

## 7.5 From Evaluation to Action — Future Enhancement

WorthJob may eventually help users act on the conclusions of an investigation.

Possible features:

- Suggest questions to ask the recruiter.
- Identify information missing from the job advertisement.
- Draft a message asking about salary or working conditions.
- Highlight skills worth developing for a particular role.
- Suggest alternative roles that better match the user's goals.
- Help prioritize opportunities based on personal relevance.

These features should support the user's decision-making.

They must not turn WorthJob into an autonomous job-application or networking platform.

**MVP requirement:** Deliver context-aware analysis and explanations. Advanced career actions are future features.

---

# 8. Career Preferences Questionnaire

The questionnaire should be short, structured, and easy to complete.

Users can skip optional questions and edit answers later.

## 8.1 Career Preferences

- Desired job titles.
- Preferred industries.
- Employment type:
  - Full-time.
  - Part-time.
  - Internship.
  - Contract.
  - Freelance.
- Work mode:
  - Remote.
  - Hybrid.
  - Onsite.
- Preferred locations.
- Willingness to relocate.

## 8.2 Company Preferences

Company size:

- Startup.
- Small.
- Medium.
- Large.
- Enterprise.

Company stage:

- Early-stage.
- Growth.
- Established.

These are separate concepts and should not be conflated.

Culture:

- Collaborative.
- Independent.
- Fast-paced.
- Structured.

Management style:

- Hands-on.
- Autonomous.
- Mentorship-driven.

Team structure:

- Small teams.
- Cross-functional teams.
- Specialized teams.

Hierarchy:

- Flat.
- Moderate.
- Hierarchical.

## 8.3 Salary and Working Conditions

Collect:

- Minimum acceptable salary.
- Preferred salary.
- Currency.
- Annual gross or hourly compensation.
- Flexibility around salary.
- Preferred working hours.
- Overtime expectations.
- Benefits.

A reasonable European default is annual gross salary in EUR, but users must be able to change the currency and compensation period.

## 8.4 Work Methodologies

Possible preferences:

- Agile.
- Scrum.
- Kanban.
- Continuous delivery.
- Structured workflows.
- Outcome-oriented work.
- No preference.

Methodologies are not inherently good or bad. The system should evaluate them against the user's preferences.

## 8.5 Professional Values

Allow users to select or prioritize:

- Autonomy.
- Mentorship.
- Work-life balance.
- Innovation.
- Stability.
- Transparent communication.
- Inclusion.
- Teamwork.
- Low bureaucracy.
- Career development.

## 8.6 Dealbreakers

Possible dealbreakers:

- Unpaid overtime.
- Salary below minimum.
- Unclear responsibilities.
- Poor management.
- Excessive employee turnover.
- Unethical business practices.
- Lack of required remote flexibility.
- Lack of salary transparency.

Reputation and workplace quality must be investigated independently rather than inferred from company marketing.

---

# 9. Community Intelligence — Reddit Integration

**Priority: P2 — Post-MVP**

## 9.1 Purpose

WorthJob may use publicly available community discussions as an additional source of employer intelligence.

The goal is to help users discover workplace experiences and recruitment patterns that may not appear in official company information.

Reddit is particularly useful because employees, former employees, and job seekers often discuss:

- Workplace culture.
- Management quality.
- Compensation.
- Overtime.
- Recruitment experiences.
- Interview processes.
- Ghosting.
- Hiring practices.
- Employee turnover.
- Company reputation.

This information can add context that official company websites and job advertisements do not provide.

## 9.2 Community Intelligence Categories

### A. Employee Experiences

Look for discussions about:

- Work-life balance.
- Management.
- Salary and compensation.
- Overtime.
- Workplace culture.
- Employee turnover.
- Career development.
- Team environment.

### B. Candidate Experiences

Look for:

- Interview experiences.
- Recruiter communication.
- Ghosting.
- Recruitment delays.
- Repeated advertisements.
- Suspicious recruitment behavior.
- Inconsistent job descriptions.

### C. Employer Reputation

Identify recurring positive or negative themes in public discussions.

Examples:

- Multiple independent discussions describing poor management.
- Repeated complaints about unpaid overtime.
- Positive experiences with mentorship and professional development.
- Reports of confusing or lengthy recruitment processes.

### D. Hiring Activity Signals

Look for discussions that may help establish whether:

- A position is actively being recruited for.
- Candidates have recently interviewed for similar roles.
- Advertisements appear repeatedly.
- Candidates report that a position was already filled.

These signals are contextual and must not be treated as definitive evidence.

## 9.3 Integration With Existing Engines

Reddit must not become a fourth scoring engine.

It should operate as a supplementary evidence layer that contributes information to the existing engines.

| Existing engine | Potential contribution |
|---|---|
| Trust Engine | Recruitment experiences, suspicious hiring practices, possible ghost-job signals |
| Personal Alignment Engine | Workplace culture, management, overtime, salary experiences, company reputation |
| Candidate Fit Engine | Occasionally useful context about actual responsibilities or technologies |

Its strongest contributions are expected to be Trust and Personal Alignment.

## 9.4 How Reddit Findings Should Be Presented

The report may contain an additional section:

**Community Intelligence**

- Number of relevant discussions found.
- Recurring positive themes.
- Recurring negative themes.
- Relevant recruitment experiences.
- Relevant employee experiences.
- Publication dates.
- Links to original discussions.
- Confidence assessment.

Example:

"Several public discussions describe concerns about management communication and overtime. These are individual experiences and cannot establish that the same conditions apply to every team."

Counts and themes must be based on actual retrieved discussions. The system must not fabricate discussions or summarize irrelevant posts.

## 9.5 Reliability and Limitations

Reddit discussions are:

- Anecdotal.
- Potentially biased.
- Not necessarily verified.
- Not necessarily representative of the company as a whole.
- Potentially outdated.

WorthJob must distinguish community opinions from verified facts.

It must not present individual complaints as proven company behavior.

It should prioritize:

- Recent discussions.
- Multiple independent accounts.
- Relevant discussions about the same company or role.
- Consistent themes across different sources.

A single negative comment should not materially determine an employer's overall reputation.

## 9.6 Reddit Access and Compliance

Reddit integration must respect the platform's terms and applicable data-access restrictions.

Before implementing automated or commercial Reddit data access:

- Investigate official API access requirements.
- Obtain the required permissions for the intended use.
- Review commercial-use conditions.
- Do not build an unofficial bulk scraper.
- Do not use Reddit content to train or fine-tune AI models without the necessary permissions.
- Do not assume that a search engine indexing a Reddit discussion grants permission for unrestricted reuse.

For the prototype, targeted public-web research may be tested only where the access method and intended use are permitted.

Store source links and concise evidence summaries where permitted, rather than building an unnecessary archive of Reddit content.

## 9.7 Reddit for Product Validation and User Acquisition

Reddit also has value outside the product itself.

WorthJob can use relevant communities to:

1. Understand how frequently job seekers encounter suspicious or unsuitable opportunities.
2. Discover which signals users consider important.
3. Recruit early testers.
4. Collect feedback on real investigations.
5. Validate whether WorthJob solves a meaningful problem.

Potential communities to investigate include:

- r/jobs
- r/recruitinghell
- r/cscareerquestions
- r/careerguidance
- r/ExperiencedDevs
- r/antiwork

Before posting or promoting WorthJob, review each community's rules and seek moderator approval where appropriate.

Avoid generic promotional spam.

---

# 10. Final Recommendation Engine

## 10.1 Purpose

Combine the three assessments into an understandable recommendation.

All three scores must remain independently visible.

### Illustrative scoring weights

For opportunities without critical trust warnings:

- Trust: 40%.
- Candidate Fit: 35%.
- Personal Alignment: 25%.

These weights can be adjusted after testing.

## 10.2 Trust as a Safety Gate

Trust must not be treated as an ordinary score that can be compensated for by strong Fit or Alignment.

If credible evidence indicates a critical fraud risk, the recommendation must be overridden.

For example:

A job may have:

- Excellent Candidate Fit.
- Excellent Personal Alignment.
- Strong evidence of fraudulent recruitment.

The recommendation must still be:

**Do Not Apply.**

The system must clearly explain why.

## 10.3 Recommendation Labels

Possible outputs:

1. Strong Opportunity.
2. Worth Considering.
3. Proceed With Caution.
4. Low Priority.
5. Do Not Apply.

The final label should reflect the three assessments, important dealbreakers, critical safety warnings, and confidence.

## 10.4 Explainability

Every recommendation must explain:

- What makes the opportunity attractive.
- What makes it unsuitable.
- What risks were identified.
- What information remains unknown.
- Which findings are verified.
- Which findings are AI interpretations or community opinions.

Do not give users a false sense of certainty.

---

# 11. Report Structure

Each completed investigation should produce a structured report.

## 11.1 Job Overview

- Job title.
- Company.
- Location.
- Employment type.
- Work mode.
- Salary, if available.
- Original job URL.
- Investigation date.

## 11.2 Overall Recommendation

- Recommendation label.
- Short explanation.
- Key positive findings.
- Key concerns.
- Confidence level.

## 11.3 Trust Assessment

- Trust Score.
- Scam Risk.
- Ghost-Job Risk.
- Employer Transparency.
- Evidence.
- Source links.
- Verification steps.

## 11.4 Candidate Fit

- Fit Score.
- Matching skills.
- Relevant experience.
- Missing or unverified requirements.
- Experience gaps.
- Explanation.

## 11.5 Personal Alignment

- Alignment Score.
- Preference matches.
- Preference conflicts.
- Dealbreakers.
- Unknown information.
- Explanation.

## 11.6 Community Intelligence

Optional, post-MVP:

- Relevant discussions.
- Recurring themes.
- Positive and negative signals.
- Source links.
- Reliability caveat.

## 11.7 Suggested Next Steps

Examples:

- Verify the vacancy on the official careers page.
- Ask the recruiter about the salary range.
- Clarify whether the role is genuinely remote.
- Ask about overtime expectations.
- Confirm which responsibilities are part of the position.

These suggestions should be generated from actual gaps and findings.

---

# 12. CV Processing

## 12.1 Upload

Users can upload a PDF CV.

Validate:

- File type.
- File size.
- Upload success.
- File integrity.

## 12.2 Extraction

Use a PDF text extraction library such as pypdf.

Pass extracted text to Gemini for structured candidate-profile extraction.

The resulting profile may contain:

- Work experience.
- Skills.
- Education.
- Certifications.
- Languages.
- Projects.
- Career direction.

## 12.3 Review and Editing

Users should be able to review and correct extracted information.

This is important because CV parsing can produce errors.

## 12.4 Storage

Store original CVs in private, durable object storage: a **private Supabase Storage bucket** in the WorthJob Supabase project, accessed only by the backend.

Do not store PDF binaries in database tables or depend on an application host's ephemeral filesystem.

The Supabase PostgreSQL database should store:

- Storage key.
- Filename.
- Upload timestamp.
- Extracted profile reference.

Users must be able to replace or delete their CV.

---

# 13. AI and External Services

## 13.1 Google Gemini API

Proposed primary LLM provider.

Use Gemini for:

- CV parsing.
- Job description extraction.
- Job information normalization.
- Candidate Fit assessment.
- Personal Alignment assessment.
- Risk signal interpretation.
- Evidence-based report generation.

Use structured JSON outputs validated with Pydantic.

Keep the API key in backend environment variables. Never expose it in the Chrome extension.

Implement:

- Timeout handling.
- Rate-limit handling.
- Quota exhaustion handling.
- Invalid JSON handling.
- Retry logic where appropriate.
- Provider abstraction for future model changes.

Free-tier availability and data-use conditions must be checked before deployment. Free quotas are suitable for controlled prototypes, not unlimited production usage.

## 13.2 Tavily

Use Tavily for independent web research.

Potential research targets:

- Official company website.
- Official careers page.
- Matching vacancy.
- Company identity.
- Public reports about recruitment practices.
- Outdated or contradictory job advertisements.
- Relevant employer reputation signals.

Store source URLs and concise evidence.

Official company sources should be prioritized for factual vacancy verification.

## 13.3 Reddit

Post-MVP supplementary community research, subject to applicable access permissions and platform terms.

It should contribute contextual evidence, not an independent score.

## 13.4 Apify

Optional fallback for structured public data retrieval.

Use only when ordinary retrieval fails or additional structured data provides meaningful value.

Do not use it for every job URL.

Do not bypass authentication, access restrictions, or anti-bot protections.

## 13.5 Supabase

Supabase is the data platform for WorthJob.

Use Supabase for:

- **PostgreSQL database** — all persistent application data (§15.4).
- **Storage** — the private bucket for CV documents (§12.4).

Requirements:

- The FastAPI backend is the **only** component that talks to Supabase. The Chrome extension never receives Supabase URLs, keys or credentials and never calls Supabase directly.
- Database credentials and Storage access keys stay in backend environment variables.
- WorthJob tables must not be reachable through Supabase's public Data API (see §17).
- Choose the project region with GDPR in mind (an EU region is preferred) and review Supabase's data-processing terms.
- Respect the plan's connection limits; use the connection method Supabase recommends for a persistent backend.

Supabase Auth, Realtime and Edge Functions are not required for the MVP. Authentication remains part of the FastAPI backend unless a later decision changes this.

---

# 14. Investigation Pipeline

The backend should orchestrate one investigation through the following stages:

1. User submits job URL.
2. Validate URL and prevent SSRF.
3. Retrieve and normalize job details.
4. Extract relevant job information.
5. Run initial Gemini job and risk analysis.
6. Conduct independent Tavily research.
7. Collect additional evidence where appropriate.
8. Run final evidence-based Gemini analysis.
9. Evaluate Trust.
10. Evaluate Candidate Fit.
11. Evaluate Personal Alignment.
12. Apply safety overrides and final recommendation.
13. Generate structured report.
14. Persist report and evidence.
15. Return completed status to extension.

The three engines should be logically independent, even if they share extracted job information and research evidence.

If a URL cannot be accessed, allow the user to paste the job description manually.

The report must disclose when important evidence could not be retrieved.

---

# 15. Technical Architecture

## 15.1 Overview

Use one FastAPI backend.

Do not build microservices for the MVP.

Suggested architecture:

- Chrome Extension — user interaction.
- FastAPI — API and orchestration.
- Supabase PostgreSQL — persistent application data.
- Supabase Storage (private bucket) — CV documents.
- Gemini — AI analysis.
- Tavily — independent research.
- Optional Apify — supplementary retrieval.
- Railway — application hosting (post-MVP; during the MVP the API runs locally and connects to Supabase).

## 15.2 Backend Organization

Suggested structure:

    app/
      main.py
      config.py

      routers/
        auth.py
        users.py
        profile.py
        cv.py
        preferences.py
        jobs.py
        investigations.py
        reports.py
        analytics.py

      services/
        auth_service.py
        cv_service.py
        profile_service.py
        job_extraction_service.py
        research_service.py
        gemini_service.py
        reddit_service.py
        trust_engine.py
        fit_engine.py
        alignment_engine.py
        recommendation_service.py
        report_service.py

      models/
      schemas/
      database/
      utils/

The Reddit service may be implemented later. It should not be a required dependency for MVP investigations.

## 15.3 Chrome Extension

Use Manifest V3.

Components:

- Popup UI.
- Background service worker.
- Authentication handling.
- API communication.
- Investigation status polling.
- Report link.

A content script is not necessary for the MVP.

## 15.4 Database

The database is the WorthJob project's **Supabase PostgreSQL** instance.

- Create WorthJob tables in a dedicated schema that is not exposed through the Supabase Data API.
- Enable Row Level Security on every table as defence in depth, with no policies for the `anon` and `authenticated` roles.
- Version every schema change as a migration; plain SQL migration files are kept in the repository's root `migrations/` folder.

Suggested tables:

- users
- user_profiles
- cv_documents
- candidate_profiles
- user_preferences
- jobs
- investigations
- risk_reports
- fit_assessments
- alignment_assessments
- evidence
- analytics_events

Optional post-MVP tables:

- community_sources
- community_evidence
- investigation_feedback

Keep jobs separate from investigations so multiple users can investigate the same job.

Store CV and preference snapshots with each investigation.

Use JSONB for flexible preference structures where appropriate.

Example preference structure:

    {
      "company_size": ["small", "medium"],
      "company_stage": ["growth", "established"],
      "work_mode": ["remote", "hybrid"],
      "employment_types": ["full_time"],
      "salary": {
        "minimum": 45000,
        "preferred": 55000,
        "currency": "EUR",
        "period": "annual_gross"
      },
      "methodologies": ["agile", "kanban"],
      "values": [
        "work_life_balance",
        "autonomy",
        "mentorship"
      ],
      "dealbreakers": [
        "unpaid_overtime",
        "salary_below_minimum"
      ]
    }

These values are illustrative schema examples, not default user preferences.

---

# 16. API Endpoints

Suggested endpoints:

## Authentication

- POST /auth/register
- POST /auth/login
- GET /users/me

## Profile

- GET /profile
- PUT /profile
- PUT /profile/preferences

## CV

- POST /profile/cv
- GET /profile/cv
- DELETE /profile/cv

## Investigations

- POST /jobs/analyze
- GET /jobs/{id}/status
- GET /reports/{id}
- GET /reports
- DELETE /reports/{id}

## Feedback

- POST /reports/{id}/feedback

## Analytics

- GET /analytics/admin

The analyze endpoint should return an investigation ID and status. The extension can poll for completion.

---

# 17. Security and Privacy

WorthJob processes personal career information and potentially sensitive CV content.

Security and privacy must be considered from the beginning.

Requirements:

- Secure password hashing.
- Authenticated API requests.
- Per-user access control.
- Private CV storage.
- Controlled file access.
- PDF type and size validation.
- URL validation and SSRF protection.
- DNS and redirect validation.
- Block private and reserved IP ranges.
- Enforce retrieval size and timeout limits.
- Rate-limit expensive analysis.
- Never log CV contents, API keys, or passwords.
- Never collect user cookies or website credentials.
- Do not bypass job-board authentication or access restrictions.
- Clearly disclose third-party AI processing.
- Minimize personal data sent to external services.
- Provide CV replacement and deletion.
- Provide report deletion.
- Establish retention and deletion policies.
- Review GDPR obligations and external provider data-processing terms.
- Supabase: keep WorthJob tables out of the public Data API, enable Row Level Security on every table, keep the CV bucket private, keep all Supabase credentials on the backend only, and require SSL for database connections.

Historical reports should use the profile snapshots associated with the original investigation.

---

# 18. Analytics and Product Feedback

Track:

- account_created
- extension_installed
- cv_uploaded
- preferences_completed
- job_scan_started
- job_scan_completed
- report_viewed
- report_shared
- feedback_submitted

Key metrics:

- Registered users.
- Active users.
- Completed scans.
- CV uploads.
- Onboarding completion.
- Returning users.
- Shared reports.
- Report usefulness ratings.
- Analysis completion rate.

Distinguish test accounts from genuine users.

## Feedback Questions

After an investigation, users may answer:

1. Was this report useful?
2. Did the report change your decision about applying?
3. Was any finding inaccurate or misleading?

This feedback should help identify weaknesses in the evaluation engines.

---

# 19. Non-Functional Requirements

- Responsive and simple interface.
- Reliable investigation status handling.
- Clear failure messages.
- Structured AI outputs.
- Explainable recommendations.
- Evidence traceability.
- Secure storage.
- Reasonable response times.
- Scalable enough for a growing prototype.
- Maintainable backend architecture.
- Graceful handling of unavailable external services.

When a research source is unavailable, the system should continue where possible and reduce its confidence accordingly rather than inventing evidence.

---

# 20. MVP Scope and Priorities

## P0 — Essential MVP

- User registration and login.
- PDF CV upload.
- CV extraction and structured profile.
- Career preferences questionnaire.
- Editable profile and preferences.
- Chrome extension URL input.
- Job advertisement extraction.
- Gemini integration.
- Tavily research.
- Trust Engine.
- Candidate Fit Engine.
- Personal Alignment Engine.
- Final recommendation.
- Evidence and source links.
- Report persistence.
- Extension polling and report access.
- Basic analytics.
- Security and error handling.

## P1 — Useful Improvements

- Better historical report interface.
- User feedback.
- More detailed confidence explanations.
- Manual job-description input fallback.
- Better evidence comparison.
- Improved profile review and editing.
- Investigation caching and reuse of sufficiently fresh public research.

## P2 — Post-MVP

- Reddit Community Intelligence.
- Additional independent employer research sources.
- More advanced career preference management.
- Career-priority updates over time.
- Suggested recruiter questions.
- Drafting clarification messages.
- Alternative opportunity recommendations.
- Improved career development insights.

## P3 — Longer-Term Possibilities

- Optional browser-page extraction.
- More sophisticated career planning.
- Personalized opportunity prioritization.
- Additional job-board integrations.
- Longitudinal insights into changing career preferences.

None of these future features should compromise the simplicity of the main investigation workflow.

---

# 21. Acceptance Criteria

The MVP is successful when:

1. A user can register and log in.
2. A user can upload a PDF CV.
3. The system extracts a structured candidate profile.
4. A user can complete and edit career preferences.
5. A user can paste a job URL into the Chrome extension.
6. The backend can retrieve or accept the job description.
7. The backend conducts independent research.
8. The three analysis engines produce separate results.
9. The recommendation considers critical trust warnings.
10. The report distinguishes evidence from assumptions.
11. The user can access the completed report.
12. The investigation is saved.
13. Historical reports preserve the original profile and preference context.
14. Failures are handled without exposing sensitive information.
15. The product provides a clear answer to whether the opportunity is worth pursuing.

Reddit integration is not required to satisfy MVP acceptance criteria.

---

# 22. Suggested 24-Hour Hackathon Roadmap

| Time | Work |
|---|---|
| 0–3 hours | Inspect existing templates, configure Supabase (database and Storage), authentication and models |
| 3–6 hours | Implement extension login, URL input, Analyze and API integration |
| 6–10 hours | Implement extraction, Gemini, Tavily and Trust Engine |
| 10–14 hours | Implement CV upload, parsing and questionnaire |
| 14–17 hours | Implement Candidate Fit, Personal Alignment and final recommendation |
| 17–20 hours | Implement saved reports, analytics, security and failure tests |
| 20–22 hours | Deployment and testing against real job advertisements |
| 22–24 hours | User testing, feedback and demo preparation |

If time becomes limited, prioritize a working Trust Engine and complete URL-to-report workflow.

Do not present incomplete analysis engines as fully implemented.

Do not spend MVP time on Reddit integration, automatic tab extraction, an elaborate dashboard, or multiple communicating AI agents.

---

# 23. Success Metrics

Suggested hackathon targets:

- 20+ genuine users.
- 15+ completed onboarding flows.
- 40+ investigations.
- 5+ returning users.
- 70%+ positive usefulness ratings among users who provide feedback.
- 85%+ investigation completion rate.

These are goals, not achieved results.

Longer-term success should be measured by whether WorthJob consistently helps users avoid poor opportunities and prioritize better ones.

---

# 24. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Job advertisements cannot be retrieved | Manual job-description input |
| AI produces inaccurate findings | Structured outputs, validation and evidence requirements |
| False scam warnings | Confidence levels and explicit evidence |
| Ghost-job assessment is unreliable | Multiple signals; never rely on listing age alone |
| CV parsing errors | Allow users to review and edit extracted profiles |
| Missing salary or culture information | Explicitly label as unknown |
| Reddit opinions are misleading | Treat as anecdotal signals, not verified facts |
| Reddit access restrictions | Use approved access methods and respect platform terms |
| API quota exhaustion | Rate limits, graceful errors and provider abstraction |
| CV data exposure | Private storage, minimal processing and deletion controls |
| Supabase misconfiguration exposes data through the Data API | Dedicated non-exposed schema, Row Level Security on all tables, private bucket, no Supabase keys in the extension |
| Supabase plan limits (connections, storage, inactive-project pausing) | Small connection pool, monitoring of usage, keep the project active during testing, upgrade the plan before public launch |
| Unsafe URL retrieval | SSRF prevention, redirect validation and timeouts |
| Overly complicated product | Keep one primary workflow: paste URL, investigate, understand the recommendation |

---

# 25. Product Positioning and Messaging

## Product Name

**WorthJob**

## Tagline

**Know if a job is worth your time.**

## Short Description

WorthJob is your personal AI career filter. It investigates job advertisements, checks employer credibility, evaluates your qualifications, and determines whether an opportunity aligns with your career goals and preferences.

## Core Value Proposition

Stop wasting time on jobs that are fake, unsuitable, or simply not right for you.

WorthJob helps you understand the opportunity before you invest time applying.

## Core Product Promise

Every investigation should answer three questions:

1. Can I trust it?
2. Am I a good fit?
3. Is it right for me?

And then provide one clear conclusion:

**Is this job worth pursuing?**

---

# 26. Final Product Principles

All product and technical decisions should follow these principles:

1. **User first:** WorthJob exists to help the job seeker, not the employer or recruiter.
2. **Personal context:** Understand the user's experience, goals, preferences and dealbreakers.
3. **Intent over keywords:** A matching job title does not automatically mean a suitable opportunity.
4. **Evidence over assumptions:** Explain the basis of every important finding.
5. **Honest uncertainty:** Missing information must remain unknown, not become an invented conclusion.
6. **Safety before attractiveness:** Critical fraud signals override strong fit or alignment.
7. **Simple interaction:** The primary workflow remains paste a URL and investigate.
8. **Useful conclusions:** Give users actionable explanations, not just scores.
9. **Privacy by design:** Protect CVs, preferences and personal career information.
10. **Focused development:** Build the core decision-support product before adding advanced features.

**WorthJob is not another job search platform. It is the decision layer that helps people determine which opportunities deserve their attention.**
