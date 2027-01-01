# Architecture

The parts below are implemented except where noted. `context.md` holds the requirements; this file
says how we meet them. Deployment is prepared but untried (`DEPLOYMENT.md`).

## Shape

A modular monolith: one Python codebase run as two processes (API and worker), plus a React app.

```mermaid
flowchart TD
    UI[React + TypeScript] -->|HTTPS /api/v1| API[FastAPI]
    API --> SVC[Application services<br/>authorization, transactions, audit]
    SVC --> DB[(PostgreSQL + PostGIS)]
    SVC --> STORE[(Private evidence storage)]
    SVC --> Q[[jobs table]]
    Q --> W[Worker]
    W --> G[LangGraph workflows]
    G --> A[Agents: typed in, typed out]
    A --> LLM[LLM provider]
    W --> SVC
    SVC --> D[Domain: risk rules, duplicate scoring,<br/>allocation optimizer, state machines]
```

## Layout

```
backend/
  app/
    domain/       pure Python: enums, rules, optimizer. No database, web or LLM imports
    schemas/      Pydantic contracts shared by API and agents
    db/           SQLAlchemy models, repositories
    services/     use cases: permission check, transaction, audit event
    agents/       one package per agent
    workflows/    LangGraph graphs
    providers/    LLM, storage, routing adapters
    api/v1/       routers
    worker/       job loop
  migrations/     Alembic
  tests/
frontend/src/
docs/
```

## Key choices

| Choice | Reason |
|---|---|
| PostgreSQL `jobs` table with `FOR UPDATE SKIP LOCKED` | No extra broker to run. Behind an interface so Cloud Tasks or Pub/Sub can replace it |
| Synchronous SQLAlchemy | Simpler to test; avoids async driver event-loop problems on Windows |
| Fake LLM provider as default | Tests and demo are repeatable and need no API key; Gemini or OpenAI plug in behind the same interface |
| Local private folder for evidence in development | A Google Cloud Storage adapter exists (tested with a stand-in only); files are only served through an authorized endpoint |
| Duplicate matching from distance, time window, incident type and `pg_trgm` text similarity | Explainable; Qdrant is left out of the MVP |
| Leaflet | Small, and enough for markers and clustering |
| Straight-line distance, labelled "estimated" | Used unless an OSRM server is configured; tested with simulated responses only |
| OR-Tools CP-SAT | Integer quantities and capacity constraints |

## Human approval

Workflows do not stay paused waiting for people. The intake graph ends with the report in
`needs_review`, and that state lives in PostgreSQL. A human decision is an ordinary,
authorized API call, which may enqueue the next job. A failed run is repeated by the job
retry; there are no persistent checkpoints yet (DECISIONS.md, 14). No agent or workflow node can call an approval service.

## Idempotency

- Report submission takes an `Idempotency-Key`, unique per organization.
- A job is unique on (report, workflow version).
- Writes are upserts on natural keys, so a retried node cannot create a second incident or task.

## State models

| Object | States |
|---|---|
| Report | `received` → `processing` → `needs_review` → `linked` or `rejected`; also `failed` (retry, or manual review), `clarification_requested`; `rejected` can return to `needs_review` |
| Incident | `unverified` → `verified`, `disputed`, `rejected` or `clarification_requested`; `rejected` can be reopened to `unverified`; every change is a `VerificationEvent` |
| Allocation proposal | `proposed` → `approved`, `rejected` or `superseded` (an edit creates a new proposal) |
| Situation report | `draft` → `approved` or `rejected`; only approved reports can be exported |

Approving an allocation re-checks resource row versions. If inventory changed, the API returns
`409` and the proposal must be regenerated.

## Agent contracts

| Agent | Input | Output | Tools allowed | On failure |
|---|---|---|---|---|
| Report Intelligence | report text, evidence text, reported location and time | incident draft, missing fields, quality flags | LLM | Bounded retry, then manual entry |
| Verification Assistant | draft, candidate reports already filtered by organization | duplicate candidates, conflicts, reasons | none (optional LLM wording) | Show deterministic matches only |
| Risk Assessment | structured incident fields | band, factor contributions, missing data, ruleset version | none | Fail visibly |
| Resource Allocation | needs, inventory snapshot | plans, assumptions, unmet demand | optimizer | Solver time limit; report no plan |
| Logistics | origin, destination | routes, provider, retrieved-at | routing provider | Estimated distance only |
| Situation Report | authorized records | draft with a source ID on each claim | LLM | Template-only draft |

LLM output is validated against the schema. Invalid output is retried a limited number of
times, then routed to a person. Report and evidence text is passed as data; agents that read it
have no tools that change anything.

Every extracted or derived value carries provenance: `reported`, `extracted`, `verified`,
`disputed` or `estimated`, plus source ID and timestamp.

## Data

Entities from `context.md` section 7, plus `SituationReport` and `Job`. UUID keys.
`organization_id` on every tenant record. Repositories require an organization, and access to
another organization's record returns `404`. Original report content is never updated.

## Permissions (needs owner confirmation)

| Action | Volunteer | Field responder | Coordinator | Resource manager | Admin |
|---|---|---|---|---|---|
| Submit report | yes | yes | yes | yes | yes |
| View reports | own | own | all | own | all |
| View incidents | no | no | yes | yes | yes |
| Review report, verify incident | no | no | yes | no | no |
| Edit inventory | no | no | no | yes | no |
| Create allocation proposal | no | no | yes | yes | no |
| Approve or reject allocation | no | no | no | yes | no |
| Approve situation report | no | no | yes | no | no |
| Manage users | no | no | no | no | yes |

A person may hold several roles. Admin does not imply approval rights.

## Risk ruleset v1 (placeholder)

Factors: people affected, reported urgency, infrastructure damage, access constraints.
Unknown values are listed as missing, not silently scored as "no impact". Verification status
is shown next to the band but does not lower it, so an urgent unverified report is not buried.
A life-threatening report is never ranked below `high`. The weights are in
`domain/risk_rules_v1.py`. They are placeholders until someone who knows disaster response
reviews them.

## API

`context.md` section 8, plus:

- `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
- `POST /api/v1/reports/{id}/evidence`, `GET /api/v1/evidence/{id}`
- `GET /api/v1/tasks`
- `POST /api/v1/situation-reports/{id}/decision`
- `GET|POST /api/v1/admin/users`

## Observability

Structured logs with request, job and workflow IDs, without report text, reporter identity or
precise location. Prometheus metrics behind a token; OpenTelemetry traces when a collector is set.
