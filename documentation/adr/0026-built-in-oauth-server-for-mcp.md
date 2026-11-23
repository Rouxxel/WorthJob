# ADR-0026: A built-in OAuth 2.1 authorization server for MCP

- **Status:** Accepted (owner decision, 2026-11-23: Option A, after first choosing Supabase Auth)
- **Date:** 2026-11-23
- **Plan reference:** [MCP_IMPLEMENTATION_PLAN.md](../MCP_IMPLEMENTATION_PLAN.md), phase M7

## Context

Some MCP hosts require standards-compliant OAuth 2.1 instead of a pasted API key: Protected Resource Metadata, a `WWW-Authenticate` challenge, PKCE and dynamic client registration. WorthJob's accounts use email, password and JWTs (ADR-005).

## Decision

WorthJob's API is its own small OAuth 2.1 authorization server, only for MCP clients:

- **Discovery:** Authorization Server Metadata (RFC 8414) and Protected Resource Metadata for `/mcp` (RFC 9728). Requests without credentials get `WWW-Authenticate: Bearer resource_metadata=…`.
- **Clients:** public clients only, registered dynamically (RFC 7591). Redirect URIs must match exactly and be `https` or loopback `http`.
- **Authorization:** authorization code with **PKCE S256 only**. Codes are single-use and last 5 minutes.
- **Consent page:** served by the API (`/oauth/authorize`). Users sign in with their WorthJob email and password, using the same checks and lockout as the extension, then allow or deny. The page sends anti-framing and no-store headers.
- **Tokens:** opaque access tokens (`wj_oat_`, 1 hour) and refresh tokens (`wj_ort_`, 30 days, **rotated** on use), stored only as HMACs with `API_KEY_PEPPER`, and revocable (RFC 7009).
- **Access:** the account needs MCP access (MCP plan or admin). API keys keep working alongside OAuth.

## Consequences

- No new vendor, and no change to existing accounts.
- More security-sensitive code to own; it's covered by flow tests and a security review in the launch checklist.
- Migration 0013 adds `oauth_clients`, `oauth_codes` and `oauth_tokens` (RLS on).

## Alternatives considered

- **Supabase Auth as the authorization server:** briefly implemented, then replaced. It needed Supabase identities, a separate consent site and a beta feature.
- **API keys only:** some MCP hosts can't connect.
