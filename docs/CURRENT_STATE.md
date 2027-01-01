# Current State

Repository discovery, 2027-01-01. The tables below describe the repository as found.

**Since then:** milestone 1 added `backend/` (contracts and domain logic, with unit tests).
Milestone 2 added the API foundation, database, authentication, user administration and audit.
Milestone 3 added report and evidence intake and the background worker.
Milestone 4 added the intake workflow, two agents, review, verification and risk assessment.
Milestone 5 added the web app: sign-in, reports, Incident Desk, detail and verification.
Milestone 6 added inventory, needs, allocation proposals, approval and tasks.
Milestone 7 added situation report drafts, approval and export.
Milestone 8 added overview and administration screens, route estimates, metrics, rate limits,
the demo script, a security review and untried deployment files.
Not done: deployment, trials of real AI or routing services, and the gaps in `SECURITY.md`.

## Repository

| Item | Finding |
|---|---|
| Location | `ReleifOps/` (git repository), inside an outer workspace folder |
| Remote | `github.com/DIBYARANJANDASH/ReleifOps`, branch `main` |
| History | One commit: `db64601 readme file` |
| Tracked files | `readme` (project overview and target users) |
| Application code | None |
| Dependency files, env config, migrations, API routes, auth | None |
| Tests | None. **Baseline: 0 tests, nothing to run.** |
| Reusable modules | None |

Outside the repository, `../.venv` is an empty Python 3.12.10 virtual environment (only `pip`).

## Development machine

| Tool | Windows | WSL Ubuntu 22.04 | Needed for |
|---|---|---|---|
| Python | 3.12.10 | 3.10.12 | Backend |
| Git | 2.43.0 | not checked | Version control |
| Node / npm | missing | missing | Frontend |
| PostgreSQL + PostGIS | not found (installed later, see LOCAL_DATABASE.md) | `psql` missing | Database, integration tests |
| Docker | missing | missing | Optional containers, deployment builds |

- RAM: 7.7 GB total, about 0.23 GB free at the time of the check. Running Docker Desktop
  alongside an editor would likely be tight.
- Disk: about 147 GB free.
- The project sits under OneDrive. Syncing `node_modules` and `.venv` is slow and can lock
  files. Consider moving the project outside OneDrive before the frontend is installed.

## Gap against `context.md`

Everything in `context.md` is still to be built: all phases after Phase 0.

## Gaps and conflicts inside the specification

| # | Issue | Proposed resolution |
|---|---|---|
| 1 | No `SituationReport` entity, although drafts need approval and listing | Add `SituationReport` |
| 2 | No endpoints for login, evidence upload, tasks, administration or situation report approval | Add them (see ARCHITECTURE.md, API) |
| 3 | Authentication method is not chosen | Server-side sessions in httpOnly cookies, with CSRF protection |
| 4 | Report review and incident verification overlap | Report review creates or links an *unverified* incident; verification is a separate human action on the incident |
| 5 | Logistics Assistant is in the agent list but not in the LangGraph workflow | Call it on demand from Allocation Planning, outside the intake graph |
| 6 | Diagram draws a line from PostgreSQL to the React app | The frontend reads data only through FastAPI |
| 7 | Diagram draws agents connected directly to PostgreSQL, but agents must not have unrestricted database access | Agents receive typed, organization-scoped inputs; application services do all reads and writes |
| 8 | Incident, report and allocation statuses are not defined | See ARCHITECTURE.md, State models |
| 9 | Who may approve what is not defined | See ARCHITECTURE.md, Permissions (needs owner confirmation) |

The repository and folder are spelled "ReleifOps"; the product is "ReliefOps". Code will use
`reliefops`.

Node.js 26 LTS was installed for milestone 5 in `%LOCALAPPDATA%\ReliefOps\node` (on the user PATH).
