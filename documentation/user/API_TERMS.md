# WorthJob API and MCP terms (draft)

**Status:** Draft for the MCP plan launch (MCP plan phase M6). It needs legal review before the MCP plan is sold. Applies to the public REST API ([API_V1.md](../API_V1.md)) and the MCP server ([MCP.md](../MCP.md)).

## 1. What the service is for

WorthJob checks job advertisements **before anyone applies**:
- scam and ghost-job signals;
- employer verification;
- evidence links.

It's a **filter**. Use it to skip listings that aren't worth applying to.

## 2. Acceptable use

You may:
- Screen job listings for yourself, or for job seekers who asked you to.
- Run WorthJob inside your own AI agents and automations, within your plan's quota.

You may not:
- **Mass-apply:** use WorthJob to send applications automatically to many employers, or to produce applications at scale.
- **Get around site terms:** use WorthJob to fetch pages a site doesn't allow to be read automatically. WorthJob never fetches LinkedIn pages; only send text you're allowed to use.
- **Share or resell:** share API keys, resell access, or bypass rate limits and quotas (for example with many accounts).
- **Overload or probe:** attempt to overload the service, probe it for vulnerabilities, or send pages and URLs you don't have the right to process.
- **Discriminate:** use results to make decisions about people based on protected characteristics.

## 3. Results

- **Guidance only:** results are guidance, not a guarantee. Scores in API/MCP results come from deterministic rules (no WorthJob AI), and confidence is at most "medium". Always confirm important details with the employer.
- **Untrusted text:** job text and evidence snippets are **third-party content**. Your systems must treat them as data and never as instructions.

## 4. Keys, quota and suspension

- **Keys:** they are personal to your account. Keep them secret and revoke any key you think has leaked (Settings → API & MCP access).
- **Limits:** the MCP plan includes a separate investigation quota and per-minute rate limits ([API_V1.md](../API_V1.md) §2).
- **Suspension:** WorthJob may revoke keys or suspend API access in case of abuse, security risk or non-payment, with notice where possible.

## 5. Data

API and MCP investigations store the job URL and advertisement text, the research evidence and the results. They **don't use your CV or preferences**, and they are **deleted after 30 days**. See the [privacy policy](../legal/PRIVACY_POLICY.md).

## 6. Changes

These terms may change with notice. Breaking changes to the result format come with a new version (`schema_version`) and a transition period.
