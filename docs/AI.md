# AI extraction

The worker reads each report and drafts incident facts for a coordinator. The draft verifies
nothing and creates nothing by itself.

## Providers

| `RELIEFOPS_LLM_PROVIDER` | What it does |
|---|---|
| `fake` (default) | English keyword matching on this machine. **Not AI.** For development and demos |
| `gemini` | Google Gemini REST API |
| `openai` | OpenAI Chat Completions API |

The Gemini and OpenAI adapters are tested against simulated responses only. Neither has been
run against the real service.

## Adding your API key

1. Open `%LOCALAPPDATA%\ReliefOps\secrets.env` (`notepad $env:LOCALAPPDATA\ReliefOps\secrets.env`).
2. Set `RELIEFOPS_LLM_PROVIDER`, `RELIEFOPS_LLM_API_KEY` and `RELIEFOPS_LLM_MODEL`.
3. Restart the worker. It logs `provider=...` on startup.

The file is outside the repository and OneDrive. It is plain text, readable by your account.
Only reports submitted afterwards use the new provider.

## What is sent to a real provider

Report text, text from plain-text evidence, the location description and the observed time.
Not sent: reporter identity, coordinates, images, PDFs. The text itself can still contain
names, phone numbers and addresses. Check the provider's data-use terms before sending real
reports.

## Situation report overview

Sections are built from records by template, without a model. With `gemini` or `openai`, the
model also writes a short overview from those claims. It receives the claim text, which includes
place descriptions and depot names. A sentence is removed if it cites no valid claim or contains a
number its cited claims do not. That does not prove the sentence is right, so it is labelled as
machine-written. With `fake` there is no overview.

## Safeguards

- The reply must match the incident draft schema; unknown fields are rejected.
- Coordinates, observed time and evidence IDs come from our data, never from the model.
- The model has no tools and cannot change anything.
- Likely prompt injection is flagged for the reviewer. The check is a few patterns and will
  miss many attempts; the limits above are the real protection.
- A timeout or invalid reply is retried (3 attempts, 30 seconds each), then the report goes to
  a coordinator without a draft.

A model can still extract something wrong. The coordinator must compare it with the report.
