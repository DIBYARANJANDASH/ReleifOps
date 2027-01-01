# Security review

Reviewed 2027-01-02 by the author of the code. It is not an independent review or a penetration
test. **Do not use this with real incident data until the open items are dealt with.**

## In place, with tests

| Risk | Control |
|---|---|
| Reading another organization's data | Queries scoped to the session's organization; composite foreign keys; `404` |
| Acting without permission | Role check in the service layer; every API operation refuses anonymous callers |
| Cross-site request forgery | `SameSite=Strict` cookies and a CSRF header on every change |
| Stolen database | Passwords hashed with argon2; only hashes of session tokens stored |
| Password guessing | Account lockout and rate limits |
| Automated approval | Verification, allocation approval and publication are separate, audited human calls; agents cannot reach them |
| Prompt injection in reports | Report text is data; the model has no tools and its output is schema-checked |
| Hostile uploads | Type decided from content, size and count limits, served only as a download |
| Oversized requests, repeated submissions | Body limit, idempotency keys, submission rate limit |
| Script injection in the web app | React escaping, no raw HTML, content security policy |
| Secrets in the repository | Pattern scan found none; keys and passwords live outside the project |
| Known vulnerable packages | `pip-audit` and `npm audit` reported none on 2027-01-02 |

## Open

| Gap | Effect | What to do |
|---|---|---|
| No malware scanning | A coordinator may open a harmful PDF or image | Scan uploads before they can be downloaded |
| Photos keep metadata | Can reveal exact position and device | Strip it from shared copies, keep the original restricted |
| Evidence not encrypted by the app | Relies on disk or bucket encryption | Use managed or customer-managed keys |
| One database role locally | The app could disable the audit trigger | Separate roles, as in `DEPLOYMENT.md` (untested) |
| Rate limits held per process | Multiply with each instance | A shared store or a gateway limit |
| Behind a proxy all clients share one address | The per-address limit applies to everyone together | Limit at the load balancer |
| No multi-factor sign-in | A stolen password is enough | Add it, at least for approvers and admins |
| No idle timeout | A session lasts 12 hours | Shorten `RELIEFOPS_SESSION_HOURS` or add one |
| No invitations or self-service reset | Admins hand over temporary passwords and users are not forced to change them | Email invitations and reset links |
| Lockout can be used against someone | Five wrong guesses lock a person out for 15 minutes | Revisit with multi-factor sign-in |
| Report text is not redacted before a real model | Names and phone numbers in the text are sent | Redact, and check the provider's terms |
| Third parties see locations | The map tile server sees viewed areas; a routing server sees both ends of a route | Host your own for sensitive use |
| No data retention or deletion process | Personal data accumulates | Define one before collecting any |
