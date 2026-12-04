# Repository structure

    backend/app/
      core/        settings, security, rate limits, JSON cleanup
      db/          metadata models and sessions
      storage/     immutable Parquet on disk or S3
      ingestion/   file readers
      profiling/   statistics, issues, suggested steps
      pipeline/    step schema, compiler, Python export
      charts/      chart specifications to aggregate queries
      sql/         sandboxed DuckDB
      exports/     Excel, CSV, Parquet, Power BI bundle
      reports/     PDF, DOCX, PPTX
      jobs/        Celery worker
      api/         routers and role checks
      services.py  shared operations
    backend/tests/
    frontend/src/
      app/         page and layout
      components/  one component per workspace tab
      lib/         typed API client and step definitions
      styles/      theme tokens and layout
    docker-compose.yml, Caddyfile, .env.example
