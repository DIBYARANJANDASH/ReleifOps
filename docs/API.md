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
| `POST /api/v1/auth/password` | signed in | `current_password`, `new_password` (12+); ends your other sessions |
| `GET /api/v1/admin/users` | admin | `limit` (max 200), `offset` |
| `POST /api/v1/admin/users` | admin | `email`, `display_name`, `password` (12+), `roles`, `reason` |
| `PATCH /api/v1/admin/users/{id}` | admin | `roles`, `active`, `password` (reset), `reason`. Reset is refused for accounts in another organization too |
| `GET /api/v1/admin/audit-events` | admin | newest first |
| `POST /api/v1/reports` | any role | needs `Idempotency-Key` (8-100 of `A-Z a-z 0-9 _ -`). `201` new, `200` same report again, `409` key reused |
| `GET /api/v1/reports` | any role | coordinators and admins see all, others their own. `status`, `limit`, `offset` |
| `GET /api/v1/reports/{id}` | reporter, coordinator, admin | includes evidence list |
| `POST /api/v1/reports/{id}/evidence` | reporter, coordinator | multipart field `file`. `200` if the file is already attached |
| `GET /api/v1/evidence/{id}` | as for the report | always a download |
| `GET /api/v1/reports/{id}/analysis` | coordinator | machine draft, missing fields, possible duplicates |
| `POST /api/v1/reports/{id}/review` | coordinator | `action`, `reason`, `incident_id` (to link), `incident` (your own facts) |
| `GET /api/v1/incidents`, `GET /api/v1/incidents/{id}` | coordinator, resource manager, admin | `status`, `limit`, `offset` |
| `POST /api/v1/incidents/{id}/verification` | coordinator | `status`, `reason` |
| `POST /api/v1/incidents/{id}/risk-assessments` | coordinator | scores the incident with the current ruleset |
| `GET /api/v1/resources`, `GET /api/v1/resources/{id}/history` | coordinator, resource manager, admin | |
| `POST /api/v1/resources`, `PATCH /api/v1/resources/{id}` | resource manager | `PATCH` needs `version` and `reason`; `409` if it changed |
| `GET /api/v1/incidents/{id}/needs` | coordinator, resource manager, admin | |
| `POST /api/v1/incidents/{id}/needs`, `PATCH /api/v1/needs/{id}` | coordinator, resource manager | |
| `POST /api/v1/allocations/proposals` | coordinator, resource manager | `include_unverified`, `depot_capacity`. Changes no inventory |
| `GET /api/v1/allocations` | coordinator, resource manager, admin | `changed_resource_ids` marks outdated proposals |
| `POST /api/v1/allocations/{id}/edit` | coordinator, resource manager | new proposal; the old one is superseded |
| `POST /api/v1/allocations/{id}/decision` | resource manager | `approved` takes stock and creates tasks; `409` if anything changed |
| `GET /api/v1/tasks`, `POST /api/v1/tasks/{id}/status` | view as above; change: resource manager | `done`, or `cancelled` (returns stock) |
| `POST /api/v1/situation-reports/drafts` | coordinator | |
| `GET /api/v1/situation-reports` | coordinator, resource manager, admin | `outdated_incident_ids` marks stale drafts |
| `POST /api/v1/situation-reports/{id}/decision` | coordinator | `409` if incidents changed since drafting |
| `GET /api/v1/situation-reports/{id}/export` | coordinator, resource manager, admin | Markdown; approved reports only |
| `GET /api/v1/overview` | coordinator, resource manager, admin | counts, priority incidents, shortages, recent activity |
| `POST /api/v1/logistics/routes` | coordinator, resource manager | `resource_id`, `incident_id`; estimate unless a routing server is set |
| `GET /metrics` | bearer token | `404` unless `RELIEFOPS_METRICS_TOKEN` is set |
| `GET /health`, `GET /health/ready` | anyone | liveness; database reachable |

## Reports and evidence

Report body: `text` (required, up to 10,000 characters), `location` `{latitude, longitude}`,
`location_description`, `observed_at` (with time zone). Reuse the same `Idempotency-Key` when
retrying a submission. New reports are `received`; the worker moves them to `needs_review`.

Evidence: JPEG, PNG, WebP, PDF or plain text, decided from the content; 10 MB and 10 files per
report. Request bodies other than uploads are limited to 128 KB.

## Review

Actions: `create_incident`, `link_to_incident`, `request_clarification`, `reject`, `reopen`
(undo a rejection). A new incident is always `unverified`; verifying it is a separate call.
Duplicate suggestions carry a similarity score and any conflicting facts. They are hints.

## Errors

`{"error": {"code", "message", ...}}` with status `401` not signed in, `403` not allowed or bad
CSRF token, `404` missing (including another organization's record), `409` conflict,
`413` too large, `415` file type not accepted, `429` too many requests (`Retry-After`), `422` invalid input (`fields` lists the problems; submitted values are not echoed).
