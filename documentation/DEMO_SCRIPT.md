# WorthJob — 3-minute demo script

**Setup (before the demo):**
- Run the tagged release with `scripts/deploy_local` and load the extension unpacked (ID `jlibbdlndcpddiihjdmeffmgoplcgmad`).
- Use a fresh test account (`demo@example.com` is a test domain, so it's excluded from metrics).
- Have a legitimate job URL and a suspicious one ready (for the backup mode below, `tests/fixtures/jobs/json_ld_posting.html` and `scam_posting.html` served locally).

| Time | Step | Say |
|---|---|---|
| 0:00 | Click the extension icon, then **Create account** | "WorthJob answers: can I trust this job, do I fit it, and is it right for me?" |
| 0:20 | Onboarding: privacy → upload a CV → review skills (mark one "don't have") → answer 3 questions and skip the rest | "My CV is stored privately, contact details are removed before AI, and I correct what was extracted." |
| 1:00 | Paste the **legitimate** job URL → Analyze → progress stages | "It reads the ad safely, researches the employer independently, then three separate engines score it." |
| 1:30 | Open the report: label, the three score cards, Fit chips (an unverified requirement), alignment table (an unknown), evidence links, next steps | "Unknown stays unknown. Every verified fact links to a source." |
| 2:15 | Paste the **suspicious** URL → **Do Not Apply** with a critical warning | "The safety gate: a fee request overrides a great fit and alignment." |
| 2:45 | Side panel **Recent reports**; Settings → history and delete | "Reports keep the profile they were made with, and all my data can be deleted." |

**Backup (no network or provider problems):**
- Set `LLM_PROVIDER=fake` and `RESEARCH_PROVIDER=fake` in `.env` and restart. The whole flow runs offline with deterministic results.
- For pages that can't be fetched, paste the description when asked.
