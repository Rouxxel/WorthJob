# WorthJob — Chrome extension

**Version:** 4 (Phase 10). Updated in Phases 6, 8 and 9 (plan §5.1). Source: [`extension/`](../extension/README.md).

## 1. Pages

| Page | Opened by | Purpose | Phase |
|---|---|---|---|
| `sidepanel.html` | Toolbar icon (MV3 side panel, `openPanelOnActionClick`) | Sign in / create account, paste a job URL → **Analyze**, live progress, "Report ready" card, settings link, connection diagnostics | 0–2 |
| `report.html?id=<investigation id>` | **Open report** (new tab via `chrome.tabs.create`) | Full report rendered from `GET /reports/{id}` | 2 (placeholder) → 8 |
| `onboarding.html?step=…` | Automatically after registration; Settings buttons; side-panel "Complete your profile" | Privacy disclosure → CV upload with parse progress → review extracted profile (skill chips: remove / "don't have" / add; career goals) → questionnaire, one step per catalogue section (chips, radios, ranked values, salary with currency and period). Every step is skippable | 6 |
| `options.html` | **Settings** link (`chrome.runtime.openOptionsPage`) | Account, completeness, edit profile/preferences/CV (opens onboarding steps), delete CV | 6 (history and account deletion: 9) |
| `background.js` | Service worker | Opens the panel on icon click; removes legacy storage keys on install | 0 |

## 2. Main flow (PRD §5.1)

```mermaid
sequenceDiagram
  participant U as User
  participant SP as Side panel
  participant API as WorthJob API
  participant R as report.html
  U->>SP: paste URL, click Analyze
  SP->>SP: checkJobUrl (http/https, no credentials)
  SP->>API: POST /jobs/analyze {url}
  API-->>SP: 202 {investigation_id, status: queued}
  SP->>SP: store currentInvestigationId
  loop every 2 s → 5 s (backoff)
    SP->>API: GET /jobs/{id}/status
    API-->>SP: {status, stage_label, progress_pct}
  end
  API-->>SP: completed (report_id) / failed / needs_manual_input
  SP->>SP: clear currentInvestigationId, show result card
  U->>SP: Open report
  SP->>R: new tab report.html?id=…
  R->>API: GET /reports/{id}
  R->>R: renderReport (textContent only)
```

- **Resume:** if the panel is closed during an analysis, the stored `currentInvestigationId` resumes polling the next time it opens.
- **Polling** (`lib/poller.js`): first request immediately, then 2 s growing ×1.5 up to 5 s. Network errors, timeouts, 429 and 5xx are retried (up to 5 in a row). 401 and 404 stop polling. Starting a new poll cancels the previous one.
- **Failures:** `failed` shows the backend's `error_message_public` (for example "The analysis was interrupted because the server restarted" or "…points to a private or local network").
- **Manual input (Phase 3):** on `needs_manual_input` the panel shows the reason and a textarea (30,000-character limit with a counter). **Continue analysis** posts to `/jobs/{id}/manual-input` and resumes polling. The investigation id stays stored, so reopening the panel shows this step again.
- **401 anywhere:** local sign-out, polling stops, and the sign-in view is shown.

## 3. Modules (`extension/lib/`)

