"""FastAPI application entrypoint for TRACEFORGE."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import graph, health, impact, investigate, repositories, settings
from app.core.config import get_settings
from app.core.logging import logger
from app.db.graph_store import GraphStorageError, get_graph_store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    cfg.repos_path.mkdir(parents=True, exist_ok=True)
    cfg.relate_path.parent.mkdir(parents=True, exist_ok=True)

    store = get_graph_store(cfg)
    status = store.verify_connectivity()
    if status["connected"]:
        try:
            store.ensure_schema()
            logger.info(
                "Graph store ready (%s): %s",
                store.backend_name,
                status.get("db_path") or status.get("uri"),
            )
        except GraphStorageError as exc:
            logger.warning("Could not initialize %s schema on startup: %s", store.backend_name, exc)
    else:
        logger.warning(
            "Graph backend '%s' is not reachable during startup (%s).",
            store.backend_name,
            status.get("error"),
        )
    yield
    store.close()


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description="AI-Powered Codebase Intelligence backed by Relate by Neo4j.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_origin_regex=cfg.cors_origin_regex.strip() or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(GraphStorageError)
    async def graph_storage_error_handler(_request: Request, exc: GraphStorageError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": f"Graph store unavailable: {exc}"},
        )

    app.include_router(health.router)
    app.include_router(settings.router)
    app.include_router(repositories.router)
    app.include_router(graph.router)
    app.include_router(impact.router)
    app.include_router(investigate.router)

    return app


app = create_app()
