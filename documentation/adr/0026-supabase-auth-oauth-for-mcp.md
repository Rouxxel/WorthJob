# ADR-0026: Supabase Auth is the OAuth 2.1 authorization server for MCP

- **Status:** Accepted (owner decision, 2026-11-23)
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md](../MCP_IMPLEMENTATION_PLAN.md), phase M7; revisits [ADR-0015](0015-supabase-data-platform.md), which didn't use Supabase Auth

## Context

Some MCP hosts require standards-compliant OAuth 2.1 instead of a pasted API key: Protected Resource Metadata, a `WWW-Authenticate` challenge, PKCE, and dynamic client registration. WorthJob's own accounts use email, password and JWTs (ADR-005).

## Decision

- **Authorization server:** Supabase Auth's OAuth 2.1 server (beta), with dynamic client registration and asymmetric JWT signing keys.
- **Resource server:** WorthJob's `/mcp`. It:
  - publishes `/.well-known/oauth-protected-resource[/mcp]`, pointing at `https://<ref>.supabase.co/auth/v1`;
  - challenges with `WWW-Authenticate: Bearer resource_metadata=...`;
  - verifies Supabase access tokens against the project JWKS (ES256/RS256 only), issuer and audience `authenticated`.
- **Account mapping:** a token maps to the **WorthJob account with the same email**. That account still needs MCP access.
- **Consent page:** `frontend /oauth/consent` on Vercel. The user proves the email with a Supabase one-time code, then approves or denies.
- **API keys** keep working alongside OAuth.

## Consequences

- No migration of existing accounts: Supabase Auth only proves email ownership for OAuth.
- Users who connect an AI app get a Supabase Auth identity, which counts toward Supabase's monthly active users.
- The feature is in Supabase beta, so the flow must be re-checked against Supabase changes.
- Owner set-up: enable the OAuth server, dynamic registration, asymmetric signing keys, email OTP, the Site URL and the authorization path.

## Alternatives considered

A built-in OAuth server (more code to secure); API keys only (some hosts can't connect).
