# WorthJob landing page

Single-page marketing site ("Jobs worth your while") built with React 19, Vite 8, Tailwind CSS 4 and TypeScript. It's frontend only and talks to no backend.

## Develop

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # type-check + production build into dist/
```

## Environment variables

All are optional and public by design: they're compiled into the page. The full list with explanations is in [`.env.example`](.env.example).

| Variable | Effect when set |
|---|---|
| `VITE_CHROME_WEB_STORE_URL` | "Add to Chrome" opens the Chrome Web Store listing |
| `VITE_DONATION_URL` | The Donate button appears |
| `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` | The MCP sign-in consent page at `/oauth/consent` works |

- **Locally:** copy `.env.example` to `.env.local`.
- **On Vercel:** add the variables under Project → Settings → Environment Variables, then redeploy.
- **Never** put secrets in `VITE_` variables. Use only Supabase's publishable key, never the secret or service_role key.

## Deploy on Vercel

1. Import the repository in Vercel and set **Root Directory** to `frontend`. Vercel detects Vite through `vercel.json`.
2. **Optional:** once the Chrome Web Store listing is approved, add the environment variable `VITE_CHROME_WEB_STORE_URL=https://chromewebstore.google.com/detail/<id>` and redeploy.
3. **MCP sign-in (OAuth, optional):** set `VITE_SUPABASE_URL` (`https://<ref>.supabase.co`) and `VITE_SUPABASE_PUBLISHABLE_KEY` (the project's publishable key, which is public by design) to enable the consent page at `/oauth/consent`.
4. **Optional:** set `VITE_DONATION_URL` (for example a Stripe Payment Link or Ko-fi page) to turn on the **Donate** button; without it the page shows "Donations coming soon".

## "Add to Chrome" button

Chrome doesn't let websites install extensions directly, so the button (`src/lib/install.ts`) behaves differently by browser:

| Visitor | What happens |
|---|---|
| Chrome, Edge, Brave or another Chromium browser, with `VITE_CHROME_WEB_STORE_URL` set | Opens the Chrome Web Store listing (one-click install there) |
| Chromium, no store URL yet | Downloads `public/downloads/worthjob-extension.zip` and shows the three "Load unpacked" steps |
| Firefox, Safari | Explains WorthJob is a Chrome extension, then redirects to the Chrome download page |
| Phone or tablet | "Available for Chrome on desktop" |

## Updating the downloadable extension

The zip must be built with the **hosted** backend URL, or visitors' extensions will try to reach `localhost`:

```bash
cd extension
EXTRA_HOST_PERMISSIONS=https://<your-api-host>/* npm run package -- --backend https://<your-api-host>
cp dist/worthjob-extension-*.zip ../frontend/public/downloads/worthjob-extension.zip
```

The font BBH Bogle is licensed under SIL OFL 1.1 (`public/fonts/OFL.txt`).
