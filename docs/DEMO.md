# Demo

All data is invented. None of the events happened.

## Start

You need Python 3.12+, Node 22+, and PostgreSQL with PostGIS (`LOCAL_DATABASE.md`). From the
repository root:

```
powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1
```

The first run installs packages, asks you to choose a password (12+ characters) for the demo
accounts, and then serves the app at http://localhost:8000. Running it again keeps the data.
It uses the local keyword matcher, not a model, unless you pass `-UseConfiguredModel`.

Accounts, all with your password: `coordinator@demo.example`, `volunteer@demo.example`,
`manager@demo.example`, `admin@demo.example`.

## Walkthrough

1. **Volunteer**, Reports: submit "SYNTHETIC: house fire near the school, 3 people trapped"
   and pick a location on the map. It is queued; nothing is an incident yet.
2. **Coordinator**, Verification: open the drafted report. Compare the draft with the original
   text, correct it, and create an incident. Two of the seeded reports describe the same flood:
   the second is flagged as a possible duplicate, and you decide.
3. On the incident page: see the priority and its factors, add a resource need, and verify the
   incident with a reason.
4. **Coordinator**, Allocation: create a proposal, check the quantities, request a route, and
   approve it with a reason. Stock is reserved only on approval. Nothing is dispatched.
5. **Coordinator**, Situation: draft a report, read it, and publish it with a reason.
6. **Coordinator**, Overview: counts, priority incidents, shortages and recent activity.
7. **Admin**, Administration: add a user and read the audit log of what you just did.

Things to try: sign in as the volunteer and look for the coordinator screens; submit the same
report twice; ask for more of a resource than is in stock.

## Start over

The demo never deletes data. To start clean, create an empty database with the `postgis` and
`pg_trgm` extensions and point `RELIEFOPS_DATABASE_URL` at it before running the script.