| Module | Responsibility | Tests |
|---|---|---|
| `config.js` | Backend base URL (default `http://localhost:8000`, `backendBaseUrl` override), storage keys, legacy keys | `tests/config.test.mjs` |
| `storage.js` | Promise wrapper over `chrome.storage.local` (mockable) | `config.test.mjs` |
| `api.js` | fetch client: base URL, Bearer token, timeout, `ApiError {status, code, message}` mapped from the backend error shape | `tests/api.test.mjs` |
| `auth.js` | Sign-in state: login/register/logout, token expiry (30 s margin), cached user | `tests/auth.test.mjs` |
| `poller.js` | Status polling with backoff and cancellation | `tests/poller.test.mjs` |
| `url.js` | Client-side job URL check (the backend is authoritative) | `tests/render.test.mjs` |
| `profile.js` | Pure onboarding helpers: `toggleMulti` (exclusive option), `toggleRanked`, `parseTextList`, `buildPreferences`, skill editing (`removeSkill`, `markLacking`, `unmarkLacking`, `addSkill`), `completenessHint` | `tests/profile.test.mjs` |
| `render.js` | `reportViewModel` (pure), `bandText`, `groupFindings`, and `renderReport` / `el` / `link` (Trust section: bands, critical banner, findings grouped by type with `[ev_n]` evidence links, verification steps). Phase 7: `fitGroups` (matched / unverified / gap chips), `alignmentRows` (status always Match, Conflict or **Unknown**, never blank), `dealbreakerBadges`, `renderFit`, `renderAlignment`. Phase 8: `scoreCards` (the three scores, always shown), `reportSummary` (side-panel result card: label, confidence, scores, top concern), `renderExplainability` (expandable `<details>` groups with evidence links). DOM building **without any HTML parsing**; links are http(s) only with `rel="noopener noreferrer"` | `tests/render.test.mjs` (fake DOM, XSS strings stay text) |

## 4. Storage keys (`chrome.storage.local`)

| Key | Content | Cleared |
|---|---|---|
| `backendBaseUrl` | Optional backend override (development) | Manually |
| `authToken` | Access token (JWT) | Sign-out, expiry, any 401 |
| `authExpiresAt` | Token expiry, ms since epoch | With the token |
| `authUser` | Cached `GET /users/me` | With the token |
| `privacyAcknowledgedAt` | When the onboarding privacy disclosure was acknowledged | Manually |
| `currentInvestigationId` | Investigation being polled or waiting for a pasted description | On `completed` / `failed`, sign-out, or 404 |

`chrome.storage.sync` is never used: tokens must not leave the device.

## 5. Permissions

| Permission | Why |
|---|---|
| `storage` | Token, cached user, current investigation, backend override |
| `sidePanel` | The main UI |
| `host_permissions: http://localhost:8000/*` | Calls to the local WorthJob API (release builds replace it with the configured backend origin) |

Opening the report tab (`chrome.tabs.create`) and the options page need **no** extra permission. `tabs`, `cookies`, `<all_urls>`, `scripting`, `activeTab` and content scripts are forbidden and rejected by `npm run check` (PRD §17: no page reading, no cookie access).

## 6. Security rules

- No inline scripts or handlers and no remote code (MV3 CSP; checked by `npm run check`).
- No HTML-parsing DOM APIs in any extension source (enforced by a unit test).
- The report page validates the `id` query parameter as a UUID before calling the API.
- The extension never holds Supabase, Gemini or Tavily credentials.

## 7. Developing

```bash
cd extension
npm test           # node:test unit tests (chrome.* and DOM mocked)
npm run check      # manifest, permissions, CSP, version = ../VERSION
npm run package    # dist/worthjob-extension-<version>.zip
```

Load unpacked from `chrome://extensions`, then reload the extension after code changes (the side panel reloads when reopened). Inspect the panel with right-click → **Inspect**, and the service worker from the extension card.

## Beta notice

Every page shows a **Beta** badge next to its title. It can't be hidden, because WorthJob is an early test version.

Below the header, a banner explains what beta means:
- **Hiding it:** its **×** button hides it on every WorthJob page for good. The choice is saved as `betaNoticeDismissed` in local extension storage and survives sign-out.
- **No flash:** the banner starts hidden in the HTML and `lib/beta_notice.js` shows it only if it wasn't dismissed.

## API & MCP access (Settings, MCP plan)

