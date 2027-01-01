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
| 8 | Account locks after 5 failed logins for 15 minutes | Slows guessing. It also lets someone lock another person out | Per-address rate limiting is added |
| 9 | All core tables created in the first migration | Parallel work can rely on one schema; later changes are new migrations | - |
| 10 | Local PostgreSQL without a Windows service | Low memory on the development machine | Deployment |

Not built yet: password change and reset, invitations, request-size and rate limits.
