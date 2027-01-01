# ReliefOps backend

So far: contracts, domain logic, database, login, user administration and audit trail.
Report, incident and resource APIs are not built yet.

From this folder, with a Python 3.12+ virtual environment active and the database running
(see `../docs/LOCAL_DATABASE.md`):

```
pip install -e ".[dev]"
alembic upgrade head
python -m app.cli create-org --name "My Org" --admin-email you@example.org --admin-name "You"
uvicorn app.main:app --reload --no-access-log
```

Interactive API docs: http://localhost:8000/docs

```
pytest          # integration tests empty the reliefops_test database
ruff check .
mypy app
```

Dependency rule: `schemas` imports only `domain.enums`; `domain` may import `schemas`.
Neither imports a database, web or LLM library. `services` holds permission checks,
transactions and audit events; `api` only translates HTTP.
