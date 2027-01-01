# Implementation Plan

Each milestone ends with passing tests and a short report. A milestone that needs PostgreSQL
is not complete until its tests have run against a real PostgreSQL + PostGIS.

| # | Milestone | Delivers | Done when | Needs |
|---|---|---|---|---|
| 1 | Contracts and domain core (**done**) | Pydantic schemas, enums, state machines, permission matrix, risk rules, duplicate scoring, allocation optimizer | Unit tests pass, including insufficient resources, stale inventory and missing data | Python only |
| 2 | Foundation (**done**) | FastAPI, models, migrations, auth, organization scope, audit events | API, database and cross-organization tests pass | PostgreSQL + PostGIS |
| 3 | Report intake (**done**) | Report and evidence APIs, jobs table, worker | Malformed, oversized and repeated submissions are handled | 2 |
| 4 | Intelligence and verification (**done**) | Report Intelligence and Verification agents, LangGraph workflow, review and verify APIs | Timeout, invalid LLM output, prompt injection, duplicate and repeated-run tests pass | 3 |
| 5 | Frontend core (**done**) | Shell, login, report form, Incident Desk with synced map, detail, Verification Workspace | Component tests and one end-to-end flow pass | Node, 4 |
| 6 | Resources and allocation (**done**) | Inventory, needs, proposals, approval, Resource Center, Allocation Planning | Approval and stale-inventory tests pass | 5 |
| 7 | Situation reports (**done**) | Source-linked drafts, approval, export | Every claim has a source; unapproved drafts cannot be exported | 6 |
| 8 | Hardening (**done**, deployment files only) | Overview, Administration, logistics adapter, metrics, seed data, demo, security review, deployment | Demo runs from a clean checkout | 7 |

`README.md`, `docs/API.md` and `docs/DECISIONS.md` start at milestone 2 and grow with the code.
The existing `readme` file is kept until `README.md` replaces it by agreement.

## Ownership, if several agents work in parallel

Parallel work starts only after milestone 1 fixes the contracts.

| Owner | Writes to |
|---|---|
| Lead | `schemas/`, `domain/`, dependency files, `docs/`, integration |
| Backend | `db/`, `services/`, `api/`, `migrations/` |
| Agent workflow | `agents/`, `workflows/`, `providers/llm*`, `worker/` |
| Frontend | `frontend/` |
| Codebase explainer | read-only |

Changes to `schemas/` go through the lead.

## Decisions needed from the project owner

1. **Database setup** before milestone 2: native PostgreSQL + PostGIS on Windows
   (recommended for this machine's memory), PostgreSQL in WSL, or Docker.
2. **Node.js LTS** install before milestone 5.
3. Confirm the permissions table and the risk factors in ARCHITECTURE.md.
4. **LLM provider** (Gemini or OpenAI) before real extraction is wanted. The fake provider
   is enough until then.
