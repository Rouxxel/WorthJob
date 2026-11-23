# Legal documents (drafts)

> **None of these documents is legal advice or approved for publication yet** (gap G-030). They were drafted on 2026-11-23 from what the code actually does, so they can be checked against it, and they need review by a qualified lawyer before real users rely on them.

| Document | For | Publish where |
|---|---|---|
| [PRIVACY_POLICY.md](PRIVACY_POLICY.md) | Everyone (GDPR art. 13/14) | Website, Chrome Web Store listing, link from the extension |
| [TERMS_OF_SERVICE.md](TERMS_OF_SERVICE.md) | Everyone | Website; accept at sign-up |
| [../user/API_TERMS.md](../user/API_TERMS.md) | MCP plan / API users | With the API docs |
| [SUBPROCESSORS.md](SUBPROCESSORS.md) | Everyone (linked from the privacy policy) | Website |
| [COOKIES.md](COOKIES.md) | Everyone | Website (no banner needed while no cookies are set) |
| [IMPRINT.md](IMPRINT.md) | Required in Germany and other EU countries | Website footer |
| [CHROME_WEB_STORE_DISCLOSURES.md](CHROME_WEB_STORE_DISCLOSURES.md) | The Chrome Web Store dashboard | Not published as a page |

`../user/PRIVACY_NOTICE.md` was the first draft; it now points to the privacy policy.

## Owner checklist before publishing

1. **Identity:** fill in the controller and provider (name, address, email) in every document, the imprint and the supervisory authority.
2. **Data processing agreements:** sign or accept DPAs with Supabase, Render, Google, Tavily and Vercel, and record each transfer mechanism in SUBPROCESSORS.md.
3. **Gemini terms:** use Gemini under paid terms. On the free tier, Google may use submitted content to improve its products, which doesn't match the policy.
4. **Render region:** `render.yaml` sets no region, so the API probably runs in Render's default US region. Either move the service to **Frankfurt** (it has to be recreated) and update §3/§4, or keep the US and document the transfer.
5. **IP addresses in logs:** *resolved 2026-11-23.* The API's own access log (which recorded client IPs) is off (`network.access_log: false`). The hosting providers' request logs (Render, Vercel) still contain IP addresses; confirm their retention for privacy policy §5.
6. **Usage-event retention:** choose a period (privacy policy §5).
7. **Consent at sign-up:** add "I accept the Terms and have read the Privacy Policy" to account creation (a code change in the extension and API), and record the version accepted.
8. **Chrome Web Store build:** the packaged extension also allows `http://localhost:8000` and `http://127.0.0.1:8000` for developer mode. Consider a store build without them, to keep the permission justification simple.
9. **Payment terms:** when Stripe launches, complete §3 of the terms (billing, renewal, cancellation, refunds, VAT, 14-day withdrawal).
10. **Legal review:** have all of the above reviewed, then publish (for example as pages on the website) and link the URLs from the extension, the store listing and the website footer.
