# ReliefOps backend

So far: contracts, domain logic, database, login, user administration, audit trail, report and
evidence intake, the worker, AI drafting (see `../docs/AI.md`), review, verification, risk
assessment, inventory, allocation, situation reports, overview, route estimates and metrics.

From this folder, with a Python 3.12+ virtual environment active and the database running
(see `../docs/LOCAL_DATABASE.md`):

```
pip install -e ".[dev]"
alembic upgrade head
python -m app.cli create-org --name "My Org" --admin-email you@example.org --admin-name "You"
uvicorn app.main:app --reload --no-access-log
python -m app.worker          # in a second terminal
```

Evidence is stored in `%LOCALAPPDATA%\ReliefOps\evidence` (`RELIEFOPS_STORAGE_DIR` to change).

Interactive API docs: http://localhost:8000/docs

```
pytest          # integration tests empty the reliefops_test database
ruff check .
mypy app
```

Dependency rule: `schemas` imports only `domain.enums`; `domain` may import `schemas`.
Neither imports a database, web or LLM library. `services` holds permission checks,
transactions and audit events; `api` only translates HTTP.
