# Data Analytics Workbench

Ingest, profile, clean, chart, query, report and export, with cleaning recorded as
replayable steps.

## Deploy with Docker Compose

    cp .env.example .env      # fill WB_SECRET_KEY and POSTGRES_PASSWORD
    docker compose up -d --build

Open https://localhost (self-signed certificate), or set SITE_ADDRESS to your domain
and point its DNS at the server for a public certificate.

The container images were NOT built or run before delivery (no registry access in the
build environment). Treat the first `docker compose up` as a test: run it on a staging
machine and complete the checklist below before real data goes in.

## Go-live checklist

1. Run the stack on staging; check `docker compose logs`.
2. Create your accounts, then set WB_ALLOW_REGISTRATION=false and restart.
3. Schedule backups of the `postgres` and `datasets` volumes and test a restore.
4. Add error tracking and uptime monitoring (only container logs exist today).
5. Load test on the target server with your own file sizes.

## Local development

    cd backend && pip install -r requirements-dev.txt
    export WB_SECRET_KEY=$(openssl rand -hex 32) WB_COOKIE_SECURE=false
    uvicorn app.main:app --reload          # jobs run inline without WB_REDIS_URL
    cd ../frontend && npm ci && npm run dev

Checks: `pytest`, `mypy app tests`, `ruff check .`, `npm run typecheck`, `npm run build`.

## Status against the specification

Included:

- Upload of CSV, TSV, Excel (first sheet), JSON, NDJSON and Parquet
- Profiling with one-click fixes, correlation matrix, missing-value summary
- 13 cleaning operations: add, reorder, skip, remove, undo, redo, preview, replay
- Full runs as background jobs that create new immutable versions
- Chart builder (bar, line, pie, histogram, binned scatter) and a dashboard with
  global filters and cross-filtering
- SELECT-only SQL editor over DuckDB
- Excel (with native chart), CSV, Parquet and Power BI bundle exports
- PDF, DOCX and PPTX reports; Python script export of a pipeline
- Accounts, project roles (viewer, editor, owner), audit log, rate limits

Not included yet:

- PostgreSQL and MySQL source connections and their encrypted credentials
- Modeling, forecasting, SHAP, MLflow, model registry, scheduled jobs (Phase 3)
- PBIP/TMDL generation, collaboration features, lineage view (Phase 4)
- Free-form dashboard canvas layout and themes; React Flow views
- Segment-comparison screen (use a chart with a Series field)
- Report templates and report charts other than row counts in the web form
- pandera validation, database migrations, password reset, account deletion

## Behaviour to know

- Previews use the first 10,000 rows and can differ from full results.
- Replaying a pipeline recalculates means, modes and outlier limits from the new data.
- CSV export prefixes text starting with = + @ with a quote to block formula injection.
- Tables are created at startup. Before changing models on a live system, add Alembic.
- Files are processed in memory. Size the server for several times your largest file,
  and lower WB_MAX_UPLOAD_MB on small machines.
- SQL runs inside the API process with memory, time and file-access limits. For
  untrusted users, move it to a separate container.
- The SQL editor, previews and exports return rows by design; charts return aggregates.
- Removing a member's access is not supported yet; set the role to viewer.
- S3: set WB_S3_BUCKET (and endpoint and keys). A local cache is still kept on disk.
