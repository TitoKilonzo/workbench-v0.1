# Data Analytics Workbench

Ingest, profile, clean, chart, query, report and export, with cleaning recorded as
replayable steps.

## Deploy with Docker Compose

    cp .env.example .env      # fill WB_SECRET_KEY, POSTGRES_PASSWORD, WB_ENCRYPTION_KEY
    docker compose up -d --build

Open https://localhost (self-signed certificate), or set SITE_ADDRESS to your domain
and point its DNS at the server for a public certificate.

The `migrate` service applies the Prisma migrations before the API and worker start.
Run exactly one `scheduler`. If you ran version 0.1, start with an empty database
(its tables were not created by migrations).

The container images were NOT built or run before delivery (no registry access in the
build environment). Treat the first `docker compose up` as a test on a staging machine.

## Database changes

`prisma/schema.prisma` is the source of truth for PostgreSQL. Python queries through
SQLAlchemy (the Python Prisma client is no longer maintained).

1. Edit `prisma/schema.prisma` and `backend/app/db/models.py` together.
2. `cd prisma && npm ci && DATABASE_URL=postgresql://... npx prisma migrate dev --name x`
3. Run the backend tests: they fail if the schema, migrations and models disagree.

The Prisma CLI could not download its engine in the build environment. The schema was
validated with Prisma's validator, and the first migration was generated from the models
and applied with psql. After the first deploy, check for drift:

    docker compose run --rm migrate npx prisma migrate status

## Site and portal

Public pages (/, /features, /security, /about, /contact, /login, /signup) work before
sign-in. The portal lives under /app: projects, a per-project overview, and one URL per
section (/app/<project>/clean, /charts, ...). Press Ctrl+K in the portal to jump anywhere.

Contact form messages are read by administrators at /app/inbox. Admin is granted only from
the command line (never by email address or first registration):

    docker compose exec api python -m app.cli make-admin you@example.com
    docker compose exec api python -m app.cli remove-admin you@example.com

The public pages state what is not built (no audit certification, SSO or password reset);
keep them accurate if that changes.

## Go-live checklist

1. Run the stack on staging; check `docker compose logs`.
2. Create your accounts, then set WB_ALLOW_REGISTRATION=false and restart.
3. Back up the `postgres` and `datasets` volumes and WB_ENCRYPTION_KEY; test a restore.
4. Add error tracking and uptime monitoring (only container logs exist today).
5. Open the PBIP export in Power BI Desktop (not yet verified there).
6. Load test on the target server with your own file sizes.

## Local development

    cd backend && pip install -r requirements-dev.txt
    export WB_SECRET_KEY=$(openssl rand -hex 32) WB_COOKIE_SECURE=false
    uvicorn app.main:app --reload     # SQLite and inline jobs by default
    cd ../frontend && npm ci && npm run dev

Checks: `pytest`, `mypy app tests`, `ruff check .`, `npm run typecheck`, `npm run build`.
To test on PostgreSQL set WB_TEST_POSTGRES_URL (a role that can create databases).
WB_TEST_SOURCES=1 enables connector tests; they expect local PostgreSQL and MySQL
servers with a `shop.orders` table (see tests/test_platform.py).

## Features

- Upload CSV, TSV, Excel, JSON, NDJSON, Parquet; import from PostgreSQL and MySQL
- Profiling with one-click fixes; 13 replayable cleaning operations; Python export
- Chart builder, dashboard with global filters, SELECT-only SQL editor
- Regression, classification, clustering, AutoETS forecasting, SHAP, model registry
- Scheduled refreshes of a dataset or database query through a saved pipeline
- Excel, CSV, Parquet, Power BI bundle and PBIP exports; PDF, DOCX, PPTX reports
- Accounts, project roles, comments, lineage graph, audit log, rate limits

## Not included

- MLflow: the registry lives in PostgreSQL, which avoids another service to run
- Real-time co-editing; collaboration is roles and comments
- Free-form dashboard canvas layout and themes; a dedicated segment-comparison screen
- pandera validation, password reset, account deletion, audit log viewer
- PBIP report visuals (the project has an empty page); one table, no relationships
- Report charts other than row counts in the web form

## Behaviour to know

- Previews use the first 10,000 rows and can differ from full results.
- Replaying a pipeline recalculates means, modes and outlier limits from the new data.
- Training samples at most 200,000 rows. Clustering has no cross-validation; it picks
  the cluster count by silhouette score.
- Database DECIMAL values are imported as floating point; do not use for exact accounting.
- Connections: use a read-only database account. Loopback and the workbench's own
  services are blocked; other private-network hosts are reachable by project owners.
- Each scheduled run adds new versions. Nothing deletes old ones, so watch disk use.
- Model files are Python pickles: keep the storage volume or bucket private.
- CSV export prefixes text starting with = + @ with a quote to block formula injection.
- Files are processed in memory. Size the server for several times your largest file.
- SQL runs inside the API process with memory, time and file-access limits. For
  untrusted users, move it to a separate container.
- The SQL editor, previews and exports return rows by design; charts return aggregates.
- S3: set WB_S3_BUCKET (and endpoint and keys). A local cache is still kept on disk.
