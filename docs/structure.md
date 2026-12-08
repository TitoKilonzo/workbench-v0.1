# Repository structure

    backend/app/
      core/        settings, security, rate limits, JSON cleanup
      db/          SQLAlchemy models (mirror of prisma/) and sessions
      storage/     immutable Parquet on disk or S3
      ingestion/   file readers and database connectors
      profiling/   statistics, issues, suggested steps
      pipeline/    step schema, compiler, Python export
      charts/      chart specifications to aggregate queries
      sql/         sandboxed DuckDB
      exports/     Excel, CSV, Parquet, Power BI bundle
      reports/     PDF, DOCX, PPTX
      modeling/    training, scoring, forecasting
      jobs/        Celery worker and scheduler
      api/         routers and role checks
      services.py  shared operations
    backend/tests/
    prisma/        schema.prisma, migrations, migration container
    frontend/src/
      app/(site)/  public pages: home, features, security, about, contact
      app/(auth)/  login and signup
      app/app/     portal: projects, inbox, [projectId], [projectId]/[tab]
      components/  site/ (public), portal/ (shell, project context), one component per section
      lib/         API client, session, navigation map, step definitions
      styles/      theme tokens and layout
    docker-compose.yml, Caddyfile, .env.example
