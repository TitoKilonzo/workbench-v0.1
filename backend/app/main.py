"""Application entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api import analysis, auth, platform, projects, site
from app.core.config import get_settings
from app.db.session import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("workbench")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    get_settings()  # fail fast on bad configuration
    init_db()
    yield


app = FastAPI(title="Data Analytics Workbench", lifespan=lifespan,
              docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)
for router in (auth.router, projects.router, analysis.router, platform.router, site.router):
    app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unhandled(request: Request, error: Exception) -> JSONResponse:
    log.error("unhandled error on %s", request.url.path, exc_info=error)
    return JSONResponse({"detail": "unexpected server error"}, status_code=500)