Shown when `plan.mcp_access` is true (the MCP plan; admins).
- **Usage:** today's and this month's MCP investigations against the plan's limits (`GET /api-keys/usage`).
- **Create key:** a name field. The secret is shown once in a highlighted box with **Copy key**.
- **Your keys:** active keys with name, prefix and last use, each with **Revoke** (after a confirmation).
- **Connect an MCP client:** a configuration snippet with the server URL (`<backend>/mcp`) and an `Authorization: Bearer <your WorthJob API key>` header.

The plan cards now include **MCP** (€14.99/month, everything in Pro plus MCP access). Pro users see "Upgrade to MCP".

## Side-panel results

When an analysis completes, the side panel's result card shows:
- the recommendation label and confidence;
- **Trust, Candidate Fit and Personal Alignment** (`lib/render.js → sidePanelResults` / `renderSidePanelResults`), each with its score and a one-line note:
  - **Trust:** scam and ghost-job risk bands, or the number of critical warnings (red outline).
  - **Candidate Fit:** matching skills and unverified requirements, or why it isn't shown ("Upload your CV…", "Included in Plus and Pro").
  - **Personal Alignment:** matches and conflicts, or triggered dealbreakers (red outline), or why it isn't shown.
- the top concern, if any;
- a short note and the **Open full report** button. The full report keeps the evidence, every finding and next steps.

## Error messages

`lib/errors.js` decides what users see when something fails.

| Situation | Message |
|---|---|
| The backend message is already user-ready (`FRIENDLY_CODES`: sign-in, CV, quota, page capture...) | Shown as is |
| A known technical failure (`PLAIN_MESSAGES`: network, timeout, 5xx, rate limit, invalid token, blocked URL, validation...) | Replaced with plain language |
| An unrecognised failure | The screen's own fallback, for example "Could not delete the report." |
| An admin is signed in | The same message plus `[CODE · HTTP status · original message]` |

Each page calls `setAdminMode(user.is_admin)` once it knows who is signed in. For analysis statuses, `friendlyStatusMessage()` replaces only the technical `URL_BLOCKED` text; the pipeline's other messages are already written for users.

## Silent health check

Each page (side panel, Settings, onboarding) sends `GET {backend}/health` **as soon as it opens**, so a sleeping free-tier host starts waking up before the user analyses anything. Clicking the header logo or the WorthJob name and slogan sends it again.
- **No visual feedback:** no cursor change, no text selection, no focus ring, no message, and errors are swallowed.
- **Purpose:** wakes a sleeping host, such as Render's free tier, before the user starts an analysis.
- **Throttling:** at most once every 5 s, shared by the opening ping and clicks (`startSilentHealthPing` in `lib/health_ping.js`).

## Developer mode (Phase 10, admins only)

- **Where:** Settings → **Developer mode**, visible when `user.is_admin` (from `ADMIN_EMAILS`) or when a non-default backend is active.
- **Choices:** Deployed (`DEFAULT_BACKEND_BASE_URL`), Local (`http://localhost:8000`) or Custom. `lib/devmode.js` validates the choice against the manifest's `host_permissions`.
- **Applying:** writes or removes `backendBaseUrl` in storage, clears the current investigation and signs out.
- **Side panel:** shows a dashed badge "Developer mode · <url>" while an override is active.

## "Analyze this page" (Phase 10)

- **Side panel:** the **Analyze this page** button runs `captureActiveTab(chrome)` (`lib/page_capture.js`), then calls `POST /jobs/analyze` with `description_source: "page"`.
- **Right-click menu:** "Analyze this job with WorthJob" is handled in `background.js`, now an ES module. It opens the side panel within the click gesture, captures the page, and stores `pendingPageCapture`, which the side panel then starts (within 2 minutes).
- **Access:** comes from `activeTab`. If the panel was opened from another tab, the user gets: "On the job ad, click the WorthJob toolbar icon (or right-click → Analyze this job), then try again".
- **LinkedIn:** never read (`MANUAL_ONLY_DOMAINS`, mirrored on the server).
- **Tests:** `tests/page_capture.test.mjs`.
