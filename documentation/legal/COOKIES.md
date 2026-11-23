# Cookies and device storage (draft)

**Website (`worth-job.vercel.app`):**
- It sets **no cookies** and uses no analytics, advertising or tracking scripts, no external fonts and no third-party embeds.
- The hosting provider (Vercel) processes the technical data needed to deliver the page, such as your IP address (see the [privacy policy](PRIVACY_POLICY.md) §3).
- **One local-storage entry,** set only if you hide the beta notice: `worthjob.betaNoticeDismissed = 1`, on your device only, to remember that choice. It's set because you asked for it, so it falls under the ePrivacy art. 5(3) "strictly necessary" exemption, and it's never sent anywhere. To remove it, clear the site's data in your browser.
- **Clicking "Add to Chrome"** sends one background request to the WorthJob API (`/health`) to wake the server. It carries no cookies or personal data; the API's host sees the technical data of the request (see the privacy policy).
- No cookie banner is needed while this stays true. [Owner: re-check before adding any analytics, embeds or fonts from a CDN.]

**Chrome extension:** it uses no cookies. It stores the following in Chrome's local extension storage, on your device only, because they're strictly necessary for the features you use (ePrivacy art. 5(3) exemption):

| Item | Purpose | Removed when |
|---|---|---|
| Sign-in token and expiry | Keeping you signed in (24 hours) | You sign out, or it expires |
| Account details (email, plan) | Showing your account and plan | You sign out |
| Server address | Connecting to the WorthJob API | You uninstall the extension |
| Current analysis id | Resuming an analysis in progress | It finishes |
| Random install id | Anonymous install statistics before sign-in | You uninstall the extension |
| "Beta notice hidden" flag | Remembering that you hid the beta notice (the Beta label stays) | You uninstall the extension |

**API sign-in page (`/oauth/authorize`):** it sets no cookies, because your email and password are sent with the form each time.
