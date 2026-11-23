# Chrome Web Store: privacy practices and permissions (draft answers)

Answers for the Chrome Web Store developer dashboard ("Privacy practices" tab), written from the extension's code and `manifest.json`. Check them against the manifest before each submission.

## Single purpose

WorthJob analyses the job advertisement you choose and shows whether it looks trustworthy, how well it fits your experience and how well it matches your preferences, with the evidence behind each result.

## Permission justifications

| Permission | Justification |
|---|---|
| `storage` | Keeps the user signed in (sign-in token, account details), the server address and the analysis in progress, in local extension storage |
| `sidePanel` | WorthJob's interface opens in Chrome's side panel next to the job advertisement |
| `activeTab` | "Analyze this page" reads the visible text of the tab where the user invoked WorthJob, only after a click and only that tab |
| `scripting` | Runs the one-off text capture for "Analyze this page" in that tab (no persistent content scripts) |
| `contextMenus` | Adds "Analyze this page with WorthJob" to the right-click menu |
| Host permission (WorthJob API origin only) | Sends the analysis request and receives results from WorthJob's own server |

**Remote code:** none. All code ships in the package, and the CSP allows no remote scripts.

## Data usage disclosures

**Collected** (sent to WorthJob's server):
- **Personally identifiable information:** email address (account).
- **Authentication information:** password (sent at sign-in, stored only as a hash), sign-in token.
- **Personal communications:** no.
- **Location:** no.
- **Web history:** no. Only the job URL you choose to analyse, never your browsing history.
- **User activity:** basic usage events (for example "report viewed"), without content.
- **Website content:** the text of the job advertisement you choose to analyse, or text you paste.
- **Health, financial and payment information:** no. Salary expectations you optionally enter are preferences, not financial account data.
- **CV (if uploaded):** declare it under *personally identifiable information* or *personal communications*, whichever the dashboard wording fits best. [Owner: decide when filling in the form.]

**Certifications** (all true for the current code):
- Data isn't sold or transferred to third parties outside the approved use cases.
- Data isn't used or transferred for purposes unrelated to the single purpose.
- Data isn't used or transferred to determine creditworthiness or for lending.

**Privacy policy URL:** [the published URL of PRIVACY_POLICY.md, e.g. a page on the website].

## Limited Use statement (include in the store listing or privacy policy)

> WorthJob's use of information received from Chrome APIs adheres to the Chrome Web Store User Data Policy, including the Limited Use requirements.
