# API

Implemented endpoints only. Full schemas are served at `/docs` on a running server.

## Signing in

`POST /api/v1/auth/login` with `{"email", "password", "organization_id"?}` sets two cookies:
`reliefops_session` (HttpOnly) and `reliefops_csrf`. Every request that changes data must send
the CSRF cookie's value in the `X-CSRF-Token` header.

| Method and path | Who | Notes |
|---|---|---|
| `POST /api/v1/auth/login` | anyone | `409` with a list if the account has several organizations |
| `POST /api/v1/auth/logout` | signed in | `204` |
| `GET /api/v1/auth/me` | signed in | user, roles, organization |
| `GET /api/v1/admin/users` | admin | `limit` (max 200), `offset` |
| `POST /api/v1/admin/users` | admin | `email`, `display_name`, `password` (12+), `roles`, `reason` |
| `PATCH /api/v1/admin/users/{id}` | admin | `roles`, `active`, `reason` |
| `GET /api/v1/admin/audit-events` | admin | newest first |
| `GET /health`, `GET /health/ready` | anyone | liveness; database reachable |

## Errors

`{"error": {"code", "message", ...}}` with status `401` not signed in, `403` not allowed or bad
CSRF token, `404` missing (including another organization's record), `409` conflict,
`422` invalid input (`fields` lists the problems; submitted values are not echoed).
