# ReliefOps AI

A human-supervised disaster-relief coordination platform. It supports decisions; it never
verifies incidents, dispatches resources or publishes reports on its own.

**Status:** all 8 milestones are built and tested on a development machine. It is **not ready
for real incidents**: it has not been deployed, real AI providers have not been tried, the risk
weights are placeholders, and `docs/SECURITY.md` lists open gaps.

## Try it

```
powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1
```

See `docs/DEMO.md` for requirements and a walkthrough.

| Read | For |
|---|---|
| `context.md` | Product requirements |
| `docs/ARCHITECTURE.md` | Design |
| `docs/IMPLEMENTATION_PLAN.md` | Milestones |
| `docs/API.md` | Endpoints |
| `docs/AI.md` | AI providers and where the API key goes |
| `docs/SECURITY.md` | What is protected and what is not |
| `docs/DEPLOYMENT.md` | Google Cloud, prepared but untried |
| `docs/DECISIONS.md` | Why things are as they are |
| `docs/LOCAL_DATABASE.md` | Database setup |
| `backend/README.md` | Running and testing the API and worker |
| `frontend/README.md` | Running and testing the web app |
