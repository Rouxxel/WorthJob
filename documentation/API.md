# WorthJob — API reference

**Version:** 1 (Phase 1). Updated with every endpoint change (plan §5.4).

- Base URL (local): `http://127.0.0.1:8000`
- Interactive docs: `/docs` (Swagger UI), `/redoc`, `/openapi.json`, generated from the code and always current
- Content type: `application/json`
- Authentication: `Authorization: Bearer <access_token>` (from register or login)

## 1. Conventions

### Error shape

Every error response:

```json
{ "error_code": "AUTH_INVALID_CREDENTIALS", "message": "Invalid email or password. ..." }
```

Validation errors (422) add `details: [{ "field": "body.email", "issue": "..." }]`. Submitted values are never echoed back. `message` is safe to show to users. Clients should branch on `error_code`.

### Rate limits

Limits are configured per endpoint in `config_file.json` and keyed per IP, or **per user** for authenticated endpoints (`user_or_ip_key`). Exceeding a limit returns 429 `RATE_LIMITED`. Limits are in-memory per API process.

## 2. Endpoints

### `GET /` — liveness

200 `{ "status": "ok", "message": "...", "redis": "disabled" }`. Limit: 25/minute per IP.

### `GET /health` — health check

200 `{ "status": "ok" | "degraded", "db": "ok" | "unavailable" | "not_configured", "redis": "disabled" | "connected" | "unavailable", "version": "0.2.0" }`. Always returns 200; `status` is `degraded` when the database isn't reachable. Limit: 60/minute per IP.

### `POST /auth/register` — create an account

Body:

```json
{ "email": "person@company.co.uk", "password": "Str0ng!Passw0rd", "display_name": "Ada" }
```

| Field | Rules |
|---|---|
| `email` | Standards-based validation (corporate, university and country domains accepted); stored lower-case |
| `password` | 8–128 characters with lower-case, upper-case, a digit and a symbol |
| `display_name` | Optional, up to 120 characters |

201 → [Token response](#token-response). Creates the user and an empty profile, and records `account_created`.

| Status | `error_code` |
|---|---|
| 400 | `AUTH_INVALID_EMAIL`, `AUTH_WEAK_PASSWORD` (message explains the rule) |
| 409 | `AUTH_EMAIL_TAKEN` (case-insensitive) |
| 422 | `VALIDATION_ERROR` (missing or over-long fields) |
| 429 | `RATE_LIMITED` (5/minute per IP) |
| 503 | `DB_UNAVAILABLE` |

### `POST /auth/login` — sign in

Body: `{ "email": "...", "password": "..." }`. The email is matched case-insensitively.

200 → [Token response](#token-response).

| Status | `error_code` |
|---|---|
| 401 | `AUTH_INVALID_CREDENTIALS`. **Identical** for an unknown email, a wrong password, a temporarily locked account and a deleted account. |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` (10/minute per IP) |
| 503 | `DB_UNAVAILABLE` |

After **5** consecutive failures, the account is locked for **15 minutes** (`config_file.json` → `auth`). During the lockout, even the correct password returns 401. A successful login resets the counter.

### `GET /users/me` — current user

Requires a Bearer token. 200 → [User](#user). Limit: 60/minute **per user**.

| Status | `error_code` |
|---|---|
| 401 | `AUTH_REQUIRED` (no token), `AUTH_INVALID_TOKEN` (bad signature, issuer or type, or the account was deleted), `AUTH_TOKEN_EXPIRED` |
| 429 | `RATE_LIMITED` |

## 3. Schemas

### Token response

```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": { "...": "User" }
}
```

The token is an HS256 JWT with claims `sub` (user id), `iat`, `exp`, `jti`, `iss` = `worthjob-api` and `typ` = `access`. Its lifetime is `JWT_ACCESS_TOKEN_TTL_MINUTES` (default 1440 minutes = 24 h). Refresh tokens are P1.

### User

```json
{
  "id": "36dc7352-c9be-4ea2-97fc-de222bb4561f",
  "email": "person@company.co.uk",
  "is_admin": false,
  "created_at": "2026-11-22T01:02:02.250511Z",
  "display_name": "Ada",
  "onboarding": { "has_cv": false, "preferences_completed": false }
}
```

## 4. Error-code catalogue

| Code | HTTP | Meaning |
|---|---|---|
| `BAD_REQUEST` | 400 | Generic invalid request |
| `AUTH_INVALID_EMAIL` | 400 | Email address is not valid |
| `AUTH_WEAK_PASSWORD` | 400 | Password doesn't meet the rules |
| `AUTH_REQUIRED` | 401 | No Bearer token sent |
| `AUTH_INVALID_CREDENTIALS` | 401 | Sign-in failed (any reason) |
| `AUTH_INVALID_TOKEN` | 401 | Token invalid, or the account no longer exists |
| `AUTH_TOKEN_EXPIRED` | 401 | Token expired; sign in again |
| `FORBIDDEN` | 403 | Authenticated but not allowed (for example non-admin) |
| `NOT_FOUND` | 404 | Unknown route or resource (also used for other users' resources) |
| `METHOD_NOT_ALLOWED` | 405 | Wrong HTTP method |
| `AUTH_EMAIL_TAKEN` | 409 | Email already registered |
| `VALIDATION_ERROR` | 422 | Body or parameters failed validation |
| `RATE_LIMITED` | 429 | Too many requests |
| `INTERNAL_ERROR` | 500 | Unexpected error (details only in server logs) |
| `DB_UNAVAILABLE` | 503 | Database not configured or unreachable |

## 5. Planned endpoints

From PRD §16, added in later phases:

| Phase | Endpoints |
|---|---|
| 2 | `POST /jobs/analyze`, `GET /jobs/{id}/status`, `GET /reports/{id}` |
| 3 | `POST /jobs/{id}/manual-input` |
| 6 | `GET/PUT /profile`, `PUT /profile/preferences`, `GET /profile/questionnaire`, `POST/GET/DELETE /profile/cv` |
| 9 | `GET /reports`, `DELETE /reports/{id}`, `POST /reports/{id}/feedback`, `GET /analytics/admin`, `POST /analytics/events`, `DELETE /users/me` |
