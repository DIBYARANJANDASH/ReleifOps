# Decisions

| # | Decision | Reason | Revisit when |
|---|---|---|---|
| 1 | Server-side sessions in cookies, not JWT | Access can be revoked at once | A mobile or third-party client needs tokens |
| 2 | Roles are read from the database on each request | Role removal takes effect immediately | It shows up in profiling |
| 3 | Composite `(organization_id, id)` foreign keys | The database refuses cross-organization links even if code is wrong | - |
| 4 | Audit table is append only by trigger | Catches accidental or buggy edits. The app role owns the table, so it is not proof against a compromised app | Deployment: use separate migration and runtime roles |
| 5 | Another organization's record returns `404` | Does not confirm that it exists | - |
| 6 | No public sign-up; organizations are created from the command line | Smaller attack surface | Onboarding is needed |
| 7 | An admin cannot add an email that already has an account | Joining a second organization needs that person's consent | Invitations are built. Until then the `409` reveals that an email is registered |
| 8 | Account locks after 5 failed logins for 15 minutes | Slows guessing. It also lets someone lock another person out | Multi-factor sign-in is added |
| 9 | All core tables created in the first migration | Parallel work can rely on one schema; later changes are new migrations | - |
| 10 | Local PostgreSQL without a Windows service | Low memory on the development machine | Deployment |
| 11 | A report and its job are committed together | A stored report cannot be forgotten by the worker | A cloud queue replaces the table (then use an outbox) |
| 12 | When extraction fails, the report goes to a person at once | An emergency report must not wait on a model outage | Reprocessing is wanted |
| 14 | No persistent LangGraph checkpoints (differs from `context.md`) | The graph is one step and safe to rerun; checkpoints would keep a second copy of report text | The graph gains expensive or multi-step work |
| 15 | Duplicates are computed when the reviewer opens a report, not stored | Always reflects current records | It is too slow |
| 16 | Gemini and OpenAI are called over REST without vendor SDKs | Two small adapters, easy to test | Streaming or other features are needed |
| 13 | Uploads are checked by content, kept unchanged and served only as downloads | Original evidence is preserved | See the gaps below |
| 17 | Plans cover verified incidents only, unless asked; then the plan carries a warning | Unverified reports are not treated as fact | - |
| 18 | Stock is taken at approval, not reserved at proposal | Proposals are cheap and disposable; approval re-checks versions, needs and incident status | Proposals wait long for approval |
| 19 | A resource manager may approve a plan they created | Small teams | Two-person approval is required |
| 20 | Transport limits are typed in when planning, not stored | No vehicle or depot records yet | Depots become their own records |

| # | Decision | Reason | Revisit when |
|---|---|---|---|
| 21 | Report sections are templates; a model only writes the overview | Every claim has sources by construction | Richer narrative is wanted |
| 22 | Reports never quote reporter text, and coordinates are rounded to about 11 km | Protects reporter identity and precise location | Internal-only reports need detail |
| 23 | Drafts cannot be edited; reject and generate again | Edited claims would lose their source guarantee | Coordinators need to add commentary |

**Report limits:** approval is blocked when a listed incident changes status, but not when stock
changes or new incidents arrive. Place descriptions and depot names are typed by people and appear
as written: check them before approving. Export is Markdown only.

**Planning limits:** one plan per request; no maximum distance, so far-away stock can be proposed;
no road routing; at most 500 needs and 500 inventory records at once.

| # | Decision | Reason | Revisit when |
|---|---|---|---|
| 24 | Rate limits are kept in memory per process | No extra service to run | More than one API instance matters |
| 25 | Priority is calculated when an incident is created | A new incident should not sit unranked | - |
| 26 | The API can serve the built web app | One origin and one image; cookies stay `SameSite=Strict` | A CDN is wanted |
| 27 | The demo forces the keyword matcher unless asked | Repeatable, free, sends nothing outside | - |

Not built: invitations and self-service password reset.

**Evidence gaps to close before real use**

- No malware scanning. Type checks do not show a PDF or image is safe to open.
- Photos keep their metadata, which can include the exact GPS position and device.
- Evidence files are not encrypted by the application.
- Evidence added after processing is not re-read; the analysis lists it as unanalysed.
- Images and PDFs are not read (no OCR).
