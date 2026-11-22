# WorthJob Chrome extension

Manifest V3 **side panel**: the main WorthJob interface. Clicking the toolbar icon opens the panel, which stays open while you browse. Vanilla HTML, CSS and ES modules; no build step and no npm runtime dependencies.

> Phase 2: sign in, paste a job URL → Analyze → live progress → open the (placeholder) report; settings page placeholder. Full guide: [EXTENSION.md](../documentation/EXTENSION.md).

## Load it

1. Start the API (`backend/`, see [DEVELOPMENT.md](../documentation/DEVELOPMENT.md)).
2. `chrome://extensions` → enable **Developer mode** → **Load unpacked** → select this `extension/` folder.
3. Add the extension ID to `ALLOWED_ORIGINS` in `backend/.env` (`chrome-extension://<id>`).
4. Click the WorthJob icon → **Connection diagnostics** → **Check connection**.

## Structure

```
extension/
├── manifest.json            MV3: side panel, service worker, permissions storage + sidePanel, backend host only
├── background.js            opens the panel on icon click; removes legacy storage keys on install
├── sidepanel.html/.css/.js  side panel UI
├── lib/
│   ├── config.js            backend base URL (default + chrome.storage override), storage keys
│   ├── storage.js           promise wrapper around chrome.storage.local
│   ├── api.js               fetch client: base URL, Bearer token, timeout, ApiError mapping
│   └── auth.js              sign-in state: login/register/logout, token expiry, cached user
├── assets/                  icons 16/32/48/128
├── tests/                   node:test unit tests (chrome.* mocked in tests/mocks/chrome.js)
├── scripts/
│   ├── check_manifest.mjs   MV3, permission allowlist, CSP, no inline/remote scripts, version = ../VERSION
│   ├── package.mjs          builds dist/worthjob-extension-<version>.zip (optionally --backend <url>)
│   └── zip.mjs              dependency-free, reproducible zip writer
└── package.json             scripts only
```

## Commands

```bash
npm test                                   # unit tests
npm run check                              # manifest / permission / CSP checks
npm run package                            # dist/worthjob-extension-<version>.zip (local backend)
npm run package -- --backend https://api.example.org   # release build for another backend (https only)
```

## Configuration

The backend URL defaults to `http://localhost:8000`. To point a development install elsewhere without rebuilding, open the side panel DevTools (right-click → Inspect) and run:

```js
chrome.storage.local.set({ backendBaseUrl: 'http://127.0.0.1:8000' })
```

The URL must also be allowed by `host_permissions`.

| Storage key | Meaning |
|---|---|
| `backendBaseUrl` | Optional backend override (development) |
| `authToken` | Access token (removed on sign-out, expiry or any 401) |
| `authExpiresAt` | Token expiry (ms since epoch) |
| `authUser` | Cached copy of `GET /users/me` |
| `currentInvestigationId` | Investigation being polled (resumes when the panel reopens) |

## Rules

- Only `storage` and `sidePanel` permissions, and the backend origin as the only host permission. No content scripts, no `tabs`, no `cookies`, no `<all_urls>` (PRD §17).
- No inline scripts, inline event handlers or remote code (MV3 CSP). Server and LLM text is rendered with `textContent` only.
- The extension never holds Supabase, Gemini or Tavily credentials. It only talks to the WorthJob API.
- The `version` in `manifest.json` and `package.json` must equal the repository `VERSION` file.
