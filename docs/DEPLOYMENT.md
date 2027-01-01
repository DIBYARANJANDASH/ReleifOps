# Deployment (Google Cloud)

**Status: prepared, never run.** There is no Docker or Google Cloud account on the development
machine, so the image has not been built and nothing here has been tried. Expect to fix things.
Read `SECURITY.md` first: several gaps matter once real people's data is involved.

## Pieces

| Piece | Service |
|---|---|
| API and web app | Cloud Run service, from the `Dockerfile` |
| Worker | Same image, command `python -m app.worker`, as a Cloud Run worker pool or another always-on container |
| Database | Cloud SQL for PostgreSQL 17 |
| Evidence | A private Cloud Storage bucket |
| Secrets | Secret Manager, exposed to the containers as environment variables |

## Steps

1. Create the bucket with uniform bucket-level access and public access prevention enforced.
2. Create the database. As an administrative user run
   `CREATE EXTENSION postgis; CREATE EXTENSION pg_trgm;`.
3. Create two database roles: one that owns the schema and runs migrations, one for the app.
4. Build and push the image to Artifact Registry.
5. Run `alembic upgrade head` once, as the migration role (a Cloud Run job).
6. Grant the app role (run as the migration role, and again after migrations that add tables):

   ```sql
   GRANT USAGE ON SCHEMA public TO reliefops_app;
   GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO reliefops_app;
   REVOKE UPDATE, DELETE, TRUNCATE ON audit_events FROM reliefops_app;
   ```

7. Create the first administrator with a job running
   `python -m app.cli create-org --name ... --admin-email ... --admin-name ...`, with
   `RELIEFOPS_ADMIN_PASSWORD` taken from a secret. Delete the secret afterwards.
8. Deploy the API and the worker. Give their service account access to the bucket, the
   database and only the secrets it needs.

## Settings

| Variable | Value |
|---|---|
| `RELIEFOPS_DATABASE_URL` | secret, e.g. `postgresql+psycopg://USER:PASSWORD@/reliefops?host=/cloudsql/PROJECT:REGION:INSTANCE` |
| `RELIEFOPS_STORAGE_BACKEND` | `gcs` |
| `RELIEFOPS_GCS_BUCKET` | bucket name |
| `RELIEFOPS_API_DOCS` | `false` |
| `RELIEFOPS_COOKIE_SECURE` | `true` (default) |
| `RELIEFOPS_LLM_PROVIDER`, `_API_KEY`, `_MODEL` | see `AI.md`; the key from a secret |
| `RELIEFOPS_METRICS_TOKEN` | secret; without it `/metrics` does not exist |
| `RELIEFOPS_OSRM_URL` | optional, your own routing server |
| `RELIEFOPS_OTLP_ENDPOINT` | optional, trace collector |

Do not set `--forwarded-allow-ips='*'` on uvicorn: clients could then fake their address.

## Monitoring

- Logs go to standard output, without report text, reporter identity or coordinates.
- `GET /metrics` with `Authorization: Bearer <token>` gives request counts, latency and queue
  size. The worker serves job and extraction counts on `127.0.0.1` when
  `RELIEFOPS_WORKER_METRICS_PORT` is set, so it needs a collector beside it.
- Traces are sent only when `RELIEFOPS_OTLP_ENDPOINT` is set. No collector, Prometheus or
  Grafana has been run against this app.
- Worth alerting on: queued or failed jobs growing, `5xx` responses, and account lockouts.

## Also needed before real use

Backups with a tested restore, a retention and deletion policy, and a custom domain with HTTPS.
